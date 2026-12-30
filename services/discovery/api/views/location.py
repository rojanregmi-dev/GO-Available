from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, authentication_classes, throttle_classes
from rest_framework.response import Response

from api.auth import AuthenticationError, get_current_user_from_headers
from api.serializers import serialize_location
from api.party_identity import owned_payload
from api.services.listings import (
    get_location,
    save_location,
)
from api.throttles import ListingWriteThrottle
from api.validation import ListingError

LOCATION_SCHEMA = {
    "type": "object",
    "properties": {
        "user_id": {"type": "string", "format": "uuid"},
        "latitude": {"type": "number"},
        "longitude": {"type": "number"},
        "radius_meters": {"type": "integer"},
        "updated_at": {"type": "string", "format": "date-time"},
    },
}


def _authenticated_user(request):
    try:
        return get_current_user_from_headers(request.headers)
    except AuthenticationError:
        return None


@extend_schema(
    auth=[{"bearerAuth": []}],
    methods=["GET"],
    responses={200: LOCATION_SCHEMA, 401: {"type": "object"}, 404: {"type": "object"}},
)
@extend_schema(
    auth=[{"bearerAuth": []}],
    methods=["PUT"],
    request={"application/json": {"type": "object"}},
    responses={200: LOCATION_SCHEMA, 400: {"type": "object"}, 401: {"type": "object"}},
)
@api_view(["GET", "PUT"])
@authentication_classes([])
@throttle_classes([ListingWriteThrottle])
def location(request):
    viewer = _authenticated_user(request)
    if viewer is None:
        return Response({"detail": "Authentication required."}, status=401)
    try:
        if request.method == "GET":
            saved = get_location(viewer.supabase_user_id)
        else:
            saved = save_location(viewer.supabase_user_id, owned_payload(request))
    except ListingError as exc:
        return Response({"detail": exc.detail}, status=exc.status_code)
    return Response(serialize_location(saved))
