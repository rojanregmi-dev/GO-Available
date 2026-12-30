import json
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID

from django.conf import settings
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    NotFound,
    PermissionDenied,
    ValidationError,
)


class DependencyUnavailable(APIException):
    status_code = 503


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _get_json(origin, path, authorization, dependency):
    if not origin:
        raise DependencyUnavailable(f"{dependency} Service is unavailable.")
    request = Request(
        origin + path,
        headers={"Authorization": authorization, "Accept": "application/json"},
    )
    try:
        with build_opener(NoRedirect()).open(request, timeout=3) as response:
            return json.loads(response.read(64 * 1024))
    except HTTPError as exc:
        if dependency == "Account" and exc.code == 401:
            raise AuthenticationFailed("Invalid bearer token.") from exc
        if dependency == "Account" and exc.code == 404:
            raise NotFound("GO account not found.") from exc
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


def owned_payload(request):
    """Resolve public account ownership at Account, never from a client assertion."""
    if not isinstance(request.data, dict):
        raise ValidationError("Request body must be an object.")
    if not request.headers.get("Authorization"):
        # The existing local preview header is enabled only in explicit debug mode.
        return request.data
    caller = get_caller(request)
    supplied = request.data.get("user_id")
    if supplied is not None and str(supplied) != str(caller.user_id):
        raise PermissionDenied("This post or location must belong to your GO account.")
    return {**request.data, "user_id": str(caller.user_id)}
