import os

from django.core.exceptions import ImproperlyConfigured


def require_secret(name, debug):
    value = os.getenv(name, "").strip()
    if not debug and not value:
        raise ImproperlyConfigured(f"{name} is required in production.")
    return value


def harden_settings(settings, debug):
    settings["DATA_UPLOAD_MAX_MEMORY_SIZE"] = 256 * 1024
    if not debug:
        settings["SECURE_HSTS_SECONDS"] = 31536000
        settings["SECURE_HSTS_INCLUDE_SUBDOMAINS"] = True
        settings["SECURE_REFERRER_POLICY"] = settings.get(
            "SECURE_REFERRER_POLICY", "same-origin"
        )


def logging_config():
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {"format": "%(asctime)s %(levelname)s [%(name)s] %(message)s"}
        },
        "handlers": {
            "console": {"class": "logging.StreamHandler", "formatter": "standard"}
        },
        "loggers": {
            name: {
                "handlers": ["console"],
                "level": os.getenv("DJANGO_LOG_LEVEL", "INFO"),
                "propagate": False,
            }
            for name in ("django", "api", "goa_runtime")
        },
    }


def postgres_pool(database):
    if database["ENGINE"] != "django.db.backends.postgresql":
        return
    limit = int(os.getenv("DB_POOL_MAX_SIZE", "5"))
    if limit < 1:
        raise ImproperlyConfigured("DB_POOL_MAX_SIZE must be positive.")
    # Django releases connections to psycopg after each request, including ASGI.
    database["CONN_MAX_AGE"] = 0
    database.setdefault("OPTIONS", {})["pool"] = {
        "min_size": 0,
        "max_size": limit,
        "timeout": 3,
        "max_lifetime": 600,
    }
