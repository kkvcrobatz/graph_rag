from django.urls import path

from .views import get_document, get_document_chunks, upload_document

urlpatterns = [
    path("upload", upload_document),
    path("<int:document_id>", get_document),
    path("<int:document_id>/chunks", get_document_chunks),
]
