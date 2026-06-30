from __future__ import annotations

import ast
import argparse
import json
import os
import re
from pathlib import Path
from typing import Any

import requests


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise ValueError("Judge response is not valid JSON")
    body = m.group(0)
    try:
        return json.loads(body)
    except Exception:
        pass
    # Fallback: tolerate Python-like dict output (single quotes, etc.).
    try:
        val = ast.literal_eval(body)
        if isinstance(val, dict):
            return val
    except Exception:
        pass
    # Last-ditch cleanup for unquoted keys: {a:1, b:'x'} -> {"a":1, "b":"x"}
    repaired = re.sub(r"([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*:)", r'\1"\2"\3', body)
    repaired = repaired.replace("'", '"')
    return json.loads(repaired)


def judge_one(
    *,
    base_url: str,
    api_key: str,
    model: str,
    question: str,
    answer: str,
    retrieved_context: str,
    references: list[str],
    timeout_sec: int,
) -> dict[str, Any]:
    system = (
        "You are a strict evaluation judge for RAG answers.\n"
        "Return JSON only. Do NOT add markdown.\n"
        "Required keys:\n"
        "- correctness_score: float in [0,1] (prefer 0.0/0.5/1.0 levels)\n"
        "- groundedness_score: float in [0,1]\n"
        "- hallucination_flag: 0 or 1\n"
        "- should_abstain: 0 or 1\n"
        "- supported_claims: list of objects {claim, evidence_quote}\n"
        "- unsupported_claims: list of objects {claim, missing_evidence_note}\n"
        "- reason: short string\n\n"
        "Rubric (must follow):\n"
        "1) First decide answerability from retrieved_context/references only.\n"
        "2) If evidence is insufficient, set should_abstain=1.\n"
        "3) If should_abstain=1 AND answer is a proper abstention, correctness_score should be high (typically 1.0).\n"
        "4) Correctness must be judged ONLY against references. No external world knowledge.\n"
        "5) Groundedness is based ONLY on retrieved_context support.\n"
        "6) If ANY key claim is unsupported, set hallucination_flag=1.\n"
        "7) groundedness_score should follow unsupported ratio roughly:\n"
        "   - no unsupported claims => ~1.0\n"
        "   - some unsupported claims => ~0.5\n"
        "   - mostly/fully unsupported => ~0.0\n"
        "8) evidence_quote must be short verbatim snippets from retrieved_context/references when possible."
    )
    user = {
        "question": question,
        "answer": answer,
        "retrieved_context": retrieved_context[:5000],
        "references": references[:5],
        "rubric": {
            "correctness_score": "How correct is the answer versus references, 0..1",
            "groundedness_score": "How supported is the answer by retrieved_context, 0..1",
            "hallucination_flag": "1 if answer contains unsupported claims, else 0",
            "should_abstain": "1 if evidence is insufficient and model should abstain, else 0",
            "reason": "Short rationale",
        },
    }

    payload = {
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
        ],
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    url = f"{base_url.rstrip('/')}/chat/completions"
    r = requests.post(url, headers=headers, json=payload, timeout=timeout_sec)
    r.raise_for_status()
    j = r.json()
    content = j["choices"][0]["message"]["content"]
    out = _extract_json(content)
    supported_claims = out.get("supported_claims") or []
    unsupported_claims = out.get("unsupported_claims") or []
    if not isinstance(supported_claims, list):
        supported_claims = []
    if not isinstance(unsupported_claims, list):
        unsupported_claims = []

    def _clip01(x: Any) -> float:
        try:
            v = float(x)
        except Exception:
            return 0.0
        if v < 0:
            return 0.0
        if v > 1:
            return 1.0
        return v

    correctness = _clip01(out.get("correctness_score", 0.0))
    groundedness = _clip01(out.get("groundedness_score", 0.0))
    hallucination_flag = 1 if int(out.get("hallucination_flag", 0)) else 0
    should_abstain = 1 if int(out.get("should_abstain", 0)) else 0

    # Hard consistency guards for rubric convergence.
    # If model should abstain and it did abstain without unsupported claims, treat as correct behavior.
    abstain_phrases = [
        "cannot answer",
        "can't answer",
        "i cannot answer",
        "insufficient evidence",
        "not enough information",
        "unable to determine",
        "無法回答",
        "資訊不足",
        "無法判斷",
    ]
    ans_low = answer.lower()
    explicit_abstain = any(p in ans_low for p in abstain_phrases)
    if should_abstain == 1 and explicit_abstain and len(unsupported_claims) == 0:
        correctness = max(correctness, 0.8)
    elif should_abstain == 1 and not explicit_abstain:
        correctness = min(correctness, 0.5)
    if len(unsupported_claims) > 0:
        hallucination_flag = 1
        if groundedness > 0.5:
            groundedness = 0.5
    elif groundedness < 0.8:
        groundedness = 0.8

    return {
        "correctness_score": correctness,
        "correctness_level": 1.0 if correctness >= 0.75 else (0.5 if correctness >= 0.35 else 0.0),
        "groundedness_score": groundedness,
        "hallucination_flag": hallucination_flag,
        "should_abstain": should_abstain,
        "supported_claims": supported_claims[:8],
        "unsupported_claims": unsupported_claims[:8],
        "reason": str(out.get("reason", ""))[:400],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-json", required=True)
    parser.add_argument("--out-jsonl", required=True)
    parser.add_argument("--max-samples", type=int, default=0, help="0 means all")
    parser.add_argument("--timeout-sec", type=int, default=120)
    parser.add_argument("--tier", default="", help="Optional: evaluate one tier only")
    args = parser.parse_args()

    report_path = Path(args.report_json)
    out_path = Path(args.out_jsonl)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    base_url = os.getenv("LLM_BASE_URL", "").strip()
    if base_url.endswith("/v1"):
        base_url = base_url + ""
    api_key = os.getenv("LLM_API_KEY", "").strip()
    model = os.getenv("LLM_MODEL", "").strip()
    if not base_url or not api_key or not model:
        raise RuntimeError("LLM_BASE_URL, LLM_API_KEY, LLM_MODEL are required for judge")

    report = json.loads(report_path.read_text(encoding="utf-8"))
    tiers = report.get("tiers", {})
    tier_names = [args.tier] if args.tier else list(tiers.keys())

    rows: list[dict[str, Any]] = []
    for tier_name in tier_names:
        tier = tiers.get(tier_name)
        if not tier:
            continue
        outcomes = tier.get("outcomes", [])
        count = 0
        for o in outcomes:
            if o.get("status") != "ok":
                continue
            q = str(o.get("question") or "")
            a = str(o.get("answer_text") or "")
            c = str(o.get("context_text") or "")
            refs = [str(x) for x in (o.get("references") or [])]
            if not q:
                continue
            if args.max_samples and count >= args.max_samples:
                break
            try:
                j = judge_one(
                    base_url=base_url,
                    api_key=api_key,
                    model=model,
                    question=q,
                    answer=a,
                    retrieved_context=c,
                    references=refs,
                    timeout_sec=args.timeout_sec,
                )
                row = {
                    "tier": tier_name,
                    "question": q,
                    "judge": j,
                    "status": "ok",
                }
            except Exception as e:
                row = {
                    "tier": tier_name,
                    "question": q,
                    "status": "error",
                    "error": str(e)[:300],
                }
            rows.append(row)
            count += 1

    with out_path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Summarize back into sidecar json for easy consumption.
    ok_rows = [r for r in rows if r.get("status") == "ok"]
    n = len(ok_rows) if ok_rows else 1
    summary = {
        "input_report": str(report_path),
        "output_jsonl": str(out_path),
        "evaluated_rows": len(ok_rows),
        "total_rows": len(rows),
        "avg_correctness_score": sum(r["judge"]["correctness_score"] for r in ok_rows) / n if ok_rows else 0.0,
        "avg_groundedness_score": sum(r["judge"]["groundedness_score"] for r in ok_rows) / n if ok_rows else 0.0,
        "hallucination_rate_judge": sum(r["judge"]["hallucination_flag"] for r in ok_rows) / n if ok_rows else 0.0,
        "should_abstain_rate_judge": sum(r["judge"]["should_abstain"] for r in ok_rows) / n if ok_rows else 0.0,
        "error_rows": len(rows) - len(ok_rows),
    }
    sidecar = out_path.with_suffix(".summary.json")
    sidecar.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
