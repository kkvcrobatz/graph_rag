import re
import os
import tempfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from apps.documents.models import Chunk, Document
from pypdf import PdfReader

try:
    import fitz  # PyMuPDF
except Exception:  # pragma: no cover
    fitz = None


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


@dataclass
class HTMLBlock:
    text: str
    tag: str


class _HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip_tags = {"script", "style", "noscript"}
        self._skip_depth = 0
        self._current_block: list[str] = []
        self._current_tag = ""
        self._blocks: list[HTMLBlock] = []
        self._tag_stack: list[str] = []
        self._title_capture = False
        self._title_parts: list[str] = []
        self._block_tags = {
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "p",
            "li",
            "pre",
            "code",
            "blockquote",
            "section",
            "article",
        }

    def _flush_block(self) -> None:
        text = " ".join(self._current_block).strip()
        if text:
            self._blocks.append(HTMLBlock(text=text, tag=self._current_tag or "p"))
        self._current_block = []
        self._current_tag = ""

    def handle_starttag(self, tag: str, _attrs) -> None:
        lower = tag.lower()
        if lower in self._skip_tags:
            self._skip_depth += 1
            return
        if lower == "title":
            self._title_capture = True
        self._tag_stack.append(lower)
        # Preserve semantic boundaries for structure-aware chunking.
        if lower in self._block_tags:
            self._flush_block()
            self._current_tag = lower
            self._parts.append("\n\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if data and data.strip():
            cleaned = data.strip()
            if self._title_capture:
                self._title_parts.append(cleaned)
            self._parts.append(cleaned)
            self._current_block.append(cleaned)

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in self._skip_tags and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if lower == "title":
            self._title_capture = False
        if self._tag_stack:
            self._tag_stack.pop()
        if lower in self._block_tags:
            self._flush_block()
            self._parts.append("\n\n")

    def text(self) -> str:
        return "".join(self._parts)

    def blocks(self) -> list[HTMLBlock]:
        self._flush_block()
        # Remove trivial noise blocks.
        return [b for b in self._blocks if len(b.text) >= 20]

    def title_text(self) -> str:
        return " ".join(self._title_parts).strip()


def _detect_content_kind(document: Document) -> str:
    path = Path(document.storage_path)
    ext = path.suffix.lower()
    if ext == ".pdf":
        return "pdf"
    if ext in {".html", ".htm"}:
        return "html"
    if ext in {".md", ".markdown"}:
        return "markdown"
    return "plain"


def _ocr_pdf_pages(path: Path, page_ids: list[int]) -> dict[int, str]:
    if not page_ids or fitz is None:
        return {}
    try:
        import pytesseract
        from PIL import Image
    except Exception:
        return {}

    tesseract_cmd = os.getenv("TESSERACT_CMD", "").strip()
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    lang = os.getenv("OCR_LANGS", "eng").replace(",", "+")
    dpi = _env_int("OCR_DPI", 200)
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    out: dict[int, str] = {}

    try:
        doc = fitz.open(str(path))
    except Exception:
        return out

    with tempfile.TemporaryDirectory(prefix="graph_rag_ocr_") as tmp_dir:
        tmp = Path(tmp_dir)
        for page_id in page_ids:
            if page_id < 1 or page_id > len(doc):
                continue
            try:
                page = doc[page_id - 1]
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                img_path = tmp / f"page_{page_id}.png"
                pix.save(str(img_path))
                with Image.open(img_path) as img:
                    text = (pytesseract.image_to_string(img, lang=lang) or "").strip()
                if text:
                    out[page_id] = text
            except Exception:
                continue
    doc.close()
    return out


def _extract_pdf_text(path: Path) -> tuple[str, str]:
    def extract_with_pypdf() -> dict[int, str]:
        out: dict[int, str] = {}
        try:
            reader = PdfReader(str(path))
        except Exception:
            return out
        for idx, page in enumerate(reader.pages, start=1):
            try:
                text = (page.extract_text() or "").strip()
            except Exception:
                text = ""
            if text:
                out[idx] = text
        return out

    def extract_with_pymupdf() -> dict[int, str]:
        out: dict[int, str] = {}
        if fitz is None:
            return out
        try:
            doc = fitz.open(str(path))
        except Exception:
            return out
        for i, page in enumerate(doc, start=1):
            try:
                # "text" with sort tends to retain rotated/positioned blocks better.
                text = (page.get_text("text", sort=True) or "").strip()
            except Exception:
                text = ""
            if text:
                out[i] = text
        doc.close()
        return out

    def merge_page_text(a: str, b: str) -> str:
        a_lines = [ln.strip() for ln in a.splitlines() if ln.strip()]
        b_lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
        seen: set[str] = set()
        merged: list[str] = []
        for ln in a_lines + b_lines:
            key = re.sub(r"\s+", " ", ln).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            merged.append(ln)
        return "\n".join(merged).strip()

    pypdf_pages = extract_with_pypdf()
    pymupdf_pages = extract_with_pymupdf()
    all_page_ids = sorted(set(pypdf_pages.keys()) | set(pymupdf_pages.keys()))

    ocr_pages: dict[int, str] = {}
    if _env_flag("OCR_ENABLED", False) and fitz is not None:
        threshold = _env_int("OCR_MIN_TEXT_CHARS", 80)
        try:
            doc = fitz.open(str(path))
            candidate_page_ids = list(range(1, len(doc) + 1))
            doc.close()
        except Exception:
            candidate_page_ids = all_page_ids

        low_text_pages: list[int] = []
        for page_id in candidate_page_ids:
            merged = merge_page_text(
                pypdf_pages.get(page_id, ""),
                pymupdf_pages.get(page_id, ""),
            )
            if len(merged.strip()) < threshold:
                low_text_pages.append(page_id)
        ocr_pages = _ocr_pdf_pages(path, low_text_pages)
        all_page_ids = sorted(set(all_page_ids) | set(ocr_pages.keys()))

    pages: list[str] = []
    source_type = Chunk.SourceType.TEXT_LAYER
    for page_id in all_page_ids:
        text = merge_page_text(
            pypdf_pages.get(page_id, ""),
            pymupdf_pages.get(page_id, ""),
        ).strip()
        ocr_text = ocr_pages.get(page_id, "").strip()
        if ocr_text:
            if text:
                text = f"{text}\n\n[OCR]\n{ocr_text}".strip()
            else:
                text = ocr_text
            source_type = Chunk.SourceType.PAGE_OCR
        if not text:
            continue
        pages.append(f"[Page {page_id}]\n{text}")
    return "\n\n".join(pages).strip(), source_type


def _read_document_text(document: Document) -> tuple[str, str, list[HTMLBlock], str, str]:
    path = Path(document.storage_path)
    kind = _detect_content_kind(document)
    raw = ""
    blocks: list[HTMLBlock] = []
    title_text = ""
    source_type = Chunk.SourceType.TEXT_LAYER
    if kind == "pdf":
        raw, source_type = _extract_pdf_text(path)
    else:
        raw = path.read_text(encoding="utf-8", errors="ignore")

    if kind == "html":
        parser = _HTMLTextExtractor()
        parser.feed(raw)
        text = parser.text()
        blocks = parser.blocks()
        title_text = parser.title_text()
    else:
        text = raw

    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip(), kind, blocks, title_text, source_type


def _split_markdown_blocks(text: str) -> list[str]:
    # Keep headers/code fences as chunk boundaries when possible.
    parts = re.split(r"(\n```[\s\S]*?```\n|^#{1,6}\s.+$)", text, flags=re.MULTILINE)
    blocks = []
    for part in parts:
        part = part.strip()
        if part:
            blocks.append(part)
    return blocks


def _dedupe_consecutive_lines(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines()]
    out: list[str] = []
    for ln in lines:
        if not ln:
            if out and out[-1] == "":
                continue
            out.append("")
            continue
        if out and out[-1] == ln:
            continue
        out.append(ln)
    return "\n".join(out).strip()


def _dedupe_repeated_paragraphs(text: str) -> str:
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    seen: set[str] = set()
    out: list[str] = []
    for p in paras:
        key = re.sub(r"\s+", " ", p).strip().lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(p)
    return "\n\n".join(out).strip()


def _build_html_chunks_with_sections(
    blocks: list[HTMLBlock], chunk_size: int, doc_title: str = ""
) -> list[tuple[str, str]]:
    chunks: list[tuple[str, str]] = []
    current_section = ""
    current = ""

    def flush():
        nonlocal current
        text = _dedupe_consecutive_lines(current)
        text = _dedupe_repeated_paragraphs(text)
        if text:
            final_section = current_section
            if not final_section:
                first_line = text.splitlines()[0].strip() if text.splitlines() else ""
                final_section = (doc_title or first_line)[:255]
            chunks.append((final_section, text))
        current = ""

    for block in blocks:
        text = block.text.strip()
        if not text:
            continue
        if block.tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            current_section = text[:255]
            # Include heading as boundary marker.
            heading_text = f"# {text}"
            candidate = f"{current}\n\n{heading_text}".strip() if current else heading_text
            if len(candidate) > chunk_size and current:
                flush()
                current = heading_text
            else:
                current = candidate
            continue

        if block.tag in {"pre", "code"}:
            block_text = f"```text\n{text}\n```"
        else:
            block_text = text

        candidate = f"{current}\n\n{block_text}".strip() if current else block_text
        if len(candidate) > chunk_size and current:
            flush()
            current = block_text
        else:
            current = candidate

    flush()
    return chunks


def chunk_text(
    text: str,
    chunk_size: int = 1200,
    overlap: int = 200,
    kind: str = "plain",
) -> list[str]:
    if not text:
        return []

    if kind == "markdown":
        paragraphs = _split_markdown_blocks(text)
    else:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]

    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) <= chunk_size:
            current = candidate
            continue

        if current:
            chunks.append(current)

        # If paragraph itself is too large, split by hard window.
        if len(para) > chunk_size:
            start = 0
            while start < len(para):
                end = min(start + chunk_size, len(para))
                window = para[start:end].strip()
                if window:
                    chunks.append(window)
                if end >= len(para):
                    break
                start = max(0, end - overlap)
            current = ""
        else:
            current = para

    if current:
        chunks.append(current)
    return chunks


def build_chunks_for_document(document: Document, chunk_size: int = 1200, overlap: int = 200) -> int:
    text, kind, blocks, doc_title, source_type = _read_document_text(document)
    sectioned_pieces: list[tuple[str, str]] = []
    if kind == "html" and blocks:
        sectioned_pieces = _build_html_chunks_with_sections(
            blocks, chunk_size=chunk_size, doc_title=doc_title
        )
    else:
        pieces = chunk_text(text, chunk_size=chunk_size, overlap=overlap, kind=kind)
        sectioned_pieces = [("", p) for p in pieces]

    # Rebuild text chunks for deterministic reruns.
    document.chunks.filter(chunk_type=Chunk.ChunkType.TEXT).delete()

    for section_title, piece in sectioned_pieces:
        Chunk.objects.create(
            document=document,
            page_number=1,
            chunk_type=Chunk.ChunkType.TEXT,
            source_type=source_type,
            section_title=section_title,
            content=piece,
        )
    return len(sectioned_pieces)
