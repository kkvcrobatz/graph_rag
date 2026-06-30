from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

import fitz  # PyMuPDF


ROOT = Path(r"E:\Kyle\Workspace\graph_rag")
DEFAULT_SOURCE_DIR = ROOT / "benchmark" / "advanced" / "parsebench" / "docs"
DEFAULT_OUT_DIR = ROOT / "benchmark" / "ocr_sampled" / "scanned_variants"

STOPWORDS = {
    "about",
    "above",
    "after",
    "again",
    "against",
    "also",
    "annual",
    "because",
    "before",
    "being",
    "below",
    "between",
    "contents",
    "could",
    "during",
    "figure",
    "first",
    "following",
    "information",
    "issued",
    "letter",
    "management",
    "other",
    "page",
    "pages",
    "report",
    "shall",
    "should",
    "table",
    "their",
    "there",
    "these",
    "those",
    "through",
    "united",
    "using",
    "where",
    "which",
    "while",
    "would",
}


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def extract_text_sample(path: Path, max_pages: int, max_chars: int = 1200) -> str:
    try:
        doc = fitz.open(str(path))
    except Exception:
        return ""
    parts: list[str] = []
    try:
        for page in list(doc)[:max_pages]:
            try:
                text = page.get_text("text", sort=True) or ""
            except Exception:
                text = ""
            text = normalize_space(text)
            if text:
                parts.append(text)
            if len(" ".join(parts)) >= max_chars:
                break
    finally:
        doc.close()
    return normalize_space(" ".join(parts))[:max_chars]


def build_query_from_text(text: str, fallback_name: str) -> dict:
    # Build content-oriented queries so the eval tests OCR/retrieval, not file-name matching.
    words = re.findall(r"[A-Za-z][A-Za-z0-9\-]{4,}", text)
    keywords: list[str] = []
    seen: set[str] = set()
    for word in words:
        key = word.lower()
        if key in seen or key in STOPWORDS:
            continue
        if len(key) < 5:
            continue
        seen.add(key)
        keywords.append(word)
        if len(keywords) >= 8:
            break
    if not keywords:
        keywords = [fallback_name]
    query_terms = keywords[:2]
    answer_terms = keywords[2:6] or keywords[:3]
    if len(query_terms) == 1:
        query_terms.append(fallback_name)
    quoted_terms = " and ".join(f'"{term}"' for term in query_terms)
    return {
        "question": f"What surrounding information is in the scanned document mentioning {quoted_terms}?",
        "answers": answer_terms,
        "query_terms": query_terms,
        "answer_terms": answer_terms,
    }


def rasterize_pdf_to_image_pdf(src: Path, dst: Path, max_pages: int, dpi: int) -> dict:
    doc = fitz.open(str(src))
    out = fitz.open()
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    pages_written = 0
    try:
        for page in list(doc)[:max_pages]:
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            rect = page.rect
            new_page = out.new_page(width=rect.width, height=rect.height)
            new_page.insert_image(new_page.rect, stream=pix.tobytes("png"))
            pages_written += 1
        dst.parent.mkdir(parents=True, exist_ok=True)
        out.save(str(dst), garbage=4, deflate=True)
    finally:
        out.close()
        doc.close()
    return {"pages_written": pages_written, "bytes": dst.stat().st_size if dst.exists() else 0}


def collect_source_pdfs(source_dir: Path, max_source_bytes: int) -> list[Path]:
    paths = sorted(p for p in source_dir.rglob("*.pdf") if p.is_file())
    if max_source_bytes > 0:
        paths = [p for p in paths if p.stat().st_size <= max_source_bytes]
    return paths


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--count", type=int, default=8)
    parser.add_argument("--seed", type=int, default=20260525)
    parser.add_argument("--max-pages", type=int, default=1)
    parser.add_argument("--dpi", type=int, default=180)
    parser.add_argument("--max-source-bytes", type=int, default=1_500_000)
    args = parser.parse_args()

    source_dir = args.source_dir if args.source_dir.is_absolute() else ROOT / args.source_dir
    out_dir = args.out_dir if args.out_dir.is_absolute() else ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    sources = collect_source_pdfs(source_dir, args.max_source_bytes)
    rng = random.Random(args.seed)
    rng.shuffle(sources)

    manifest: list[dict] = []
    queries: list[dict] = []
    for src in sources:
        if len(manifest) >= args.count:
            break
        sample_text = extract_text_sample(src, args.max_pages)
        if len(sample_text) < 120:
            continue
        rel = src.relative_to(source_dir)
        safe_stem = re.sub(r"[^A-Za-z0-9_\-]+", "_", rel.with_suffix("").as_posix()).strip("_")
        dst = out_dir / f"{safe_stem}.scanned.pdf"
        info = rasterize_pdf_to_image_pdf(src, dst, args.max_pages, args.dpi)
        rec = {
            "source_pdf": str(src),
            "scanned_pdf": str(dst),
            "source_relative": rel.as_posix(),
            "max_pages": args.max_pages,
            "dpi": args.dpi,
            "text_sample": sample_text,
            **info,
        }
        manifest.append(rec)
        query = build_query_from_text(sample_text, safe_stem)
        query["source_pdf"] = str(src)
        query["scanned_pdf"] = str(dst)
        queries.append(query)

    manifest_path = out_dir / "manifest.json"
    queries_path = out_dir / "queries.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    queries_path.write_text(json.dumps(queries, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "source_dir": str(source_dir),
                "out_dir": str(out_dir),
                "manifest": str(manifest_path),
                "queries": str(queries_path),
                "count": len(manifest),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
