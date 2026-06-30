from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def healthcheck(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz", healthcheck),
    path("", include("apps.ui.urls")),
    path("api/search/", include("apps.search.urls")),
    path("api/documents/", include("apps.documents.urls")),
    path("api/jobs/", include("apps.jobs.urls")),
]
