import mimetypes
from uuid import UUID

from django.conf import settings
from django.http import FileResponse, Http404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from PIL import Image, UnidentifiedImageError
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    parser_classes,
    throttle_classes,
)
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from api.auth import AuthenticationError, get_current_user_from_headers
from api.party_identity import owned_payload
from api.clock import now as clock_now
from api.serializers import serialize_listing
from api.models import Listing
from api.services.listings import (
    close_listing,
    create_listing,
    discovery_zone,
    get_public_listing,
    list_feed,
    list_profile,
    period_for,
    update_listing,
)
from api.throttles import ListingWriteThrottle
from api.validation import ListingError

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_LISTING_IMAGE_BYTES = 2 * 1024 * 1024

LISTING_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string", "format": "uuid"},
        "user_id": {"type": "string", "format": "uuid"},
        "title": {"type": "string"},
        "mode": {"type": "string"},
        "place": {"type": "string"},
        "time_label": {"type": "string"},
        "detail": {"type": "string"},
        "period": {"type": "string"},
        "theme": {"type": "string"},
        "photo": {"type": "string"},
        "image_url": {"type": "string", "nullable": True},
        "latitude": {"type": "number"},
        "longitude": {"type": "number"},
        "distance_meters": {"type": "integer", "nullable": True},
        "starts_at": {"type": "string", "format": "date-time"},
        "ends_at": {"type": "string", "format": "date-time"},
        "capacity": {"type": "integer"},
        "spots_left": {"type": "integer"},
    },
}


def _authenticated_user(request):
    try:
        return get_current_user_from_headers(request.headers)
    except AuthenticationError:
        return None


def _error(exc):
    return Response({"detail": exc.detail}, status=exc.status_code)


@extend_schema(
    auth=[],
    parameters=[
        OpenApiParameter(name="mode", type=str, required=False),
        OpenApiParameter(name="q", type=str, required=False),
        OpenApiParameter(name="period", type=str, required=False),
        OpenApiParameter(name="latitude", type=float, required=False),
        OpenApiParameter(name="longitude", type=float, required=False),
        OpenApiParameter(name="radius_meters", type=int, required=False),
    ],
    responses={200: LISTING_SCHEMA},
)
@api_view(["GET"])
@authentication_classes([])
def feed(request):
    return _feed_response(request, require_coordinates=False)


@extend_schema(
    auth=[],
    parameters=[
        OpenApiParameter(name="mode", type=str, required=False),
        OpenApiParameter(name="q", type=str, required=False),
        OpenApiParameter(name="period", type=str, required=False),
        OpenApiParameter(name="latitude", type=float, required=True),
        OpenApiParameter(name="longitude", type=float, required=True),
        OpenApiParameter(name="radius_meters", type=int, required=False),
    ],
    responses={
        200: LISTING_SCHEMA,
        400: OpenApiResponse(description="Missing coordinates."),
    },
)
@api_view(["GET"])
@authentication_classes([])
def nearby(request):
    return _feed_response(request, require_coordinates=True)


@extend_schema(
    auth=[],
    parameters=[OpenApiParameter(name="timezone", type=str, required=False)],
    responses={200: LISTING_SCHEMA},
)
@api_view(["GET"])
@authentication_classes([])
def profile_listings(request, user_id):
    try:
        zone = discovery_zone(request.query_params.get("timezone"))
        rows = list_profile(user_id, zone)
    except ListingError as exc:
        return _error(exc)
    return Response(
        [
            serialize_listing(listing, period, distance, zone)
            for listing, period, distance in rows
        ]
    )


def _feed_response(request, *, require_coordinates):
    viewer = None
    if request.headers.get("Authorization") or request.headers.get(
        "X-Supabase-User-Id"
    ):
        viewer = _authenticated_user(request)
        if viewer is None:
            return Response({"detail": "Authentication required."}, status=401)

    try:
        latitude = _optional_float(request.query_params.get("latitude"), "latitude")
        longitude = _optional_float(request.query_params.get("longitude"), "longitude")
        radius_meters = _optional_int(
            request.query_params.get("radius_meters"), "radius_meters"
        )
        zone = discovery_zone(request.query_params.get("timezone"))
    except ListingError as exc:
        return _error(exc)

    if require_coordinates and (latitude is None or longitude is None):
        return Response(
            {"detail": "latitude and longitude are required."},
            status=400,
        )
    if require_coordinates and radius_meters is None:
        radius_meters = settings.DISCOVERY_DEFAULT_RADIUS_METERS

    try:
        rows = list_feed(
            mode=request.query_params.get("mode") or None,
            query=request.query_params.get("q") or "",
            period=request.query_params.get("period") or "TODAY",
            latitude=latitude,
            longitude=longitude,
            radius_meters=radius_meters,
            exclude_supabase_user_id=(
                viewer.supabase_user_id if viewer is not None else None
            ),
            zone=zone,
        )
    except ListingError as exc:
        return _error(exc)

    return Response(
        [
            serialize_listing(listing, period, distance, zone)
            for listing, period, distance in rows
        ]
    )


@extend_schema(
    methods=["GET"],
    auth=[],
    responses={
        200: LISTING_SCHEMA,
        404: OpenApiResponse(description="Hidden listing."),
    },
)
@extend_schema(
    methods=["PATCH"],
    auth=[{"bearerAuth": []}],
    request={"application/json": {"type": "object"}},
    responses={
        200: LISTING_SCHEMA,
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Listing not found."),
    },
)
@api_view(["GET", "PATCH"])
@authentication_classes([])
@throttle_classes([ListingWriteThrottle])
def listing_item(request, listing_id):
    if request.method == "PATCH":
        viewer = _authenticated_user(request)
        if viewer is None:
            return Response({"detail": "Authentication required."}, status=401)
        try:
            listing = update_listing(viewer.supabase_user_id, listing_id, request.data)
        except ListingError as exc:
            return _error(exc)
    else:
        try:
            listing = get_public_listing(listing_id)
        except ListingError as exc:
            return _error(exc)
    current = clock_now()
    return Response(serialize_listing(listing, period_for(listing, current), None))


@extend_schema(
    auth=[{"bearerAuth": []}],
    parameters=[
        OpenApiParameter(
            name="Idempotency-Key", type=UUID, location=OpenApiParameter.HEADER
        )
    ],
    request={
        "application/json": {"type": "object"},
        "multipart/form-data": {
            "type": "object",
            "properties": {
                "user_id": {"type": "string", "format": "uuid"},
                "title": {"type": "string"},
                "mode": {"type": "string"},
                "place": {"type": "string"},
                "note": {"type": "string"},
                "theme": {"type": "string"},
                "photo": {"type": "string"},
                "latitude": {"type": "number"},
                "longitude": {"type": "number"},
                "starts_at": {"type": "string", "format": "date-time"},
                "ends_at": {"type": "string", "format": "date-time"},
                "capacity": {"type": "integer"},
                "filled_count": {"type": "integer"},
                "image": {"type": "string", "format": "binary"},
            },
        },
    },
    responses={
        201: LISTING_SCHEMA,
        400: OpenApiResponse(description="Invalid listing."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="The supplied account is not the caller."),
        409: OpenApiResponse(
            description="Identity conflict or reused post key with different content."
        ),
    },
)
@api_view(["POST"])
@authentication_classes([])
@parser_classes([JSONParser, MultiPartParser, FormParser])
@throttle_classes([ListingWriteThrottle])
def listing_create(request):
    viewer = _authenticated_user(request)
    if viewer is None:
        return Response({"detail": "Authentication required."}, status=401)
    try:
        raw_key = request.headers.get("Idempotency-Key")
        try:
            key = UUID(raw_key) if raw_key is not None else None
        except ValueError:
            return Response({"detail": "Idempotency-Key must be a UUID."}, status=400)
        payload = _listing_write_payload(request)
        image = _listing_image(request)
        listing = create_listing(
            viewer.supabase_user_id, payload, client_post_id=key, image=image
        )
    except ListingError as exc:
        return _error(exc)
    current = clock_now()
    return Response(
        serialize_listing(listing, period_for(listing, current), None),
        status=201,
    )


@extend_schema(
    auth=[],
    responses={
        200: OpenApiResponse(description="Listing image."),
        404: OpenApiResponse(description="Listing image not found."),
    },
)
@api_view(["GET"])
@authentication_classes([])
def listing_image(request, listing_id):
    listing = Listing.objects.filter(id=listing_id).first()
    if listing is None or not listing.image:
        raise Http404("Listing image not found.")
    content_type = (
        mimetypes.guess_type(listing.image.name)[0] or "application/octet-stream"
    )
    return FileResponse(listing.image.open("rb"), content_type=content_type)


@extend_schema(
    auth=[{"bearerAuth": []}],
    request=None,
    responses={
        200: LISTING_SCHEMA,
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Listing not found."),
    },
)
@api_view(["POST"])
@authentication_classes([])
@throttle_classes([ListingWriteThrottle])
def listing_close(request, listing_id):
    viewer = _authenticated_user(request)
    if viewer is None:
        return Response({"detail": "Authentication required."}, status=401)
    try:
        listing = close_listing(viewer.supabase_user_id, listing_id)
    except ListingError as exc:
        return _error(exc)
    current = clock_now()
    return Response(serialize_listing(listing, period_for(listing, current), None))


def _listing_write_payload(request):
    payload = owned_payload(request)
    payload.pop("image", None)
    if request.content_type and "multipart/form-data" in request.content_type:
        for name in ("latitude", "longitude"):
            if payload.get(name) not in (None, ""):
                try:
                    payload[name] = float(payload[name])
                except (TypeError, ValueError) as exc:
                    raise ListingError(f"{name} must be a number.") from exc
        for name in ("capacity", "filled_count"):
            if payload.get(name) not in (None, ""):
                try:
                    payload[name] = int(payload[name])
                except (TypeError, ValueError) as exc:
                    raise ListingError(f"{name} must be a whole number.") from exc
    return payload


def _listing_image(request):
    uploaded = request.FILES.get("image")
    if uploaded is None:
        return None
    if uploaded.size > MAX_LISTING_IMAGE_BYTES:
        raise ListingError("Post image must be 2 MB or smaller.")
    if uploaded.content_type not in ALLOWED_IMAGE_TYPES:
        raise ListingError("Use a JPEG, PNG, or WebP post image.")
    try:
        Image.open(uploaded).verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ListingError("Use a JPEG, PNG, or WebP post image.") from exc
    uploaded.seek(0)
    return uploaded


def _optional_float(raw, name):
    if raw in (None, ""):
        return None
    try:
        return float(raw)
    except (TypeError, ValueError) as exc:
        raise ListingError(f"{name} must be a number.") from exc


def _optional_int(raw, name):
    if raw in (None, ""):
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ListingError(f"{name} must be a whole number.") from exc
    if value < 100 or value > 100_000:
        raise ListingError("radius_meters must be between 100 and 100000.")
    return value
