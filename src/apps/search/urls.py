from django.urls import path

from .views import embed_debug, query

urlpatterns = [
    path("query", query),
    path("embed-debug", embed_debug),
]
