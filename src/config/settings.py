from pathlib import Path
import os

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-secret-key")
DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "*").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.common",
    "apps.documents",
    "apps.ingestion",
    "apps.search",
    "apps.chat",
    "apps.jobs",
    "apps.ui",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Taipei"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Cost-control defaults from architecture decisions.
GRAPHIFY_QUERY_LLM_SUMMARY = os.getenv("GRAPHIFY_QUERY_LLM_SUMMARY", "false").lower() == "true"
GRAPHIFY_USE_PRECOMPUTED_SUMMARY = (
    os.getenv("GRAPHIFY_USE_PRECOMPUTED_SUMMARY", "true").lower() == "true"
)
GRAPHIFY_BUILD_TIME_VLM = os.getenv("GRAPHIFY_BUILD_TIME_VLM", "true").lower() == "true"
GRAPHIFY_BUILD_TIME_LLM_GRAPH = (
    os.getenv("GRAPHIFY_BUILD_TIME_LLM_GRAPH", "false").lower() == "true"
)

# Embedding provider/model are intentionally left configurable.
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "")
EMBEDDING_TARGET = os.getenv("EMBEDDING_TARGET", "docker_ubuntu")
EMBEDDING_TIMEOUT_SECONDS = float(os.getenv("EMBEDDING_TIMEOUT_SECONDS", "30"))
EMBEDDING_API_KEY = os.getenv("EMBEDDING_API_KEY", "")
EMBEDDING_BASE_URL_WINDOWS = os.getenv("EMBEDDING_BASE_URL_WINDOWS", "http://127.0.0.1:8080")
EMBEDDING_BASE_URL_DOCKER = os.getenv("EMBEDDING_BASE_URL_DOCKER", "http://127.0.0.1:18080")

# Hybrid retrieval tuning
HYBRID_RRF_K = int(os.getenv("HYBRID_RRF_K", "60"))
HYBRID_SECTION_TITLE_BOOST = float(os.getenv("HYBRID_SECTION_TITLE_BOOST", "0.15"))

# LLM (answer generation) provider config
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
