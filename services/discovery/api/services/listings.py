from django.db import transaction
from datetime import timedelta, timezone as datetime_timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.db.models import F, Q
from django.utils.dateparse import parse_datetime

from api.clock import now as clock_now
from api.geo import bounding_box, haversine_meters
from api.models import DiscoveryIdentity, Listing, ViewerLocation

MODES = {choice for choice, _label in Listing.Mode.choices}
PERIODS = {"NOW", "TODAY", "TONIGHT", "THIS_WEEK"}
THEME_PATTERN = set("abcdefghijklmnopqrstuvwxyz0123456789-")
PHOTO_PATTERN = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")


class ListingError(Exception):
    def __init__(self, detail, status_code=400):
        self.detail = detail
        self.status_code = status_code


def bind_identity(supabase_user_id, user_id):
    existing = DiscoveryIdentity.objects.filter(
        supabase_user_id=supabase_user_id
    ).first()
    if existing:
        if existing.user_id != user_id:
            raise ListingError(
                "This sign-in is already linked to a different GO account.",
                status_code=409,
            )
        return existing

    taken = DiscoveryIdentity.objects.filter(user_id=user_id).exists()
    if taken:
        raise ListingError(
            "This GO account is already linked to another sign-in.",
            status_code=409,
        )
    return DiscoveryIdentity.objects.create(
        supabase_user_id=supabase_user_id,
        user_id=user_id,
    )


def save_location(supabase_user_id, payload):
    user_id = _required_uuid(payload, "user_id")
    latitude = _required_coordinate(payload, "latitude", -90, 90)
    longitude = _required_coordinate(payload, "longitude", -180, 180)
    radius_meters = _required_radius(payload.get("radius_meters"))
    bind_identity(supabase_user_id, user_id)
    location, _created = ViewerLocation.objects.update_or_create(
        supabase_user_id=supabase_user_id,
        defaults={
            "user_id": user_id,
            "latitude": latitude,
            "longitude": longitude,
            "radius_meters": radius_meters,
        },
    )
    return location


def get_location(supabase_user_id):
    location = ViewerLocation.objects.filter(supabase_user_id=supabase_user_id).first()
    if location is None:
        raise ListingError("Location not found.", status_code=404)
    return location


def create_listing(supabase_user_id, payload):
    fields = _listing_fields(payload, partial=False)
    bind_identity(supabase_user_id, fields["user_id"])
    return Listing.objects.create(supabase_user_id=supabase_user_id, **fields)


@transaction.atomic
def update_listing(supabase_user_id, listing_id, payload):
    listing = _owned_listing(supabase_user_id, listing_id, lock=True)
    fields = _listing_fields(payload, partial=True, current=listing)
    if "user_id" in fields and fields["user_id"] != listing.user_id:
        raise ListingError("user_id cannot change.", status_code=400)
    fields.pop("user_id", None)
    if listing.join_requests.exists() and (
        fields.get("filled_count", listing.filled_count) != listing.filled_count
        or fields.get("mode", listing.mode) != listing.mode
    ):
        raise ListingError(
            "Guest count and activity type are fixed after requests arrive."
        )
    for name, value in fields.items():
        setattr(listing, name, value)
    listing.save()
    return listing


@transaction.atomic
def close_listing(supabase_user_id, listing_id):
    listing = _owned_listing(supabase_user_id, listing_id, lock=True)
    if listing.closed_at is None:
        listing.closed_at = clock_now()
        listing.save(update_fields=["closed_at", "updated_at"])
    return listing


def get_public_listing(listing_id):
    listing = (
        Listing.objects.filter(
            id=listing_id, closed_at__isnull=True, ends_at__gt=clock_now()
        )
        .filter(filled_count__lt=F("capacity"))
        .first()
    )
    if listing is None:
        raise ListingError("Listing not found.", status_code=404)
    return listing


def list_feed(
    *,
    mode=None,
    query="",
    period="TODAY",
    latitude=None,
    longitude=None,
    radius_meters=None,
    exclude_supabase_user_id=None,
    zone=None,
):
    if mode is not None and mode not in MODES:
        raise ListingError("mode must be EARN, ACTIVITY, or MEET.")
    if period not in PERIODS:
        raise ListingError("period must be NOW, TODAY, TONIGHT, or THIS_WEEK.")
    if (latitude is None) != (longitude is None):
        raise ListingError("latitude and longitude must be provided together.")
    if radius_meters is not None and (latitude is None or longitude is None):
        raise ListingError("radius_meters requires latitude and longitude.")

    current = clock_now()
    zone = zone or datetime_timezone.utc
    listings = Listing.objects.filter(
        closed_at__isnull=True,
        ends_at__gt=current,
        filled_count__lt=F("capacity"),
    )
    if exclude_supabase_user_id is not None:
        listings = listings.exclude(supabase_user_id=exclude_supabase_user_id)
    if mode:
        listings = listings.filter(mode=mode)
    cleaned_query = " ".join(str(query or "").split())
    if cleaned_query:
        listings = listings.filter(
            Q(title__icontains=cleaned_query) | Q(place__icontains=cleaned_query)
        )
    if latitude is not None and radius_meters is not None:
        south, north, west, east = bounding_box(latitude, longitude, radius_meters)
        listings = listings.filter(latitude__gte=south, latitude__lte=north)
        if west <= east:
            listings = listings.filter(longitude__gte=west, longitude__lte=east)
        else:
            listings = listings.filter(Q(longitude__gte=west) | Q(longitude__lte=east))

    rows = []
    for listing in listings.order_by("starts_at")[: settings.DISCOVERY_CANDIDATE_LIMIT]:
        item_period = period_for(listing, current, zone)
        if not period_matches(item_period, period):
            continue
        distance = None
        if latitude is not None:
            distance = haversine_meters(
                latitude, longitude, listing.latitude, listing.longitude
            )
            if radius_meters is not None and distance > radius_meters:
                continue
        rows.append((listing, item_period, distance))
        if len(rows) >= settings.DISCOVERY_FEED_LIMIT:
            break

    if latitude is not None:
        rows.sort(key=lambda row: (row[2], row[0].starts_at))
    return rows


def list_profile(user_id, zone=None):
    """Open posts that belong on one person's profile, including their own."""
    current = clock_now()
    zone = zone or datetime_timezone.utc
    listings = Listing.objects.filter(
        user_id=user_id,
        closed_at__isnull=True,
        ends_at__gt=current,
        filled_count__lt=F("capacity"),
    ).order_by("starts_at")[:12]
    return [(listing, period_for(listing, current, zone), None) for listing in listings]


def discovery_zone(name):
    if not name:
        return datetime_timezone.utc
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise ListingError("timezone is not recognized.") from exc


def period_for(listing, current, zone=None):
    start = listing.starts_at
    zone = zone or datetime_timezone.utc
    if start <= current < listing.ends_at:
        return "NOW"
    local_start = start.astimezone(zone)
    local_now = current.astimezone(zone)
    if local_start.date() == local_now.date() and local_start.hour >= 17:
        return "TONIGHT"
    if local_start.date() == local_now.date():
        return "TODAY"
    if start <= current + timedelta(days=7):
        return "THIS_WEEK"
    return "LATER"


def period_matches(item_period, requested):
    if requested == "THIS_WEEK":
        return item_period in {"NOW", "TODAY", "TONIGHT", "THIS_WEEK"}
    if requested == "TODAY":
        return item_period in {"NOW", "TODAY", "TONIGHT"}
    return item_period == requested


def serialize_listing(listing, period, distance_meters, zone=None):
    zone = zone or datetime_timezone.utc
    return {
        "id": str(listing.id),
        "user_id": str(listing.user_id),
        "title": listing.title,
        "mode": listing.mode,
        "place": place_label(listing.place, distance_meters),
        "time_label": time_label(period, listing.starts_at, zone),
        "detail": listing.note
        or f"{listing.filled_count} going · {listing.capacity - listing.filled_count} spots left",
        "period": period,
        "theme": listing.theme,
        "photo": listing.photo,
        "latitude": listing.latitude,
        "longitude": listing.longitude,
        "distance_meters": None if distance_meters is None else round(distance_meters),
        "starts_at": listing.starts_at.isoformat(),
        "ends_at": listing.ends_at.isoformat(),
        "spots_left": listing.capacity - listing.filled_count,
    }


def serialize_location(location):
    return {
        "user_id": str(location.user_id),
        "latitude": location.latitude,
        "longitude": location.longitude,
        "radius_meters": location.radius_meters,
        "updated_at": location.updated_at.isoformat(),
    }


def place_label(place, distance_meters):
    if distance_meters is None:
        return place
    miles = distance_meters / 1609.344
    distance = "nearby" if miles < 0.1 else f"{miles:.1f} mi"
    return f"{place} · {distance}"


def time_label(period, starts_at, zone=None):
    local_start = starts_at.astimezone(zone or datetime_timezone.utc)
    clock = local_start.strftime("%I:%M %p").lstrip("0")
    if period == "NOW":
        return "Happening now"
    if period == "TODAY":
        return f"Today · {clock}"
    if period == "TONIGHT":
        return f"Tonight · {clock}"
    return f"{local_start.strftime('%A')} · {clock}"


def _owned_listing(supabase_user_id, listing_id, *, lock=False):
    records = Listing.objects.select_for_update() if lock else Listing.objects
    listing = records.filter(id=listing_id).first()
    if listing is None or listing.supabase_user_id != supabase_user_id:
        raise ListingError("Listing not found.", status_code=404)
    return listing


def _listing_fields(payload, *, partial, current=None):
    if not isinstance(payload, dict):
        raise ListingError("Request body must be an object.")

    def include(name):
        return not partial or name in payload

    current_time = clock_now()
    fields = {}
    if include("user_id"):
        fields["user_id"] = _required_uuid(payload, "user_id")
    if include("title"):
        fields["title"] = _required_text(payload, "title", 80)
    if include("mode"):
        mode = payload.get("mode")
        if mode not in MODES:
            raise ListingError("mode must be EARN, ACTIVITY, or MEET.")
        fields["mode"] = mode
    if include("place"):
        fields["place"] = _required_text(payload, "place", 120)
    if include("note"):
        fields["note"] = _optional_text(payload.get("note", ""), 500)
    if include("theme"):
        fields["theme"] = _optional_token(
            payload.get("theme", ""), 40, THEME_PATTERN, "theme"
        )
    if include("photo"):
        fields["photo"] = _optional_token(
            payload.get("photo", ""), 80, PHOTO_PATTERN, "photo"
        )
    if include("latitude"):
        fields["latitude"] = _required_coordinate(payload, "latitude", -90, 90)
    if include("longitude"):
        fields["longitude"] = _required_coordinate(payload, "longitude", -180, 180)
    if include("capacity"):
        fields["capacity"] = _required_int(payload, "capacity", 1, 100)
    if include("filled_count"):
        fields["filled_count"] = _required_int(payload, "filled_count", 0, 100)
    elif not partial:
        fields["filled_count"] = 0

    starts_at = (
        _required_datetime(payload, "starts_at")
        if include("starts_at")
        else current.starts_at
    )
    ends_at = (
        _required_datetime(payload, "ends_at")
        if include("ends_at")
        else current.ends_at
    )
    if include("starts_at") or include("ends_at"):
        if starts_at >= ends_at:
            raise ListingError("starts_at must be before ends_at.")
        if ends_at <= current_time:
            raise ListingError("ends_at must be in the future.")
        fields["starts_at"] = starts_at
        fields["ends_at"] = ends_at

    capacity = fields.get("capacity", current.capacity if current else None)
    filled = fields.get("filled_count", current.filled_count if current else 0)
    if capacity is not None and filled > capacity:
        raise ListingError("filled_count cannot be greater than capacity.")
    return fields


def _required_text(payload, name, limit):
    value = payload.get(name, "")
    if not isinstance(value, str):
        raise ListingError(f"{name} must be text.")
    cleaned = " ".join(value.split())
    if not cleaned or len(cleaned) > limit:
        raise ListingError(f"{name} must be 1-{limit} characters.")
    return cleaned


def _optional_text(value, limit):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ListingError("note must be text.")
    cleaned = " ".join(value.split())
    if len(cleaned) > limit:
        raise ListingError(f"note must be {limit} characters or fewer.")
    return cleaned


def _optional_token(value, limit, alphabet, name):
    if value is None or value == "":
        return ""
    if (
        not isinstance(value, str)
        or len(value) > limit
        or any(char not in alphabet for char in value)
    ):
        raise ListingError(f"{name} contains unsupported characters.")
    return value


def _required_uuid(payload, name):
    raw = payload.get(name)
    try:
        return UUID(str(raw))
    except (TypeError, ValueError) as exc:
        raise ListingError(f"{name} must be a UUID.") from exc


def _required_coordinate(payload, name, low, high):
    raw = payload.get(name)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ListingError(f"{name} must be a number.")
    value = float(raw)
    if value < low or value > high:
        raise ListingError(f"{name} is out of range.")
    return value


def _required_radius(raw):
    if raw is None:
        return settings.DISCOVERY_DEFAULT_RADIUS_METERS
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ListingError("radius_meters must be a whole number.")
    if raw < 100 or raw > 100_000:
        raise ListingError("radius_meters must be between 100 and 100000.")
    return raw


def _required_int(payload, name, low, high):
    raw = payload.get(name)
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ListingError(f"{name} must be a whole number.")
    if raw < low or raw > high:
        raise ListingError(f"{name} must be between {low} and {high}.")
    return raw


def _required_datetime(payload, name):
    raw = payload.get(name)
    if not isinstance(raw, str):
        raise ListingError(f"{name} must be an ISO timestamp.")
    parsed = parse_datetime(raw)
    if parsed is None:
        raise ListingError(f"{name} must be an ISO timestamp.")
    if timezone_missing(parsed):
        raise ListingError(f"{name} must include a timezone.")
    return parsed


def timezone_missing(value):
    return value.tzinfo is None or value.tzinfo.utcoffset(value) is None
