import hashlib
from pathlib import Path

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.documents.models import Document
from apps.jobs.services import enqueue_ingestion_job


def _guess_source_type(file_name: str) -> str:
    ext = Path(file_name).suffix.lower()
    if ext == ".pdf":
        return Document.SourceType.PDF
    if ext in {".html", ".htm"}:
        return Document.SourceType.HTML
    if ext in {".md", ".markdown"}:
        return Document.SourceType.MARKDOWN
    if ext in {".doc", ".docx"}:
        return Document.SourceType.WORD
    if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        return Document.SourceType.IMAGE
    return Document.SourceType.OTHER


def _save_uploaded_file(upload) -> tuple[str, str]:
    upload_root = Path(settings.BASE_DIR) / "storage" / "documents"
    upload_root.mkdir(parents=True, exist_ok=True)

    file_bytes = upload.read()
    checksum = hashlib.sha256(file_bytes).hexdigest()
    final_name = f"{checksum}_{upload.name}"
    final_path = upload_root / final_name
    final_path.write_bytes(file_bytes)
    return str(final_path), checksum


@require_http_methods(["POST"])
@csrf_exempt
def upload_document(request):
    if "file" not in request.FILES:
        return JsonResponse({"error": "file is required"}, status=400)

    upload = request.FILES["file"]
    title = (request.POST.get("title") or upload.name).strip()
    source_type = (request.POST.get("source_type") or _guess_source_type(upload.name)).strip().lower()
    if source_type not in {choice[0] for choice in Document.SourceType.choices}:
        return JsonResponse({"error": "invalid source_type"}, status=400)

    storage_path, checksum = _save_uploaded_file(upload)
    document = Document.objects.create(
        title=title,
        source_type=source_type,
        storage_path=storage_path,
        checksum=checksum,
    )
    job = enqueue_ingestion_job(document)

    return JsonResponse(
        {
            "document": {
                "id": document.id,
                "title": document.title,
                "source_type": document.source_type,
                "storage_path": document.storage_path,
                "checksum": document.checksum,
                "created_at": document.created_at.isoformat(),
            },
            "ingestion_job": {
                "id": job.id,
                "status": job.status,
                "created_at": job.created_at.isoformat(),
            },
        },
        status=201,
    )


@require_http_methods(["GET"])
def get_document(_request, document_id: int):
    document = get_object_or_404(Document, pk=document_id)
    latest_job = document.jobs.order_by("-created_at").first()

    return JsonResponse(
        {
            "id": document.id,
            "title": document.title,
            "source_type": document.source_type,
            "storage_path": document.storage_path,
            "checksum": document.checksum,
            "created_at": document.created_at.isoformat(),
            "updated_at": document.updated_at.isoformat(),
            "latest_ingestion_job": (
                {
                    "id": latest_job.id,
                    "status": latest_job.status,
                    "error_message": latest_job.error_message,
                    "created_at": latest_job.created_at.isoformat(),
                    "updated_at": latest_job.updated_at.isoformat(),
                }
                if latest_job
                else None
            ),
        }
    )


@require_http_methods(["GET"])
def get_document_chunks(_request, document_id: int):
    document = get_object_or_404(Document, pk=document_id)
    chunks = document.chunks.order_by("id")[:100]
    return JsonResponse(
        {
            "document_id": document.id,
            "chunk_count": document.chunks.count(),
            "chunks": [
                {
                    "id": c.id,
                    "chunk_type": c.chunk_type,
                    "source_type": c.source_type,
                    "section_title": c.section_title,
                    "content": c.content,
                    "content_length": len(c.content),
                    "embedding_dim": c.embedding_dim,
                    "has_embedding": bool(c.embedding),
                }
                for c in chunks
            ],
        }
    )
