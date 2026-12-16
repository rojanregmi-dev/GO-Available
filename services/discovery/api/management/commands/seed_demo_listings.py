from datetime import timedelta
from uuid import UUID

from django.core.management.base import BaseCommand

from api.clock import now
from api.models import DiscoveryIdentity, Listing

DEMO_USER_ID = UUID("11111111-1111-4111-8111-111111111111")
DEMO_SUPABASE_USER_ID = UUID("22222222-2222-4222-8222-222222222222")

# Coordinates match GO AVI's fictional San Marcos demo points.
DEMO_LISTINGS = [
    {
        "title": "Pickup Basketball",
        "mode": "ACTIVITY",
        "place": "Rec Center",
        "note": "6 going · 2 spots left",
        "theme": "basketball",
        "photo": "1546519638-68e109498ffc",
        "latitude": 29.8915,
        "longitude": -97.9385,
        "start_offset": timedelta(minutes=-30),
        "duration": timedelta(hours=2),
        "capacity": 8,
        "filled_count": 6,
    },
    {
        "title": "Fishing at Sunset Lake",
        "mode": "ACTIVITY",
        "place": "Sunset Lake",
        "note": "4 going · 2 spots left",
        "theme": "fishing",
        "photo": "1694985974593-0099af37b0da",
        "latitude": 29.8830,
        "longitude": -97.9290,
        "start_offset": timedelta(hours=5),
        "duration": timedelta(hours=2),
        "capacity": 6,
        "filled_count": 4,
    },
    {
        "title": "Need a haircut today",
        "mode": "EARN",
        "place": "Near campus",
        "note": "$25",
        "theme": "haircut",
        "photo": "1503951914875-452162b0f3f1",
        "latitude": 29.8850,
        "longitude": -97.9410,
        "start_offset": timedelta(minutes=-15),
        "duration": timedelta(hours=3),
        "capacity": 1,
        "filled_count": 0,
    },
    {
        "title": "Coffee & Good Conversation",
        "mode": "MEET",
        "place": "Student Union",
        "note": "3 going · Open to more",
        "theme": "coffee",
        "photo": "1495474472287-4d71bcdd2085",
        "latitude": 29.8890,
        "longitude": -97.9350,
        "start_offset": timedelta(hours=3),
        "duration": timedelta(hours=1),
        "capacity": 6,
        "filled_count": 3,
    },
    {
        "title": "Live Music on the Patio",
        "mode": "MEET",
        "place": "Downtown",
        "note": "Open to more",
        "theme": "music",
        "photo": "1506157786151-b8491531f063",
        "latitude": 29.8810,
        "longitude": -97.9410,
        "start_hour": 20,
        "duration": timedelta(hours=3),
        "capacity": 20,
        "filled_count": 0,
    },
    {
        "title": "Morning Trail Walk",
        "mode": "ACTIVITY",
        "place": "Riverside Park",
        "note": "Open to more",
        "theme": "hike",
        "photo": "1551632811-561732d1e306",
        "latitude": 29.9030,
        "longitude": -97.9560,
        "day_offset": 2,
        "start_hour": 9,
        "duration": timedelta(hours=2),
        "capacity": 8,
        "filled_count": 0,
    },
]


class Command(BaseCommand):
    help = "Load the GO AVI sample activities into the Discovery feed."

    def handle(self, *args, **options):
        DiscoveryIdentity.objects.get_or_create(
            supabase_user_id=DEMO_SUPABASE_USER_ID,
            defaults={"user_id": DEMO_USER_ID},
        )
        current = now()
        created = 0
        for item in DEMO_LISTINGS:
            starts_at = _starts_at(current, item)
            _listing, was_created = Listing.objects.update_or_create(
                user_id=DEMO_USER_ID,
                title=item["title"],
                defaults={
                    "supabase_user_id": DEMO_SUPABASE_USER_ID,
                    "mode": item["mode"],
                    "place": item["place"],
                    "note": item["note"],
                    "theme": item["theme"],
                    "photo": item["photo"],
                    "starts_at": starts_at,
                    "ends_at": starts_at + item["duration"],
                    "latitude": item["latitude"],
                    "longitude": item["longitude"],
                    "capacity": item["capacity"],
                    "filled_count": item["filled_count"],
                    "closed_at": None,
                },
            )
            created += int(was_created)
        self.stdout.write(
            self.style.SUCCESS(
                f"Discovery demo feed ready ({created} new, {len(DEMO_LISTINGS)} total)."
            )
        )


def _starts_at(current, item):
    if "start_offset" in item:
        return current + item["start_offset"]
    start = current + timedelta(days=item.get("day_offset", 0))
    return start.replace(hour=item["start_hour"], minute=0, second=0, microsecond=0)
