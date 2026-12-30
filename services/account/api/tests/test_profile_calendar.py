import tempfile
import uuid
from datetime import timedelta
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from api.models import Account, CalendarEntry
from api.tests.auth_helpers import (
    TEST_JWT_AUDIENCE,
    TEST_JWT_ISSUER,
    TEST_JWKS_URL,
    SupabaseAuthTestMixin,
    authorization_header_for,
)


def png_file():
    buffer = BytesIO()
    Image.new("RGB", (8, 8), "green").save(buffer, format="PNG")
    return SimpleUploadedFile("avatar.png", buffer.getvalue(), content_type="image/png")


@override_settings(
    SUPABASE_JWKS_URL=TEST_JWKS_URL,
    SUPABASE_JWT_AUDIENCE=TEST_JWT_AUDIENCE,
    SUPABASE_JWT_ISSUER=TEST_JWT_ISSUER,
)
class ProfileCalendarTests(SupabaseAuthTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        media_settings = override_settings(MEDIA_ROOT=media.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.supabase_user_id = uuid.uuid4()
        self.account = Account.objects.create(
            supabase_user_id=self.supabase_user_id,
            user_number=100010,
            username="calendar_user",
            display_name="Calendar User",
        )
        self.client = APIClient(
            HTTP_AUTHORIZATION=authorization_header_for(self.supabase_user_id)
        )

    def test_upload_and_read_profile_picture(self):
        response = self.client.post(
            "/api/v1/account/me/avatar",
            {"avatar": png_file()},
            format="multipart",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["avatar_url"],
            f"/api/v1/account/avatars/{self.account.user_id}",
        )
        image = APIClient().get(response.data["avatar_url"])
        self.assertEqual(image.status_code, 200)
        self.assertTrue(image["Content-Type"].startswith("image/"))

    def test_rejects_non_image_upload(self):
        response = self.client.post(
            "/api/v1/account/me/avatar",
            {
                "avatar": SimpleUploadedFile(
                    "note.txt", b"not-an-image", content_type="text/plain"
                )
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)

    def test_calendar_keeps_personal_entries_private(self):
        starts = timezone.now() + timedelta(days=1)
        created = self.client.post(
            "/api/v1/account/calendar",
            {
                "title": "Clinic shift",
                "kind": "MEETING",
                "starts_at": starts.isoformat(),
                "place": "Campus",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        listed = self.client.get("/api/v1/account/calendar")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()[0]["title"], "Clinic shift")

        other_id = uuid.uuid4()
        Account.objects.create(
            supabase_user_id=other_id,
            user_number=100011,
            username="other_user",
            display_name="Other",
        )
        other = APIClient(HTTP_AUTHORIZATION=authorization_header_for(other_id))
        missing = other.patch(
            f"/api/v1/account/calendar/{created.json()['id']}",
            {"title": "Stolen"},
            format="json",
        )
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(CalendarEntry.objects.get().title, "Clinic shift")

        deleted = self.client.delete(f"/api/v1/account/calendar/{created.json()['id']}")
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(CalendarEntry.objects.exists())
