from uuid import uuid4

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api.models import Account
from api.tests.auth_helpers import (
    TEST_JWKS_URL,
    TEST_JWT_AUDIENCE,
    TEST_JWT_ISSUER,
    SupabaseAuthTestMixin,
    authorization_header_for,
)

PEOPLE = "/api/v1/account/people"


@override_settings(
    SUPABASE_JWKS_URL=TEST_JWKS_URL,
    SUPABASE_JWT_AUDIENCE=TEST_JWT_AUDIENCE,
    SUPABASE_JWT_ISSUER=TEST_JWT_ISSUER,
)
class PeopleTests(SupabaseAuthTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient(HTTP_AUTHORIZATION=authorization_header_for(uuid4()))
        self.person = Account.objects.create(
            supabase_user_id=uuid4(),
            user_number=100001,
            username="alice",
            display_name="Alice",
            date_of_birth="2001-04-12",
        )

    def test_lookup_requires_authentication(self):
        self.assertEqual(
            APIClient().get(PEOPLE, {"username": "alice"}).status_code, 401
        )

    def test_handle_lookup_returns_only_public_fields(self):
        response = self.client.get(PEOPLE, {"username": "@ALICE"})
        self.assertEqual(
            response.json(),
            [
                {
                    "user_id": str(self.person.user_id),
                    "username": "alice",
                    "display_name": "Alice",
                    "avatar_url": None,
                }
            ],
        )

    def test_multiple_ids_return_matches_only(self):
        response = self.client.get(PEOPLE, {"user_id": [uuid4(), self.person.user_id]})
        self.assertEqual([row["username"] for row in response.json()], ["alice"])
        self.assertEqual(self.client.get(PEOPLE, {"user_id": uuid4()}).status_code, 404)

    def test_rejects_ambiguous_or_oversized_search(self):
        for query in (
            {},
            {"username": "alice", "user_id": uuid4()},
            {"user_id": [uuid4() for _ in range(101)]},
        ):
            self.assertEqual(self.client.get(PEOPLE, query).status_code, 400)
