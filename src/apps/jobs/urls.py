from django.urls import path

from .views import get_ingestion_job, hard_reset_test_data, reset_test_data, run_ingestion_job_now

urlpatterns = [
    path("ingestion/<int:job_id>", get_ingestion_job),
    path("ingestion/<int:job_id>/run", run_ingestion_job_now),
    path("test/reset", reset_test_data),
    path("test/hard-reset", hard_reset_test_data),
]
