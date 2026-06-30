from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


def load_pytesseract(tesseract_cmd: str | None = None) -> Any:
    try:
        import pytesseract
    except Exception as exc:
        raise RuntimeError(
            "Missing pytesseract. Install with: .\\.venv\\Scripts\\python.exe -m pip install pytesseract pillow"
        ) from exc
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    return pytesseract


def ocr_image(path: Path, lang: str, tesseract_cmd: str | None) -> dict[str, Any]:
    from PIL import Image

    pytesseract = load_pytesseract(tesseract_cmd)
    t0 = time.perf_counter()
    with Image.open(path) as img:
        text = pytesseract.image_to_string(img, lang=lang)
    elapsed = time.perf_counter() - t0
    return {"path": str(path), "text": text, "elapsed_seconds": round(elapsed, 3)}


def render_pdf_pages(path: Path, max_pages: int, dpi: int) -> list[Path]:
    try:
        import fitz
    except Exception as exc:
        raise RuntimeError(
            "PDF OCR smoke test needs PyMuPDF. Install with: .\\.venv\\Scripts\\python.exe -m pip install pymupdf"
        ) from exc

    out_paths: list[Path] = []
    tmp = Path(tempfile.mkdtemp(prefix="graph_rag_ocr_"))
    doc = fitz.open(path)
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    for page_index in range(min(max_pages, len(doc))):
        pix = doc[page_index].get_pixmap(matrix=matrix, alpha=False)
        out = tmp / f"{path.stem}_page_{page_index + 1}.png"
        pix.save(out)
        out_paths.append(out)
    doc.close()
    return out_paths


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", help="Image or PDF path")
    parser.add_argument("--lang", default=os.getenv("OCR_LANGS", "eng").replace(",", "+"))
    parser.add_argument("--tesseract-cmd", default=os.getenv("TESSERACT_CMD", ""))
    parser.add_argument("--max-pages", type=int, default=3)
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    src = Path(args.input)
    if not src.exists():
        raise FileNotFoundError(src)

    tesseract_cmd = args.tesseract_cmd.strip() or None
    if src.suffix.lower() == ".pdf":
        image_paths = render_pdf_pages(src, args.max_pages, args.dpi)
    elif src.suffix.lower() in IMAGE_SUFFIXES:
        image_paths = [src]
    else:
        raise ValueError(f"Unsupported OCR smoke input type: {src.suffix}")

    results = [ocr_image(p, args.lang, tesseract_cmd) for p in image_paths]
    merged_text = "\n\n".join(r["text"] for r in results)
    report = {
        "input": str(src),
        "lang": args.lang,
        "page_count": len(results),
        "text_length": len(merged_text),
        "preview": merged_text[:1200],
        "pages": results,
    }

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
