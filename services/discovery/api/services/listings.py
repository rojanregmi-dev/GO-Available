from datetime import timedelta, timezone as datetime_timezone
import hashlib
import json
import math
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.db import IntegrityError, transaction, connection
from django.db.models import FloatField
from django.db.models.expressions import RawSQL
from django.db.models.functions import Radians, Sin, Cos, ASin, Least, Sqrt
from django.db.models import F, Q

from api.clock import now as clock_now
from api.geo import bounding_box, EARTH_RADIUS_METERS
from api.models import DiscoveryIdentity, Listing, ViewerLocation
from api.notifications import notify_closed, notify_waitlisted
from api.party_events import notify_party
from api.validation import (
    MODES,
    ListingError,
    listing_fields,
    required_coordinate,
    required_radius,
    required_uuid,
)

PERIODS = {"NOW", "TODAY", "TONIGHT", "THIS_WEEK"}


def bind_identity(supabase_user_id, user_id):
    try:
        with transaction.atomic():
            existing, _ = DiscoveryIdentity.objects.get_or_create(
                supabase_user_id=supabase_user_id, defaults={"user_id": user_id}
            )
    except IntegrityError as exc:
        raise ListingError(
            "This GO account is already linked to another sign-in.",
            status_code=409,
        ) from exc
    if existing.user_id != user_id:
        raise ListingError(
            "This sign-in is already linked to a different GO account.", status_code=409
        )
    return existing


def save_location(supabase_user_id, payload):
    user_id = required_uuid(payload, "user_id")
    latitude = required_coordinate(payload, "latitude", -90, 90)
    longitude = required_coordinate(payload, "longitude", -180, 180)
    radius_meters = required_radius(payload.get("radius_meters"))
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


@transaction.atomic
def create_listing(supabase_user_id, payload, *, client_post_id=None, image=None):
    fingerprint_payload = dict(payload)
    if image is not None:
        image_bytes = image.read()
        image.seek(0)
        fingerprint_payload["_image_sha256"] = hashlib.sha256(image_bytes).hexdigest()
    try:
        fingerprint = hashlib.sha256(
            json.dumps(fingerprint_payload, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()
    except (TypeError, ValueError) as exc:
        raise ListingError("Request body must contain valid JSON values.") from exc
    if client_post_id is not None:
        prior = Listing.objects.filter(
            supabase_user_id=supabase_user_id, client_post_id=client_post_id
        ).first()
        if prior is not None:
            return _same_post(prior, fingerprint)
    fields = listing_fields(payload, partial=False)
    bind_identity(supabase_user_id, fields["user_id"])
    try:
        with transaction.atomic():
            listing = Listing.objects.create(
                supabase_user_id=supabase_user_id,
                client_post_id=client_post_id,
                create_fingerprint=fingerprint,
                **fields,
            )
            if image is not None:
                listing.image = image
                listing.save(update_fields=["image", "updated_at"])
            return listing
    except IntegrityError:
        if client_post_id is None:
            raise
        return _same_post(
            Listing.objects.get(
                supabase_user_id=supabase_user_id, client_post_id=client_post_id
            ),
            fingerprint,
        )


def _same_post(listing, fingerprint):
    if listing.create_fingerprint != fingerprint:
        raise ListingError(
            "This post request ID was already used with different content.", 409
        )
    return listing


@transaction.atomic
def update_listing(supabase_user_id, listing_id, payload):
    listing = _owned_listing(supabase_user_id, listing_id, lock=True)
    fields = listing_fields(payload, partial=True, current=listing)
    if "user_id" in fields and fields["user_id"] != listing.user_id:
        raise ListingError("user_id cannot change.", status_code=400)
    fields.pop("user_id", None)
    changes_roster = (
        fields.get("filled_count", listing.filled_count) != listing.filled_count
        or fields.get("mode", listing.mode) != listing.mode
    )
    if changes_roster and (
        listing.join_requests.exists() or listing.admissions.exists()
    ):
        raise ListingError(
            "Guest count and activity type are fixed after requests arrive."
        )
    for name, value in fields.items():
        setattr(listing, name, value)
    listing.save()
    if listing.filled_count >= listing.capacity:
        waiting = list(
            listing.join_requests.filter(status="PENDING").values_list("user_id", "id")
        )
        listing.join_requests.filter(status="PENDING").update(status="WAITLISTED")
        notify_waitlisted(listing, waiting)
    notify_party(listing)
    return listing


@transaction.atomic
def close_listing(supabase_user_id, listing_id):
    listing = _owned_listing(supabase_user_id, listing_id, lock=True)
    if listing.closed_at is None:
        listing.closed_at = clock_now()
        listing.save(update_fields=["closed_at", "updated_at"])
        notify_party(listing)
        notify_closed(listing)
    return listing


# Only activities have a waitlist. Other listing types still close at capacity.
VISIBLE_CAPACITY = Q(mode=Listing.Mode.ACTIVITY) | Q(filled_count__lt=F("capacity"))


def get_public_listing(listing_id):
    listing = (
        Listing.objects.filter(
            id=listing_id, closed_at__isnull=True, ends_at__gt=clock_now()
        )
        .filter(VISIBLE_CAPACITY)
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
    if latitude is not None and (
        not math.isfinite(latitude)
        or not -90 <= latitude <= 90
        or not math.isfinite(longitude)
        or not -180 <= longitude <= 180
    ):
        raise ListingError("Coordinates must be finite values within valid ranges.")
    if radius_meters is not None and (latitude is None or longitude is None):
        raise ListingError("radius_meters requires latitude and longitude.")
    if radius_meters is not None:
        required_radius(radius_meters)

    current = clock_now()
    zone = zone or datetime_timezone.utc
    listings = Listing.objects.filter(
        closed_at__isnull=True,
        ends_at__gt=current,
    ).filter(VISIBLE_CAPACITY)
    if exclude_supabase_user_id is not None:
        listings = listings.exclude(supabase_user_id=exclude_supabase_user_id)
    if mode:
        listings = listings.filter(mode=mode)
    cleaned_query = " ".join(str(query or "").split())
    if cleaned_query:
        listings = listings.filter(
            Q(title__icontains=cleaned_query) | Q(place__icontains=cleaned_query)
        )
    local = current.astimezone(zone)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = midnight + timedelta(days=1)
    if period == "NOW":
        listings = listings.filter(starts_at__lte=current)
    elif period == "TODAY":
        listings = listings.filter(starts_at__lt=tomorrow)
    elif period == "TONIGHT":
        listings = listings.filter(
            starts_at__gt=current,
            starts_at__gte=midnight.replace(hour=17),
            starts_at__lt=tomorrow,
        )
    else:
        listings = listings.filter(starts_at__lte=current + timedelta(days=7))

    order = ["starts_at", "id"]
    if latitude is not None:
        spatial = settings.DISCOVERY_POSTGIS and connection.vendor == "postgresql"
        if spatial:
            point = "ST_SetSRID(ST_MakePoint(longitude,latitude),4326)::geography"
            center = "ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography"
            if radius_meters is not None:
                listings = listings.extra(
                    where=[f"ST_DWithin({point},{center},%s,false)"],
                    params=[longitude, latitude, radius_meters],
                )
            distance = RawSQL(
                f"ST_Distance({point},{center},false)",
                [longitude, latitude],
                output_field=FloatField(),
            )
        else:
            if radius_meters is not None:
                south, north, west, east = bounding_box(
                    latitude, longitude, radius_meters
                )
                listings = listings.filter(latitude__gte=south, latitude__lte=north)
                if west <= east:
                    listings = listings.filter(longitude__gte=west, longitude__lte=east)
                else:
                    listings = listings.filter(
                        Q(longitude__gte=west) | Q(longitude__lte=east)
                    )
            lat = Radians(F("latitude"))
            chord = (
                Sin((lat - math.radians(latitude)) / 2) ** 2.0
                + math.cos(math.radians(latitude))
                * Cos(lat)
                * Sin(Radians(F("longitude") - float(longitude)) / 2) ** 2.0
            )
            distance = 2 * EARTH_RADIUS_METERS * ASin(Sqrt(Least(chord, 1.0)))
        listings = listings.annotate(distance=distance)
        if radius_meters is not None and not spatial:
            listings = listings.filter(distance__lte=radius_meters)
        order.insert(0, "distance")
    return [
        (row, period_for(row, current, zone), getattr(row, "distance", None))
        for row in listings.order_by(*order)[: settings.DISCOVERY_FEED_LIMIT]
    ]


def list_profile(user_id, zone=None):
    """Open posts that belong on one person's profile, including their own."""
    current = clock_now()
    zone = zone or datetime_timezone.utc
    listings = (
        Listing.objects.filter(
            user_id=user_id,
            closed_at__isnull=True,
            ends_at__gt=current,
        )
        .filter(VISIBLE_CAPACITY)
        .order_by("starts_at")[:12]
    )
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


def _owned_listing(supabase_user_id, listing_id, *, lock=False):
    records = Listing.objects.select_for_update() if lock else Listing.objects
    listing = records.filter(id=listing_id).first()
    if listing is None or listing.supabase_user_id != supabase_user_id:
        raise ListingError("Listing not found.", status_code=404)
    return listing
