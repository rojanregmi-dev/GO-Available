"""Verify each token locally. Only the stable subject-to-account mapping is reusable."""

import time
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

import jwt
from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import AuthenticationFailed

from .http import DependencyUnavailable, get_json


@dataclass(frozen=True)
class Principal:
    subject: UUID
    expires_at: int


@dataclass(frozen=True)
class Caller:
    user_id: UUID
    authorization: str
    subject: UUID
    expires_at: int


@lru_cache(maxsize=4)
def keys(url):
    return jwt.PyJWKClient(url, timeout=1.5)


def verify(token):
    if not settings.SUPABASE_JWKS_URL:
        raise DependencyUnavailable("Token verification is unavailable.")
    try:
        if len(token) > 16384 or jwt.get_unverified_header(token).get("alg") != "ES256":
            raise ValueError
        signing = keys(settings.SUPABASE_JWKS_URL).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing.key,
            algorithms=["ES256"],
            issuer=settings.SUPABASE_JWT_ISSUER,
            audience=settings.SUPABASE_JWT_AUDIENCE,
            options={"require": ["sub", "exp"]},
        )
        return Principal(UUID(claims["sub"]), int(claims["exp"]))
    except jwt.exceptions.PyJWKClientConnectionError as exc:
        raise DependencyUnavailable("Token verification is unavailable.") from exc
    except (
        jwt.PyJWTError,
        ValueError,
        TypeError,
        AttributeError,
        OverflowError,
    ) as exc:
        raise AuthenticationFailed("Invalid bearer token.") from exc


def principal(request):
    if not hasattr(request, "_goa_principal"):
        parts = request.headers.get("Authorization", "").split()
        if len(parts) != 2 or parts[0] != "Bearer":
            raise AuthenticationFailed("A bearer token is required.")
        request._goa_principal = verify(parts[1])
    return request._goa_principal


def get_caller(request):
    identity = principal(request)
    authorization = "Bearer " + request.headers["Authorization"].split()[1]
    key = f"goa:identity:{settings.SUPABASE_JWT_ISSUER}:{settings.ACCOUNT_SERVICE_URL}:{identity.subject}"
    user_id = cache.get(key)
    if user_id is None:
        data = get_json(
            settings.ACCOUNT_SERVICE_URL, "/api/v1/account/me", authorization, "Account"
        )
        try:
            user_id = UUID(data["user_id"])
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise DependencyUnavailable(
                "Account Service returned an invalid response."
            ) from exc
        # Worker-local, short-lived, positive entries only. Never store a bearer token.
        cache.set(
            key, user_id, timeout=min(30, max(0, identity.expires_at - time.time()))
        )
    if identity.expires_at <= time.time():
        raise AuthenticationFailed("Expired bearer token.")
    return Caller(user_id, authorization, identity.subject, identity.expires_at)
