"""Atomic fixed windows shared by all workers serving the same deployment."""

from functools import lru_cache
from hashlib import sha256

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry
from rest_framework.throttling import BaseThrottle, SimpleRateThrottle

from .http import DependencyUnavailable
from .identity import principal
from .observability import metric

PROBES = {"/api/v1/health", "/api/v1/ready"}
WINDOW = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
if count > tonumber(ARGV[2]) then return math.max(1, redis.call('TTL', KEYS[1])) end
return 0
"""


@lru_cache(maxsize=4)
def store(url):
    return Redis.from_url(
        url,
        socket_connect_timeout=0.3,
        socket_timeout=0.3,
        retry=Retry(NoBackoff(), 0),
        max_connections=32,
    )


def retry_after(scope, identity, limit, seconds=60):
    digest = sha256(str(identity).encode()).hexdigest()
    key = f"{settings.RATE_LIMIT_NAMESPACE}:{settings.SERVICE_NAME}:{scope}:{digest}"
    if settings.RATE_LIMIT_REDIS_URL:
        try:
            return store(settings.RATE_LIMIT_REDIS_URL).eval(
                WINDOW, 1, key, seconds, limit
            )
        except (RedisError, OSError, ValueError) as exc:
            raise DependencyUnavailable("Rate limit storage unavailable.") from exc
    if not settings.DEBUG:
        raise DependencyUnavailable("Rate limit storage unavailable.")
    # Offline preview only. No production fallback to independent worker budgets.
    cache.add(key, 0, timeout=seconds)
    try:
        return seconds if cache.incr(key) > limit else 0
    except ValueError:
        return 1


class RequestLimit:
    """Limit invalid credentials before JWT or upstream work. Ignore client-supplied XFF."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == "/api/v1/ready" and settings.RATE_LIMIT_REDIS_URL:
            try:
                store(settings.RATE_LIMIT_REDIS_URL).ping()
                metric("redis", 1, "g")
            except (RedisError, OSError, ValueError):
                metric("redis", 0, "g")
                return JsonResponse(
                    {
                        "status": "unready",
                        "service": settings.SERVICE_NAME,
                        "rate_limits": "unavailable",
                    },
                    status=503,
                    headers={"Retry-After": "5"},
                )
        if request.path.startswith("/api/v1/") and request.path not in PROBES:
            try:
                wait = retry_after(
                    "ip", request.META.get("REMOTE_ADDR"), settings.HTTP_IP_PER_MINUTE
                )
            except DependencyUnavailable:
                return JsonResponse(
                    {"detail": "Rate limit storage unavailable."},
                    status=503,
                    headers={"Retry-After": "5"},
                )
            if wait:
                return JsonResponse(
                    {"detail": "Too many requests."},
                    status=429,
                    headers={"Retry-After": str(wait)},
                )
        return self.get_response(request)


class UserThrottle(BaseThrottle):
    def allow_request(self, request, view):
        if (
            request.path in PROBES
            or request.method == "OPTIONS"
            or not request.headers.get("Authorization")
        ):
            return True
        read = request.method in ("GET", "HEAD")
        self.delay = retry_after(
            "read" if read else "write",
            principal(request).subject,
            settings.USER_READ_PER_MINUTE if read else settings.USER_WRITE_PER_MINUTE,
        )
        return not self.delay

    def wait(self):
        return self.delay


class WriteThrottle(SimpleRateThrottle):
    """Preserve the existing DRF scope rates across JWT refreshes."""

    def get_rate(self):
        return settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {}).get(self.scope)

    def allow_request(self, request, view):
        if request.method in ("GET", "HEAD", "OPTIONS") or self.rate is None:
            return True
        from api.auth import AuthenticationError, get_current_user_from_headers

        try:
            subject = get_current_user_from_headers(request.headers).supabase_user_id
        except AuthenticationError:
            # Invalid requests already share the IP budget and will be rejected by the view.
            return True
        self.delay = retry_after(self.scope, subject, self.num_requests, self.duration)
        return not self.delay

    def wait(self):
        return self.delay
