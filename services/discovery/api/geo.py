import math

EARTH_RADIUS_METERS = 6_371_000


def haversine_meters(latitude, longitude, other_latitude, other_longitude):
    """Great-circle distance in meters. Accurate enough for nearby discovery."""
    lat_delta = math.radians(other_latitude - latitude)
    lon_delta = math.radians(other_longitude - longitude)
    origin_lat = math.radians(latitude)
    other_lat = math.radians(other_latitude)
    chord = (
        math.sin(lat_delta / 2) ** 2
        + math.cos(origin_lat) * math.cos(other_lat) * math.sin(lon_delta / 2) ** 2
    )
    return 2 * EARTH_RADIUS_METERS * math.asin(min(1, math.sqrt(chord)))


def bounding_box(latitude, longitude, radius_meters):
    """Coarse latitude/longitude window that contains the radius."""
    lat_delta = radius_meters / 111_320
    lon_scale = max(math.cos(math.radians(latitude)), 0.01)
    lon_delta = radius_meters / (111_320 * lon_scale)
    return (
        latitude - lat_delta,
        latitude + lat_delta,
        longitude - lon_delta,
        longitude + lon_delta,
    )
