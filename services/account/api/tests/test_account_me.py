import uuid
from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase, override_settings
from jwt.exceptions import PyJWKClientConnectionError
from rest_framework.test import APIClient

from api.models import Account
from api.tests.auth_helpers import (
    TEST_JWT_AUDIENCE,
    TEST_JWT_ISSUER,
    TEST_JWKS_URL,
    SupabaseAuthTestMixin,
    authorization_header_for,
)


@override_settings(
    SUPABASE_JWKS_URL=TEST_JWKS_URL,
    SUPABASE_JWT_AUDIENCE=TEST_JWT_AUDIENCE,
    SUPABASE_JWT_ISSUER=TEST_JWT_ISSUER,
)
class AccountMeEndpointTests(SupabaseAuthTestMixin, TestCase):
    def test_me_returns_current_users_account(self):
        supabase_user_id = uuid.uuid4()
        account = Account.objects.create(
            supabase_user_id=supabase_user_id,
            user_number=100001,
            username="rojan",
            display_name="Rojan",
        )

        client = APIClient()
        response = client.get(
            "/api/v1/account/me",
            HTTP_AUTHORIZATION=authorization_header_for(supabase_user_id),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user_id"], str(account.user_id))
        self.assertEqual(response.data["user_number"], account.user_number)
        self.assertEqual(response.data["username"], account.username)
        self.assertEqual(response.data["display_name"], account.display_name)
        self.assertIsNone(response.data["date_of_birth"])

    def test_me_requires_authenticated_user_header(self):
        client = APIClient()

        response = client.get("/api/v1/account/me")

        self.assertEqual(response.status_code, 401)

    @patch("api.auth._get_jwks_client")
    @patch("api.exception_handlers.logger.exception")
    def test_me_returns_retryable_response_when_jwks_is_unavailable(
        self, logger_mock, jwks_client_mock
    ):
        jwks_client_mock.return_value.get_signing_key_from_jwt.side_effect = (
            PyJWKClientConnectionError("JWKS unavailable")
        )

        response = APIClient().get(
            "/api/v1/account/me",
            HTTP_AUTHORIZATION=authorization_header_for(uuid.uuid4()),
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response["Retry-After"], "5")
        self.assertEqual(
            response.json(),
            {
                "detail": "Authentication is temporarily unavailable.",
                "code": "authentication_unavailable",
            },
        )
        logger_mock.assert_called_once()

    def test_me_returns_not_found_when_account_does_not_exist(self):
        client = APIClient()

        response = client.get(
            "/api/v1/account/me",
            HTTP_AUTHORIZATION=authorization_header_for(uuid.uuid4()),
        )

        self.assertEqual(response.status_code, 404)

    @patch("api.views.account_me.Account.objects.filter")
    @patch("api.exception_handlers.logger.exception")
    def test_me_returns_retryable_response_when_database_is_unavailable(
        self, logger_mock, filter_mock
    ):
        filter_mock.side_effect = OperationalError("database unavailable")
        client = APIClient()

        response = client.get(
            "/api/v1/account/me",
            HTTP_AUTHORIZATION=authorization_header_for(uuid.uuid4()),
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response["Retry-After"], "5")
        self.assertEqual(
            response.json(),
            {
                "detail": "Account database is temporarily unavailable.",
                "code": "database_unavailable",
            },
        )
        logger_mock.assert_called_once()
