from dataclasses import dataclass
from uuid import UUID

from django.conf import settings
from django.db import OperationalError
from rest_framework.exceptions import AuthenticationFailed, NotFound
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from goa_runtime.http import DependencyUnavailable, get_json as _get_json
from goa_runtime.identity import Caller, get_caller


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


def get_community_access(caller, community_id):
    data = _get_json(
        settings.SOCIAL_SERVICE_URL,
        f"/api/v1/social/communities/{community_id}/messaging-access",
        caller.authorization,
        "Social",
        headers={"X-Messaging-Key": settings.SOCIAL_MESSAGING_KEY},
    )
    try:
        member_ids = [UUID(member) for member in data["member_ids"]]
        if UUID(data["id"]) != community_id:
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise DependencyUnavailable(
            "Social Service returned an invalid response."
        ) from exc
    if caller.user_id not in member_ids:
        raise NotFound("Group not found.")
    return data


def accessible_communities(caller):
    rows = _get_json(
        settings.SOCIAL_SERVICE_URL,
        "/api/v1/social/communities",
        caller.authorization,
        "Social",
    )
    try:
        return {UUID(row["id"]) for row in rows}
    except (TypeError, KeyError, ValueError, AttributeError) as exc:
        raise DependencyUnavailable("Invalid Social response.") from exc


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
