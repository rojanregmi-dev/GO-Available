from django.conf import settings
from rest_framework.exceptions import (
    AuthenticationFailed,
    PermissionDenied,
    ValidationError,
)

from api.auth import AuthenticationError, get_current_user_from_headers
from api.models import DiscoveryIdentity
from goa_runtime.identity import get_caller


def owned_payload(request):
    """Resolve public account ownership at Account, never from a client assertion."""
    if not isinstance(request.data, dict):
        raise ValidationError("Request body must be an object.")
    payload = request.data.dict() if hasattr(request.data, "dict") else {**request.data}
    user_id = _owner_id(request)
    supplied = payload.get("user_id")
    if user_id is None:
        # First local preview bind still names the GO account created on Account.
        if not supplied:
            raise PermissionDenied(
                "This post or location must belong to your GO account."
            )
        return payload
    if supplied is not None and str(supplied) != str(user_id):
        raise PermissionDenied("This post or location must belong to your GO account.")
    return {**payload, "user_id": str(user_id)}


def _owner_id(request):
    if request.headers.get("Authorization"):
        return get_caller(request).user_id
    if not settings.ALLOW_DEV_AUTH_HEADER or not settings.DEBUG:
        raise AuthenticationFailed("A bearer token is required.")
    try:
        signed_in = get_current_user_from_headers(request.headers)
    except AuthenticationError as exc:
        raise AuthenticationFailed("Authentication required.") from exc
    identity = DiscoveryIdentity.objects.filter(
        supabase_user_id=signed_in.supabase_user_id
    ).first()
    return identity.user_id if identity else None
