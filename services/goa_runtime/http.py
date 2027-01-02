"""Read-only, bounded service calls. Authorization decisions are never cached here."""

import json
import threading
import time
from functools import lru_cache

import urllib3
from .observability import metric, trace_headers
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    NotFound,
    Throttled,
)


class DependencyUnavailable(APIException):
    status_code = 503
    wait = 5


class Circuit:
    """Per origin and worker. Only one request probes recovery."""

    def __init__(self):
        self.lock = threading.Lock()
        self.failures = 0
        self.retry_at = 0

    def enter(self):
        with self.lock:
            if self.retry_at > time.monotonic():
                metric("circuit_open", 1, "g")
                raise DependencyUnavailable("Service temporarily unavailable.")
            if self.retry_at:
                self.retry_at = float("inf")

    def finish(self, failed):
        with self.lock:
            if failed:
                self.failures += 1
                if self.failures >= 3:
                    self.retry_at = time.monotonic() + 5
            else:
                self.failures = self.retry_at = 0
                metric("circuit_open", 0, "g")


@lru_cache(maxsize=8)
def circuit(origin):
    return Circuit()


pool = urllib3.PoolManager(
    num_pools=8, maxsize=12, block=True, cert_reqs="CERT_REQUIRED"
)


def read(origin, path, headers, limit):
    for attempt in range(2):
        try:
            response = pool.request(
                "GET",
                origin + path,
                headers=headers,
                redirect=False,
                retries=False,
                timeout=urllib3.Timeout(connect=0.4, read=1, total=1.4),
                pool_timeout=0.25,
                preload_content=False,
                decode_content=False,
            )
        except (
            urllib3.exceptions.ConnectTimeoutError,
            urllib3.exceptions.NewConnectionError,
            urllib3.exceptions.ReadTimeoutError,
            urllib3.exceptions.TimeoutError,
        ):
            if attempt:
                raise
            continue
        try:
            if response.status in (502, 503, 504) and not attempt:
                continue
            if response.status != 200:
                return response.status, None
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("Upstream response exceeds limit")
            return response.status, json.loads(raw)
        finally:
            if not response.isclosed():
                response.close()
            response.release_conn()


def get_json(origin, path, authorization, dependency, *, headers=None):
    if not origin:
        raise DependencyUnavailable(f"{dependency} Service is unavailable.")
    breaker = circuit(origin)
    breaker.enter()
    failed = True
    try:
        status, data = read(
            origin,
            path,
            {
                "Authorization": authorization,
                "Accept": "application/json",
                **(headers or {}),
                **trace_headers(),
            },
            4 * 1024 * 1024 if dependency == "Discovery" else 64 * 1024,
        )
        failed = status >= 500
        if status == 200:
            return data
        if status == 401:
            raise AuthenticationFailed("Invalid bearer token.")
        if status == 404 and dependency in ("Account", "Discovery", "Social"):
            raise NotFound(
                "GO account not found."
                if dependency == "Account"
                else (
                    "Party chat not found."
                    if dependency == "Discovery"
                    else "Group not found."
                )
            )
        if status == 429:
            raise Throttled(wait=5)
        raise DependencyUnavailable(f"{dependency} Service is unavailable.")
    except (urllib3.exceptions.HTTPError, OSError, ValueError, RecursionError) as exc:
        raise DependencyUnavailable(f"{dependency} Service is unavailable.") from exc
    finally:
        breaker.finish(failed)
