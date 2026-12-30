"""Validate and normalize Discovery writes before changing stored data."""

from uuid import UUID
import math

from django.conf import settings
from django.utils.dateparse import parse_datetime

from api.clock import now as clock_now
from api.models import Listing

MODES = {choice for choice, _label in Listing.Mode.choices}
THEME_PATTERN = set("abcdefghijklmnopqrstuvwxyz0123456789-")
PHOTO_PATTERN = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")


class ListingError(Exception):
    def __init__(self, detail, status_code=400):
        self.detail = detail
        self.status_code = status_code


def listing_fields(payload, *, partial, current=None):
    if not isinstance(payload, dict):
        raise ListingError("Request body must be an object.")

    def include(name):
        return not partial or name in payload

    current_time = clock_now()
    fields = {}
    if include("user_id"):
        fields["user_id"] = required_uuid(payload, "user_id")
    if include("title"):
        fields["title"] = _required_text(payload, "title", 80)
    if include("mode"):
        mode = payload.get("mode")
        if not isinstance(mode, str) or mode not in MODES:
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
        fields["latitude"] = required_coordinate(payload, "latitude", -90, 90)
    if include("longitude"):
        fields["longitude"] = required_coordinate(payload, "longitude", -180, 180)
    if include("capacity"):
        fields["capacity"] = _required_int(payload, "capacity", 1, 100)
    if "filled_count" in payload:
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
    if "\x00" in cleaned:
        raise ListingError(f"{name} contains an unsupported null character.")
    if not cleaned or len(cleaned) > limit:
        raise ListingError(f"{name} must be 1-{limit} characters.")
    return cleaned


def _optional_text(value, limit):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ListingError("note must be text.")
    cleaned = " ".join(value.split())
    if "\x00" in cleaned:
        raise ListingError("note contains an unsupported null character.")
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


def required_uuid(payload, name):
    raw = payload.get(name)
    try:
        return UUID(str(raw))
    except (TypeError, ValueError) as exc:
        raise ListingError(f"{name} must be a UUID.") from exc


def required_coordinate(payload, name, low, high):
    raw = payload.get(name)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ListingError(f"{name} must be a number.")
    try:
        value = float(raw)
    except OverflowError as exc:
        raise ListingError(f"{name} is out of range.") from exc
    if not math.isfinite(value) or value < low or value > high:
        raise ListingError(f"{name} is out of range.")
    return value


def required_radius(raw):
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
    try:
        parsed = parse_datetime(raw)
    except ValueError as exc:
        raise ListingError(f"{name} must be a valid ISO timestamp.") from exc
    if parsed is None:
        raise ListingError(f"{name} must be an ISO timestamp.")
    if timezone_missing(parsed):
        raise ListingError(f"{name} must include a timezone.")
    return parsed


def timezone_missing(value):
    return value.tzinfo is None or value.tzinfo.utcoffset(value) is None
