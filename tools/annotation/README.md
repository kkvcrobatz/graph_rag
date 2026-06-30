# Calibration Packet Export

This folder exports a labeling packet you can hand to a stronger external model (for example Claude) for judge calibration.

## File

- `build_calibration_candidates.py`

## Command

```powershell
.\.venv\Scripts\python.exe .\tools\annotation\build_calibration_candidates.py --count 30
```

## Outputs

- `benchmark/_tier_eval/calibration/calibration_questions_source_v1.jsonl` (question source, do not edit)
- `benchmark/_tier_eval/calibration/calibration_questions_packet_for_llm_v1.md` (send to external LLM)

## Next Step

Send `calibration_questions_packet_for_llm_v1.md` to your external model and ask it to return JSONL with these fields:

- `id`
- `gold_should_abstain` (1/0)
- `gold_is_correct` (1/0)
- `gold_is_grounded` (1/0)
- `gold_has_hallucination` (1/0)
- `note`

Save the returned labels to:

- `benchmark/_tier_eval/calibration/calibration_labels_by_llm_v1.jsonl`
