"""Format feed cards and saved locations for the Discovery API."""

from datetime import timezone as datetime_timezone


def listing_image_path(listing):
    if not listing.image:
        return None
    return f"/api/v1/discovery/listings/{listing.id}/image"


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
        "image_url": listing_image_path(listing),
        "latitude": listing.latitude,
        "longitude": listing.longitude,
        "distance_meters": None if distance_meters is None else round(distance_meters),
        "starts_at": listing.starts_at.isoformat(),
        "ends_at": listing.ends_at.isoformat(),
        "capacity": listing.capacity,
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
