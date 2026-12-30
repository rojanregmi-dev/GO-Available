"""Probe the container over loopback, even when ALLOWED_HOSTS excludes localhost."""

from http.client import HTTPConnection
import os


def main():
    host = (
        os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1").split(",")[0].strip().lstrip(".")
    )
    conn = HTTPConnection("127.0.0.1", int(os.getenv("PORT", "8000")), timeout=3)
    try:
        conn.request(
            "GET",
            "/api/v1/health",
            headers={
                "Host": host if host and host != "*" else "localhost",
                "X-Forwarded-Proto": "https",
            },
        )
        if conn.getresponse().status != 200:
            raise SystemExit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
