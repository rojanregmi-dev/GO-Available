"""Correlate service calls without logging URLs, bodies, tokens or peer identities."""

from contextlib import suppress
import json
import logging
import os
import re
import socket
import threading
import time
from contextvars import ContextVar
from functools import lru_cache
from uuid import uuid4

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

request_id = ContextVar("request_id", default=None)
span = ContextVar("span", default=None)
log = logging.getLogger("api.requests")
PROBES = {"/api/v1/health", "/api/v1/ready"}
_inflight = 0
_inflight_lock = threading.Lock()


def trace_headers():
    if not request_id.get():
        return {}
    return {"X-Request-ID": request_id.get(), "X-Parent-Span": span.get()}


class JsonLog(logging.Formatter):
    def format(self, record):
        data = dict(
            service=settings.SERVICE_NAME,
            level=record.levelname,
            timestamp=record.created,
            request_id=request_id.get(),
            span=span.get(),
            logger=record.name,
        )
        if hasattr(record, "fields"):
            data.update(record.fields)
        else:
            # Framework messages can contain untrusted URLs and database values.
            data["event"] = (
                str(record.msg) if record.name.startswith("api") else record.name
            )
        if record.exc_info and record.exc_info[0]:
            data["exception"] = record.exc_info[0].__name__
        return json.dumps(data)


@lru_cache(maxsize=1)
def sender(host, port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.connect((host, port))
    sock.setblocking(False)
    return sock


def metric(name, value=1, kind="c"):
    host = os.getenv("STATSD_HOST")
    if host:
        try:
            sender(host, int(os.getenv("STATSD_PORT", "9125"))).send(
                f"goa.{settings.SERVICE_NAME}.{name}:{value}|{kind}".encode()
            )
        except (OSError, ValueError):
            pass


def traffic_kind(request):
    if request.path in PROBES:
        return "probe"
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return "read"
    return "write"


def max_inflight():
    try:
        return max(0, int(os.getenv("GOA_MAX_INFLIGHT", "16")))
    except ValueError:
        return 16


def inflight():
    with _inflight_lock:
        return _inflight


def admit(request):
    """Keep probes alive. Shed user traffic when this process is at its cap."""
    global _inflight
    if request.path in PROBES:
        return True
    with _inflight_lock:
        if _inflight >= max_inflight():
            return False
        _inflight += 1
        metric("inflight", _inflight, "g")
        return True


def release(request):
    global _inflight
    if request.path in PROBES:
        return
    with _inflight_lock:
        _inflight = max(0, _inflight - 1)
        metric("inflight", _inflight, "g")


def scrub(event, hint):
    for field in ("request", "user", "extra", "breadcrumbs", "contexts", "logentry"):
        event.pop(field, None)
    for exc in event.get("exception", {}).get("values", []):
        for frame in exc.get("stacktrace", {}).get("frames", []):
            frame.pop("vars", None)
    return event


@lru_cache(maxsize=1)
def tracker():
    if os.getenv("SENTRY_DSN"):
        import sentry_sdk
        from sentry_sdk.integrations.django import DjangoIntegration
        from sentry_sdk.integrations.logging import LoggingIntegration

        debug = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
        sentry_sdk.init(
            dsn=os.environ["SENTRY_DSN"],
            data_collection={
                "user_info": False,
                "http_bodies": [],
                "stack_frame_variables": False,
            },
            traces_sample_rate=1.0 if debug else 0.1,
            before_send=scrub,
            environment="development" if debug else "production",
            integrations=[
                DjangoIntegration(),
                LoggingIntegration(event_level=None),
            ],
        )
        return sentry_sdk


class Observe(MiddlewareMixin):
    def __init__(self, get_response):
        super().__init__(get_response)
        self.sdk = tracker()
        if self.sdk:
            self.sdk.set_tag("service", settings.SERVICE_NAME)

    def process_exception(self, request, exception):
        if self.sdk:
            with suppress(Exception):
                self.sdk.capture_exception(
                    exception,
                    tags={
                        "request_id": request_id.get(),
                        "service": settings.SERVICE_NAME,
                    },
                )

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID", "")
        parent = request.headers.get("X-Parent-Span", "")
        rid = incoming if re.fullmatch("[a-f0-9]{32}", incoming) else uuid4().hex
        rid_token = request_id.set(rid)
        span_token = span.set(uuid4().hex[:16])
        start = time.monotonic()
        status = 500
        admitted = False
        kind = traffic_kind(request)
        try:
            if not admit(request):
                status = 503
                metric("shed")
                response = JsonResponse(
                    {"detail": "This service is busy. Try again shortly."},
                    status=503,
                    headers={"Retry-After": "1", "X-Request-ID": rid},
                )
                return response
            admitted = request.path not in PROBES
            response = self.get_response(request)
            status = response.status_code
            response["X-Request-ID"] = rid
            return response
        finally:
            if admitted:
                release(request)
            elapsed = round(1000 * (time.monotonic() - start), 2)
            route = getattr(getattr(request, "resolver_match", None), "route", None)
            log.info(
                "http",
                extra={
                    "fields": dict(
                        event="http",
                        method=request.method,
                        kind=kind,
                        parent=parent if re.fullmatch("[a-f0-9]{16}", parent) else None,
                        route=route,
                        status=status,
                        duration_ms=elapsed,
                    )
                },
            )
            metric(f"{kind}.latency", elapsed, "ms")
            metric(f"{kind}.requests")
            if kind != "probe":
                metric("latency", elapsed, "ms")
                metric("requests")
                metric("errors", int(status >= 500))
                metric("client_errors", int(400 <= status < 500 and status != 429))
                metric("throttled", int(status == 429))
                metric("unavailable", int(status == 503))
            if request.path == "/api/v1/ready":
                metric("ready", int(status == 200), "g")
            if os.getenv("STATSD_HOST") and connection.settings_dict.get(
                "OPTIONS", {}
            ).get("pool"):
                with suppress(Exception):
                    pool = connection.pool
                    stats = pool.get_stats()
                    used = stats["pool_size"] - stats["pool_available"]
                    metric("pool", round(100 * used / max(pool.max_size, 1)), "g")
            span.reset(span_token)
            request_id.reset(rid_token)

    async_capable = False
