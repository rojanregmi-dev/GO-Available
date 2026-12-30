import os
from pathlib import Path
from urllib.parse import urlsplit

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY") or ("local-messaging-only" if DEBUG else "")
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY is required.")

ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "rest_framework",
    "drf_spectacular",
    "api",
]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware"]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

database_url = os.getenv("DATABASE_URL")
if not database_url:
    raise ImproperlyConfigured("DATABASE_URL is required.")
DATABASES = {
    "default": dj_database_url.parse(database_url, conn_health_checks=True),
}


def service_origin(name):
    value = os.getenv(name, "").strip().rstrip("/")
    if not value:
        return ""
    parsed = urlsplit(value)
    if (
        parsed.scheme not in ({"http", "https"} if DEBUG else {"https"})
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ImproperlyConfigured(f"{name} must be a service origin.")
    return value


ACCOUNT_SERVICE_URL = service_origin("ACCOUNT_SERVICE_URL")
SOCIAL_SERVICE_URL = service_origin("SOCIAL_SERVICE_URL")
DISCOVERY_SERVICE_URL = service_origin("DISCOVERY_SERVICE_URL")
SOCIAL_MESSAGING_KEY = os.getenv("SOCIAL_MESSAGING_KEY", "")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "api.dependencies.exception_handler",
}
SPECTACULAR_SETTINGS = {
    "TITLE": "GO A Messaging Service",
    "VERSION": "1.0.0",
    "APPEND_COMPONENTS": {
        "securitySchemes": {
            "bearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT",
            },
        },
    },
}

REDIS_URL = os.getenv("REDIS_URL", "").strip()

WS_ORIGINS = os.getenv(
    "WS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173" if DEBUG else ""
).split(",")
