import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
# Each service starts in its own directory, alongside the shared runtime.
sys.path.append(str(BASE_DIR.parent))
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
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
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
from goa_runtime.config import require_secret

SOCIAL_MESSAGING_KEY = require_secret("SOCIAL_MESSAGING_KEY", DEBUG)
NOTIFICATION_INGEST_KEY = require_secret("NOTIFICATION_INGEST_KEY", DEBUG)
DATA_UPLOAD_MAX_MEMORY_SIZE = 256 * 1024

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_THROTTLE_CLASSES": ["goa_runtime.limits.UserThrottle"],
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

SUPABASE_URL = service_origin("SUPABASE_URL")
if not SUPABASE_URL and not DEBUG:
    raise ImproperlyConfigured("SUPABASE_URL is required in production.")
SUPABASE_JWT_ISSUER = f"{SUPABASE_URL}/auth/v1" if SUPABASE_URL else ""
SUPABASE_JWKS_URL = (
    f"{SUPABASE_JWT_ISSUER}/.well-known/jwks.json" if SUPABASE_URL else ""
)
SUPABASE_JWT_AUDIENCE = os.getenv("SUPABASE_JWT_AUDIENCE", "authenticated")
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
SECURE_SSL_REDIRECT = os.getenv("DJANGO_SECURE_SSL_REDIRECT", "false").lower() == "true"
if not DEBUG:
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
if os.getenv("DJANGO_TRUST_PROXY_SSL_HEADER", "false").lower() == "true":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

from goa_runtime.config import logging_config, postgres_pool

LOGGING = logging_config()
postgres_pool(DATABASES["default"])

SERVICE_NAME = "messaging"
RATE_LIMIT_REDIS_URL = os.getenv("RATE_LIMIT_REDIS_URL", "").strip() or REDIS_URL
if not RATE_LIMIT_REDIS_URL and not DEBUG:
    raise ImproperlyConfigured("Set RATE_LIMIT_REDIS_URL or REDIS_URL in production.")
RATE_LIMIT_NAMESPACE = os.getenv("RATE_LIMIT_NAMESPACE", "goa")
MIDDLEWARE.append("goa_runtime.limits.RequestLimit")
MIDDLEWARE.append("goa_runtime.security.Harden")

HTTP_IP_PER_MINUTE = int(os.getenv("HTTP_IP_PER_MINUTE", "3000"))

USER_READ_PER_MINUTE = int(os.getenv("USER_READ_PER_MINUTE", "600"))
USER_WRITE_PER_MINUTE = int(os.getenv("USER_WRITE_PER_MINUTE", "120"))

WS_CONNECT_PER_MINUTE = int(os.getenv("WS_CONNECT_PER_MINUTE", "120"))
WS_FRAMES_PER_MINUTE = int(os.getenv("WS_FRAMES_PER_MINUTE", "60"))

LOGGING["formatters"]["json"] = {"()": "goa_runtime.observability.JsonLog"}
LOGGING["handlers"]["console"]["formatter"] = "json"
MIDDLEWARE.insert(0, "goa_runtime.observability.Observe")

from goa_runtime.observability import tracker

tracker()
