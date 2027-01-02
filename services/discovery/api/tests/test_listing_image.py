import tempfile
import uuid
from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from api.models import Listing
from api.tests.auth_helpers import (
    TEST_JWKS_URL,
    TEST_JWT_AUDIENCE,
    TEST_JWT_ISSUER,
    SupabaseAuthTestMixin,
    authorization_header_for,
)


def png_file(name="post.png"):
    buffer = BytesIO()
    Image.new("RGB", (8, 8), "green").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def listing_form(user_id, **overrides):
    starts_at = timezone.now() + timedelta(hours=1)
    payload = {
        "user_id": str(user_id),
        "title": "Pickup Basketball",
        "mode": "ACTIVITY",
        "place": "Rec Center",
        "note": "Open to more",
        "theme": "basketball",
        "latitude": "29.8915",
        "longitude": "-97.9385",
        "capacity": "8",
        "filled_count": "0",
        "starts_at": starts_at.isoformat(),
        "ends_at": (starts_at + timedelta(hours=2)).isoformat(),
    }
    payload.update(overrides)
    return payload


@override_settings(
    SUPABASE_JWKS_URL=TEST_JWKS_URL,
    SUPABASE_JWT_AUDIENCE=TEST_JWT_AUDIENCE,
    SUPABASE_JWT_ISSUER=TEST_JWT_ISSUER,
)
class ListingImageTests(SupabaseAuthTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        media_settings = override_settings(MEDIA_ROOT=media.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.owner_auth = uuid.uuid4()
        self.owner_account = uuid.uuid4()
        self.enterContext(
            patch(
                "api.party_identity.get_caller",
                side_effect=lambda request: SimpleNamespace(
                    user_id=(
                        self.owner_account
                        if uuid.UUID(
                            jwt.decode(
                                request.headers["Authorization"].split()[1],
                                options={"verify_signature": False},
                            )["sub"]
                        )
                        == self.owner_auth
                        else uuid.uuid4()
                    )
                ),
            )
        )
        self.client = APIClient(
            HTTP_AUTHORIZATION=authorization_header_for(self.owner_auth)
        )

    def test_create_listing_stores_and_serves_an_uploaded_image(self):
        response = self.client.post(
            "/api/v1/discovery/listings",
            {**listing_form(self.owner_account), "image": png_file()},
            format="multipart",
        )

        self.assertEqual(response.status_code, 201, response.json())
        listing_id = response.json()["id"]
        self.assertEqual(
            response.json()["image_url"],
            f"/api/v1/discovery/listings/{listing_id}/image",
        )
        image = APIClient().get(response.json()["image_url"])
        self.assertEqual(image.status_code, 200)
        self.assertTrue(image["Content-Type"].startswith("image/"))
        self.assertTrue(Listing.objects.get(id=listing_id).image)

    def test_create_listing_rejects_a_non_image_upload(self):
        response = self.client.post(
            "/api/v1/discovery/listings",
            {
                **listing_form(self.owner_account),
                "image": SimpleUploadedFile(
                    "note.txt", b"not-an-image", content_type="text/plain"
                ),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Listing.objects.exists())

    def test_json_create_still_works_without_an_image(self):
        starts_at = timezone.now() + timedelta(hours=1)
        response = self.client.post(
            "/api/v1/discovery/listings",
            {
                "user_id": str(self.owner_account),
                "title": "Pickup Basketball",
                "mode": "ACTIVITY",
                "place": "Rec Center",
                "latitude": 29.8915,
                "longitude": -97.9385,
                "capacity": 8,
                "starts_at": starts_at.isoformat(),
                "ends_at": (starts_at + timedelta(hours=2)).isoformat(),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.json())
        self.assertIsNone(response.json()["image_url"])
