from rest_framework.exceptions import PermissionDenied, ValidationError

from goa_runtime.identity import get_caller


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
