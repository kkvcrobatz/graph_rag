import json
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.documents.models import Document, ImageAsset
from apps.jobs.models import IngestionJob
from apps.jobs.services import run_ingestion_job


@require_http_methods(["GET"])
def get_ingestion_job(_request, job_id: int):
    job = get_object_or_404(IngestionJob, pk=job_id)
    return JsonResponse(
        {
            "id": job.id,
            "document_id": job.document_id,
            "status": job.status,
            "error_message": job.error_message,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
            "created_at": job.created_at.isoformat(),
            "updated_at": job.updated_at.isoformat(),
        }
    )


@require_http_methods(["POST"])
@csrf_exempt
def run_ingestion_job_now(_request, job_id: int):
    job = get_object_or_404(IngestionJob, pk=job_id)
    job = run_ingestion_job(job)
    return JsonResponse(
        {
            "id": job.id,
            "document_id": job.document_id,
            "status": job.status,
            "error_message": job.error_message,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
            "created_at": job.created_at.isoformat(),
            "updated_at": job.updated_at.isoformat(),
        }
    )


@require_http_methods(["POST"])
@csrf_exempt
def reset_test_data(_request):
    before = {
        "documents": Document.objects.count(),
        "jobs": IngestionJob.objects.count(),
        "images": ImageAsset.objects.count(),
    }

    IngestionJob.objects.all().delete()
    ImageAsset.objects.all().delete()
    Document.objects.all().delete()

    upload_dir = Path(settings.BASE_DIR) / "storage" / "documents"
    removed_files = 0
    if upload_dir.exists():
        for p in upload_dir.glob("*"):
            if p.is_file():
                p.unlink()
                removed_files += 1

    after = {
        "documents": Document.objects.count(),
        "jobs": IngestionJob.objects.count(),
        "images": ImageAsset.objects.count(),
    }
    return JsonResponse(
        {
            "status": "ok",
            "before": before,
            "after": after,
            "storage_documents_removed_files": removed_files,
        }
    )


@require_http_methods(["POST"])
@csrf_exempt
def hard_reset_test_data(_request):
    if not settings.DEBUG:
        return JsonResponse(
            {"status": "forbidden", "error": "Hard reset is disabled outside DEBUG mode."},
            status=403,
        )

    # Reuse normal reset path first.
    base_response = reset_test_data(_request)
    base_payload = json.loads(base_response.content.decode("utf-8"))

    # Reset sqlite autoincrement sequences for deterministic test IDs.
    # TEST ONLY: should not be enabled for pre-release/production workflows.
    sequence_reset = []
    if connection.vendor == "sqlite":
        tables = ["documents_document", "documents_chunk", "documents_imageasset", "jobs_ingestionjob"]
        with connection.cursor() as cursor:
            for table in tables:
                cursor.execute("DELETE FROM sqlite_sequence WHERE name = %s", [table])
                sequence_reset.append(table)

    base_payload["hard_reset"] = {
        "sequence_reset_tables": sequence_reset,
        "warning": "TEST ONLY control. Remove or disable for pre-release/production.",
    }
    return JsonResponse(base_payload)
