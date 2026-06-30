import json

from apps.common.providers.embedding import get_embedding_provider
from apps.documents.models import Chunk
from apps.documents.models import Document
from apps.ingestion.services.chunking import build_chunks_for_document
from apps.jobs.models import IngestionJob
from django.utils import timezone


def enqueue_ingestion_job(document: Document) -> IngestionJob:
    # Placeholder queueing function; Celery wiring can call this first.
    return IngestionJob.objects.create(document=document, status=IngestionJob.Status.QUEUED)


def run_ingestion_job(job: IngestionJob) -> IngestionJob:
    job.status = IngestionJob.Status.RUNNING
    job.error_message = ""
    job.started_at = timezone.now()
    job.save(update_fields=["status", "error_message", "started_at", "updated_at"])

    try:
        chunk_count = build_chunks_for_document(job.document)
        provider = get_embedding_provider()
        embedded_count = 0
        chunks = Chunk.objects.filter(document=job.document).order_by("id")
        for chunk in chunks:
            vector = provider.embed(chunk.content)
            chunk.embedding = json.dumps(vector, ensure_ascii=False)
            chunk.embedding_dim = len(vector)
            chunk.save(update_fields=["embedding", "embedding_dim"])
            embedded_count += 1

        job.status = IngestionJob.Status.DONE
        job.finished_at = timezone.now()
        job.error_message = f"chunk_count={chunk_count}; embedded_count={embedded_count}"
        job.save(update_fields=["status", "finished_at", "error_message", "updated_at"])
    except Exception as exc:
        job.status = IngestionJob.Status.FAILED
        job.finished_at = timezone.now()
        job.error_message = str(exc)
        job.save(update_fields=["status", "finished_at", "error_message", "updated_at"])
    return job
