import json
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID

from django.conf import settings
from django.db import OperationalError
from rest_framework.exceptions import APIException, AuthenticationFailed, NotFound
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class DependencyUnavailable(APIException):
    status_code = 503


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _get_json(origin, path, authorization, dependency, *, headers=None):
    if not origin:
        raise DependencyUnavailable(f"{dependency} Service is unavailable.")
    request = Request(
        origin + path,
        headers={
            "Authorization": authorization,
            "Accept": "application/json",
            **(headers or {}),
        },
    )
    try:
        with build_opener(NoRedirect()).open(request, timeout=3) as response:
            # A party list or admission history can span many activities.
            limit = 4 * 1024 * 1024 if dependency == "Discovery" else 64 * 1024
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("Response too large")
            return json.loads(raw)
    except HTTPError as exc:
        if dependency == "Account" and exc.code == 401:
            raise AuthenticationFailed("Invalid bearer token.") from exc
        if dependency == "Account" and exc.code == 404:
            raise NotFound("GO account not found.") from exc
        if dependency == "Discovery" and exc.code == 404:
            raise NotFound("Party chat not found.") from exc
        raise DependencyUnavailable(f"{dependency} Service is unavailable.") from exc
    except (URLError, OSError, ValueError) as exc:
        raise DependencyUnavailable(f"{dependency} Service is unavailable.") from exc


@dataclass(frozen=True)
class Caller:
    user_id: UUID
    authorization: str


def get_caller(request):
    authorization = request.headers.get("Authorization", "")
    parts = authorization.split()
    if len(parts) != 2 or parts[0] != "Bearer":
        raise AuthenticationFailed("A bearer token is required.")
    authorization = f"Bearer {parts[1]}"
    data = _get_json(
        settings.ACCOUNT_SERVICE_URL, "/api/v1/account/me", authorization, "Account"
    )
    try:
        return Caller(UUID(data["user_id"]), authorization)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise DependencyUnavailable(
            "Account Service returned an invalid response."
        ) from exc


@dataclass(frozen=True)
class MessagingPermission:
    are_friends: bool
    blocked: bool


def get_messaging_permission(caller, peer_id):
    data = _get_json(
        settings.SOCIAL_SERVICE_URL,
        f"/api/v1/social/messaging-permission/{peer_id}",
        caller.authorization,
        "Social",
        headers={"X-Messaging-Key": settings.SOCIAL_MESSAGING_KEY},
    )
    if (
        not isinstance(data, dict)
        or type(data.get("are_friends")) is not bool
        or type(data.get("blocked")) is not bool
    ):
        raise DependencyUnavailable("Social Service returned an invalid response.")
    return MessagingPermission(data["are_friends"], data["blocked"])


def get_party_access(caller, listing_id):
    data = _get_json(
        settings.DISCOVERY_SERVICE_URL,
        f"/api/v1/discovery/listings/{listing_id}/party",
        caller.authorization,
        "Discovery",
    )
    try:
        member_ids = [UUID(member) for member in data["member_ids"]]
        if UUID(data["id"]) != listing_id or type(data["chat_open"]) is not bool:
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise DependencyUnavailable(
            "Discovery Service returned an invalid response."
        ) from exc
    if caller.user_id not in member_ids or not data["chat_open"]:
        raise NotFound("Party chat not found.")
    return data


def exception_handler(exc, context):
    if isinstance(exc, AuthenticationFailed):
        return Response(
            {"detail": str(exc.detail)},
            status=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    if isinstance(exc, DependencyUnavailable):
        return Response(
            {"detail": str(exc.detail)}, status=503, headers={"Retry-After": "5"}
        )
    if isinstance(exc, OperationalError):
        return Response(
            {"detail": "Messaging database is unavailable."},
            status=503,
            headers={"Retry-After": "5"},
        )
    return drf_exception_handler(exc, context)


def accessible_parties(caller):
    rows = _get_json(
        settings.DISCOVERY_SERVICE_URL,
        "/api/v1/discovery/parties",
        caller.authorization,
        "Discovery",
    )
    try:
        return {
            UUID(row["id"]): (
                UUID(row["latest_join"]) if row.get("latest_join") else None
            )
            for row in rows
            if row["chat_open"] is True and row["role"] in ("HOST", "ACCEPTED")
        }
    except (TypeError, KeyError, ValueError, AttributeError) as exc:
        raise DependencyUnavailable("Invalid Discovery response.") from exc
