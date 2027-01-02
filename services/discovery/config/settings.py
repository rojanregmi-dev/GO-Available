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


def env_bool(name, default=False):
    return os.getenv(name, str(default)).lower() == "true"


def env_list(name, default=""):
    return [
        value.strip() for value in os.getenv(name, default).split(",") if value.strip()
    ]


def env_int(name, default):
    raw = os.getenv(name)
    if raw in (None, ""):
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} must be a whole number.") from exc


DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY and DEBUG:
    SECRET_KEY = "dev-only-insecure-secret-key"
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY environment variable is required.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
CORS_ALLOWED_ORIGINS = env_list(
    "DJANGO_CORS_ALLOWED_ORIGINS",
    "http://127.0.0.1:5173,http://localhost:5173",
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "api",
]

MIDDLEWARE = [
    "api.cors.CorsMiddleware",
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

DATABASE_URL = os.getenv("DATABASE_URL", "")
if not DATABASE_URL:
    raise ImproperlyConfigured("DATABASE_URL environment variable is required.")

DATABASES = {
    "default": dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=600,
        conn_health_checks=True,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 256 * 1024
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "EXCEPTION_HANDLER": "api.exception_handlers.api_exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "discovery_write": os.getenv("DISCOVERY_WRITE_THROTTLE_RATE", "30/minute"),
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "GO Available Discovery Service API",
    "DESCRIPTION": (
        "Location, nearby, and feed APIs for GO Available. "
        "Listings reference Account users by stable user_id."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "APPEND_COMPONENTS": {
        "securitySchemes": {
            "bearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT",
            }
        }
    },
}

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
if SUPABASE_URL:
    parsed_supabase_url = urlsplit(SUPABASE_URL)
    if (
        not parsed_supabase_url.hostname
        or parsed_supabase_url.path
        or parsed_supabase_url.query
        or parsed_supabase_url.fragment
        or parsed_supabase_url.username
        or parsed_supabase_url.password
        or parsed_supabase_url.scheme not in ({"http", "https"} if DEBUG else {"https"})
    ):
        raise ImproperlyConfigured("SUPABASE_URL must be a project origin URL.")
SUPABASE_JWKS_URL = (
    f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json" if SUPABASE_URL else ""
)
SUPABASE_JWT_AUDIENCE = os.getenv("SUPABASE_JWT_AUDIENCE", "authenticated")
SUPABASE_JWT_ISSUER = f"{SUPABASE_URL}/auth/v1" if SUPABASE_URL else ""
ALLOW_DEV_AUTH_HEADER = env_bool("ALLOW_DEV_AUTH_HEADER", False)
ENABLE_API_DOCS = env_bool("ENABLE_API_DOCS", DEBUG)

if ALLOW_DEV_AUTH_HEADER and not DEBUG:
    raise ImproperlyConfigured("ALLOW_DEV_AUTH_HEADER requires DJANGO_DEBUG=true.")
if not DEBUG and not SUPABASE_URL:
    raise ImproperlyConfigured("SUPABASE_URL is required in production.")

DISCOVERY_DEFAULT_RADIUS_METERS = env_int("DISCOVERY_DEFAULT_RADIUS_METERS", 8000)
DISCOVERY_FEED_LIMIT = env_int("DISCOVERY_FEED_LIMIT", 50)
DISCOVERY_POSTGIS = env_bool("DISCOVERY_POSTGIS", False)

SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", False)
SESSION_COOKIE_SECURE = env_bool("DJANGO_SESSION_COOKIE_SECURE", not DEBUG)
CSRF_COOKIE_SECURE = env_bool("DJANGO_CSRF_COOKIE_SECURE", not DEBUG)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = os.getenv("DJANGO_SECURE_REFERRER_POLICY", "same-origin")
if not DEBUG:
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

if env_bool("DJANGO_TRUST_PROXY_SSL_HEADER", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LOG_LEVEL = os.getenv("DJANGO_LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s [%(name)s] %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
    },
    "loggers": {
        "django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "api": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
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
from goa_runtime.config import require_secret

NOTIFICATION_INGEST_KEY = require_secret("NOTIFICATION_INGEST_KEY", DEBUG)

REDIS_URL = os.getenv("REDIS_URL", "").strip()

SERVICE_NAME = "discovery"
RATE_LIMIT_REDIS_URL = os.getenv("RATE_LIMIT_REDIS_URL", "").strip() or REDIS_URL
if not RATE_LIMIT_REDIS_URL and not DEBUG:
    raise ImproperlyConfigured("Set RATE_LIMIT_REDIS_URL or REDIS_URL in production.")
RATE_LIMIT_NAMESPACE = os.getenv("RATE_LIMIT_NAMESPACE", "goa")
MIDDLEWARE.append("goa_runtime.limits.RequestLimit")
MIDDLEWARE.append("goa_runtime.security.Harden")

HTTP_IP_PER_MINUTE = int(os.getenv("HTTP_IP_PER_MINUTE", "3000"))

LOGGING["formatters"]["json"] = {"()": "goa_runtime.observability.JsonLog"}
LOGGING["handlers"]["console"]["formatter"] = "json"
MIDDLEWARE.insert(0, "goa_runtime.observability.Observe")

from goa_runtime.observability import tracker

tracker()
