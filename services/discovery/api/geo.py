import math

EARTH_RADIUS_METERS = 6_371_000


def bounding_box(latitude, longitude, radius_meters):
    """Coarse latitude/longitude window that contains the radius."""
    angle = radius_meters / EARTH_RADIUS_METERS
    delta = math.degrees(angle)
    south, north = latitude - delta, latitude + delta
    if south <= -90 or north >= 90:
        return south, north, -180, 180
    span = math.degrees(math.asin(math.sin(angle) / math.cos(math.radians(latitude))))
    return (
        south,
        north,
        (longitude - span + 180) % 360 - 180,
        (longitude + span + 180) % 360 - 180,
    )
