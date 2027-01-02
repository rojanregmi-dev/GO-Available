import uuid
import jwt
from types import SimpleNamespace
from unittest.mock import patch
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import Listing
from api.services.listings import period_for
from api.tests.auth_helpers import (
    TEST_JWKS_URL,
    TEST_JWT_AUDIENCE,
    TEST_JWT_ISSUER,
    SupabaseAuthTestMixin,
    authorization_header_for,
)

ORIGIN = {"latitude": 29.8830, "longitude": -97.9410}


def future_window(start_delta=timedelta(hours=1), duration=timedelta(hours=2)):
    starts_at = timezone.now() + start_delta
    return {
        "starts_at": starts_at.isoformat(),
        "ends_at": (starts_at + duration).isoformat(),
    }


def listing_payload(user_id, **overrides):
    payload = {
        "user_id": str(user_id),
        "title": "Pickup Basketball",
        "mode": "ACTIVITY",
        "place": "Rec Center",
        "note": "Open to more",
        "theme": "basketball",
        "photo": "1546519638-68e109498ffc",
        "latitude": 29.8915,
        "longitude": -97.9385,
        "capacity": 8,
        "filled_count": 1,
        **future_window(),
    }
    payload.update(overrides)
    return payload


@override_settings(
    SUPABASE_JWKS_URL=TEST_JWKS_URL,
    SUPABASE_JWT_AUDIENCE=TEST_JWT_AUDIENCE,
    SUPABASE_JWT_ISSUER=TEST_JWT_ISSUER,
)
class DiscoveryFeedTests(SupabaseAuthTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.owner_auth = uuid.uuid4()
        self.owner_account = uuid.uuid4()
        self.viewer_auth = uuid.uuid4()
        self.viewer_account = uuid.uuid4()
        self.accounts = {
            self.owner_auth: self.owner_account,
            self.viewer_auth: self.viewer_account,
        }

        def account(request):
            subject = uuid.UUID(
                jwt.decode(
                    request.headers["Authorization"].split()[1],
                    options={"verify_signature": False},
                )["sub"]
            )
            return SimpleNamespace(user_id=self.accounts[subject])

        self.enterContext(patch("api.party_identity.get_caller", side_effect=account))

    def test_health_and_ready(self):
        health = self.client.get("/api/v1/health")
        ready = self.client.get("/api/v1/ready")

        self.assertEqual(health.json(), {"status": "ok", "service": "discovery"})
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.json()["database"], "available")

    def test_public_feed_returns_another_users_open_listing(self):
        created = self._create(self.owner_auth, self.owner_account)

        response = self.client.get("/api/v1/discovery/feed?period=THIS_WEEK")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["id"], created["id"])
        self.assertEqual(response.json()[0]["user_id"], str(self.owner_account))
        self.assertNotIn("supabase_user_id", response.json()[0])

    def test_feed_hides_the_viewers_own_listing(self):
        self._create(self.owner_auth, self.owner_account)

        response = self.client.get(
            "/api/v1/discovery/feed?period=THIS_WEEK",
            HTTP_AUTHORIZATION=authorization_header_for(self.owner_auth),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_feed_filters_mode_and_search(self):
        self._create(
            self.owner_auth, self.owner_account, title="Sunset Fishing", mode="ACTIVITY"
        )
        self._create(
            self.viewer_auth,
            self.viewer_account,
            title="Campus haircut",
            mode="EARN",
            place="Near campus",
        )

        earn = self.client.get("/api/v1/discovery/feed?period=THIS_WEEK&mode=EARN")
        search = self.client.get("/api/v1/discovery/feed?period=THIS_WEEK&q=sunset")

        self.assertEqual([item["mode"] for item in earn.json()], ["EARN"])
        self.assertEqual(search.json()[0]["title"], "Sunset Fishing")

    def test_nearby_keeps_close_listings_and_drops_far_ones(self):
        self._create(
            self.owner_auth,
            self.owner_account,
            title="Close coffee",
            latitude=29.8840,
            longitude=-97.9410,
        )
        far_owner = uuid.uuid4()
        self._create(
            far_owner,
            uuid.uuid4(),
            title="Far hike",
            latitude=30.50,
            longitude=-97.9410,
        )

        response = self.client.get(
            "/api/v1/discovery/nearby",
            {
                "period": "THIS_WEEK",
                "latitude": ORIGIN["latitude"],
                "longitude": ORIGIN["longitude"],
                "radius_meters": 5000,
            },
        )

        self.assertEqual(response.status_code, 200)
        titles = [item["title"] for item in response.json()]
        self.assertEqual(titles, ["Close coffee"])
        self.assertLess(response.json()[0]["distance_meters"], 5000)
        self.assertIn("Rec Center", response.json()[0]["place"])

    def test_nearby_requires_coordinates(self):
        response = self.client.get("/api/v1/discovery/nearby")

        self.assertEqual(response.status_code, 400)

    def test_closed_listings_leave_feed_but_full_activities_stay_visible(self):
        created = self._create(self.owner_auth, self.owner_account)
        full_owner = uuid.uuid4()
        self._create(
            full_owner, uuid.uuid4(), title="Full table", capacity=1, filled_count=1
        )

        closed = self.client.post(
            f"/api/v1/discovery/listings/{created['id']}/close",
            HTTP_AUTHORIZATION=authorization_header_for(self.owner_auth),
        )
        feed = self.client.get("/api/v1/discovery/feed?period=THIS_WEEK")

        self.assertEqual(closed.status_code, 200)
        self.assertEqual([item["title"] for item in feed.json()], ["Full table"])
        self.assertEqual(feed.json()[0]["spots_left"], 0)

    def test_expired_listing_is_hidden(self):
        created = self._create(self.owner_auth, self.owner_account)
        Listing.objects.filter(id=created["id"]).update(
            ends_at=timezone.now() - timedelta(minutes=1)
        )

        response = self.client.get(f"/api/v1/discovery/listings/{created['id']}")

        self.assertEqual(response.status_code, 404)

    def test_create_requires_auth_and_rejects_a_bad_window(self):
        missing = self.client.post(
            "/api/v1/discovery/listings",
            listing_payload(self.owner_account),
            format="json",
        )
        current = timezone.now()
        invalid = self.client.post(
            "/api/v1/discovery/listings",
            listing_payload(
                self.owner_account,
                starts_at=(current + timedelta(hours=2)).isoformat(),
                ends_at=(current + timedelta(hours=1)).isoformat(),
            ),
            format="json",
            HTTP_AUTHORIZATION=authorization_header_for(self.owner_auth),
        )

        self.assertEqual(missing.status_code, 401)
        self.assertEqual(invalid.status_code, 400)
        stolen = self.client.post(
            "/api/v1/discovery/listings",
            listing_payload(self.viewer_account),
            format="json",
            HTTP_X_SUPABASE_USER_ID=str(self.owner_auth),
        )
        self.assertEqual(stolen.status_code, 401)
        feed = self.client.get(
            "/api/v1/discovery/feed?period=THIS_WEEK",
            HTTP_AUTHORIZATION="Bearer not-a-token",
        )
        self.assertEqual(feed.status_code, 401)

    def test_location_round_trip_and_identity_conflict(self):
        headers = {"HTTP_AUTHORIZATION": authorization_header_for(self.owner_auth)}
        saved = self.client.put(
            "/api/v1/discovery/location",
            {
                "user_id": str(self.owner_account),
                "latitude": ORIGIN["latitude"],
                "longitude": ORIGIN["longitude"],
                "radius_meters": 3000,
            },
            format="json",
            **headers,
        )
        loaded = self.client.get("/api/v1/discovery/location", **headers)
        conflict = self.client.put(
            "/api/v1/discovery/location",
            {
                "user_id": str(uuid.uuid4()),
                "latitude": ORIGIN["latitude"],
                "longitude": ORIGIN["longitude"],
            },
            format="json",
            **headers,
        )

        self.assertEqual(saved.status_code, 200)
        self.assertEqual(loaded.json()["radius_meters"], 3000)
        self.assertEqual(conflict.status_code, 403)

    def test_profile_lists_only_that_users_open_posts(self):
        mine = self._create(self.owner_auth, self.owner_account, title="My basketball")
        self._create(self.viewer_auth, self.viewer_account, title="Someone else")
        closed = self._create(self.owner_auth, self.owner_account, title="Closed plan")
        self.client.post(
            f"/api/v1/discovery/listings/{closed['id']}/close",
            HTTP_AUTHORIZATION=authorization_header_for(self.owner_auth),
        )

        response = self.client.get(
            f"/api/v1/discovery/profiles/{self.owner_account}/listings"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["title"] for item in response.json()], ["My basketball"])
        self.assertEqual(response.json()[0]["id"], mine["id"])

    def test_other_user_cannot_update_listing(self):
        created = self._create(self.owner_auth, self.owner_account)

        response = self.client.patch(
            f"/api/v1/discovery/listings/{created['id']}",
            {"title": "Taken over"},
            format="json",
            HTTP_AUTHORIZATION=authorization_header_for(self.viewer_auth),
        )

        self.assertEqual(response.status_code, 404)

    def test_period_matches_go_feed_groups(self):
        current = timezone.now().replace(minute=0, second=0, microsecond=0)
        active = Listing(
            starts_at=current - timedelta(minutes=10),
            ends_at=current + timedelta(hours=1),
        )
        tonight = Listing(
            starts_at=current.replace(hour=20),
            ends_at=current.replace(hour=22),
        )
        later = Listing(
            starts_at=current + timedelta(days=3),
            ends_at=current + timedelta(days=3, hours=2),
        )

        self.assertEqual(period_for(active, current), "NOW")
        if tonight.starts_at > current:
            self.assertEqual(period_for(tonight, current), "TONIGHT")
        self.assertEqual(period_for(later, current), "THIS_WEEK")

    @override_settings(ENABLE_API_DOCS=True)
    def test_schema_names_discovery_and_feed(self):
        response = self.client.get("/api/schema/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["info"]["title"], "GO Available Discovery Service API"
        )
        self.assertIn("/api/v1/discovery/feed", response.data["paths"])
        self.assertIn("/api/v1/discovery/nearby", response.data["paths"])

    def _create(self, supabase_user_id, user_id, **overrides):
        self.accounts[supabase_user_id] = user_id
        response = self.client.post(
            "/api/v1/discovery/listings",
            listing_payload(user_id, **overrides),
            format="json",
            HTTP_AUTHORIZATION=authorization_header_for(supabase_user_id),
        )
        self.assertEqual(response.status_code, 201, response.json())
        return response.json()

    def test_creation_cannot_claim_someone_elses_account(self):
        headers = {"HTTP_AUTHORIZATION": authorization_header_for(self.owner_auth)}
        response = self.client.post(
            "/api/v1/discovery/listings",
            listing_payload(self.viewer_account),
            format="json",
            **headers,
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Listing.objects.exists())
        payload = listing_payload(self.owner_account)
        payload.pop("user_id")
        payload.pop("filled_count")
        created = self.client.post(
            "/api/v1/discovery/listings", payload, format="json", **headers
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["user_id"], str(self.owner_account))
        self.assertEqual(created.json()["spots_left"], payload["capacity"])

    def test_post_retry_is_safe_and_different_content_is_a_conflict(self):
        headers = {
            "HTTP_AUTHORIZATION": authorization_header_for(self.owner_auth),
            "HTTP_IDEMPOTENCY_KEY": str(uuid.uuid4()),
        }
        data = listing_payload(self.owner_account)
        url = "/api/v1/discovery/listings"
        first = self.client.post(url, data, format="json", **headers)
        repeat = self.client.post(url, data, format="json", **headers)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(repeat.status_code, 201)
        self.assertEqual(first.json(), repeat.json())
        changed = self.client.post(
            url, {**data, "title": "Different"}, format="json", **headers
        )
        self.assertEqual(changed.status_code, 409)
        self.assertEqual(Listing.objects.count(), 1)
        # A retry returns the saved post even if its activity has since expired.
        Listing.objects.update(ends_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(
            self.client.post(url, data, format="json", **headers).status_code, 201
        )

    def test_invalid_calendar_date_returns_validation_error(self):
        headers = {"HTTP_AUTHORIZATION": authorization_header_for(self.owner_auth)}
        for changes in (
            {"starts_at": "2026-02-31T12:00:00Z"},
            {"mode": []},
            {"title": "Bad\x00title"},
            {"note": "Bad\x00note"},
            {"latitude": 10**400},
        ):
            with self.subTest(changes=changes):
                response = self.client.post(
                    "/api/v1/discovery/listings",
                    listing_payload(self.owner_account, **changes),
                    format="json",
                    **headers,
                )
                self.assertEqual(response.status_code, 400)

    @override_settings(DISCOVERY_FEED_LIMIT=1)
    def test_nearest_result_is_selected_before_page_limit_across_date_line(self):
        from api.services.listings import list_feed

        now = timezone.now()
        values = listing_payload(
            uuid.uuid4(),
            latitude=0.0,
            longitude=179.98,
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=1),
        )
        Listing.objects.bulk_create(
            [Listing(supabase_user_id=uuid.uuid4(), **values) for _ in range(201)]
        )
        closest = Listing.objects.create(
            supabase_user_id=uuid.uuid4(),
            **{
                **values,
                "longitude": -179.999,
                "starts_at": now - timedelta(minutes=1),
            },
        )
        result = list_feed(
            period="NOW", latitude=0.0, longitude=179.999, radius_meters=5000
        )
        self.assertEqual(result[0][0], closest)
        self.assertAlmostEqual(result[0][2], 222, delta=2)
