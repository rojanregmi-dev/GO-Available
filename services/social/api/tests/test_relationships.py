from unittest.mock import patch
from uuid import UUID, uuid4

from goa_runtime.identity import Principal
from goa_runtime.http import circuit
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api.models import Relationship

BASE = "/api/v1/social"
REQUESTS = f"{BASE}/relationships"
ACCOUNT = "https://account.example.invalid"
ALICE, BOB, CAROL = (UUID(int=i) for i in range(1, 4))


@override_settings(ACCOUNT_SERVICE_URL=ACCOUNT, SOCIAL_MESSAGING_KEY="test-key")
class RelationshipTests(TestCase):
    def setUp(self):
        subjects = {}
        circuit.cache_clear()
        self.enterContext(
            patch(
                "goa_runtime.identity.verify",
                side_effect=lambda token: Principal(
                    subjects.setdefault(token, uuid4()), 4102444800
                ),
            )
        )
        self.alice = APIClient(HTTP_AUTHORIZATION="Bearer alice")
        self.bob = APIClient(HTTP_AUTHORIZATION="Bearer bob")
        self.carol = APIClient(HTTP_AUTHORIZATION="Bearer carol")
        self.account = self.enterContext(patch("goa_runtime.http.read"))
        self.account.side_effect = self.account_response

    def account_response(self, origin, path, headers, limit):
        users = {"Bearer alice": ALICE, "Bearer bob": BOB, "Bearer carol": CAROL}
        user = users[headers["Authorization"]]
        if origin + path == f"{ACCOUNT}/api/v1/account/me":
            data = {"user_id": str(user)}
        else:
            peer = ALICE if user == BOB else BOB
            self.assertEqual(
                origin + path, f"{ACCOUNT}/api/v1/account/people?user_id={peer}"
            )
            data = [{"user_id": str(peer)}]
        return 200, data

    def invite(self):
        response = self.alice.post(REQUESTS, {"peer_user_id": BOB}, format="json")
        self.assertEqual(response.status_code, 201)
        return f"{REQUESTS}/{response.data['id']}/decision"

    def permission(self):
        return self.bob.get(
            f"{BASE}/messaging-permission/{ALICE}", HTTP_X_MESSAGING_KEY="test-key"
        )

    def test_requires_identity_and_distinct_users(self):
        self.assertEqual(APIClient().get(REQUESTS).status_code, 401)
        self.account.assert_not_called()
        for peer in (ALICE, "invalid"):
            response = self.alice.post(REQUESTS, {"peer_user_id": peer}, format="json")
            self.assertEqual(response.status_code, 400)
        self.assertFalse(Relationship.objects.exists())

    def test_retry_reuses_request_and_reverse_request_conflicts(self):
        self.invite()
        retry = self.alice.post(REQUESTS, {"peer_user_id": BOB}, format="json")
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json(), self.alice.get(REQUESTS).json()[0])
        self.assertFalse(retry.data["incoming"])
        self.assertTrue(self.bob.get(REQUESTS).data[0]["incoming"])
        reverse = self.bob.post(REQUESTS, {"peer_user_id": ALICE}, format="json")
        self.assertEqual(reverse.status_code, 409)
        self.assertEqual(Relationship.objects.count(), 1)

    def test_only_recipient_can_accept_and_repeat_decision(self):
        url = self.invite()
        for client in (self.alice, self.carol):
            self.assertEqual(
                client.post(url, {"accept": True}, format="json").status_code, 404
            )
        self.assertEqual(self.carol.get(REQUESTS).data, [])
        for _ in range(2):
            result = self.bob.post(url, {"accept": True}, format="json")
            self.assertEqual(result.data["status"], "ACCEPTED")
        self.assertEqual(
            self.bob.post(url, {"accept": False}, format="json").status_code, 409
        )
        self.assertEqual(
            self.permission().data, {"are_friends": True, "blocked": False}
        )

    def test_decline_hides_request_and_new_invitation_replaces_it(self):
        old = self.invite()
        self.assertEqual(
            self.bob.post(old, {"accept": False}, format="json").data["status"],
            "DECLINED",
        )
        self.assertEqual(self.alice.get(REQUESTS).data, [])
        self.assertNotEqual(self.invite(), old)
        self.assertEqual(
            self.bob.post(old, {"accept": True}, format="json").status_code, 404
        )

    def test_block_cancels_pending_request_and_hides_it_from_peer(self):
        url = self.invite()
        self.assertEqual(self.alice.put(f"{BASE}/blocks/{BOB}").status_code, 204)
        self.assertTrue(self.alice.get(REQUESTS).data[0]["blocked_by_you"])
        self.assertEqual(self.bob.get(REQUESTS).data, [])
        self.assertEqual(
            self.bob.post(url, {"accept": True}, format="json").status_code, 404
        )
        self.assertEqual(
            self.bob.post(REQUESTS, {"peer_user_id": ALICE}, format="json").status_code,
            403,
        )

    def test_unblocking_only_clears_the_callers_block(self):
        self.alice.put(f"{BASE}/blocks/{BOB}")
        self.bob.put(f"{BASE}/blocks/{ALICE}")
        self.assertEqual(self.alice.delete(f"{BASE}/blocks/{BOB}").status_code, 204)
        self.assertTrue(self.permission().data["blocked"])
        self.assertEqual(self.bob.delete(f"{BASE}/blocks/{ALICE}").status_code, 204)
        self.assertEqual(
            self.permission().data, {"are_friends": False, "blocked": False}
        )

    def test_messaging_permission_requires_service_key(self):
        url = f"{BASE}/messaging-permission/{BOB}"
        self.assertEqual(self.alice.get(url).status_code, 403)
        with self.settings(SOCIAL_MESSAGING_KEY=""):
            self.assertEqual(self.alice.get(url).status_code, 503)
        self.account.assert_not_called()

    def test_unavailable_account_service_does_not_create_relationship(self):
        self.account.side_effect = OSError("unavailable")
        result = self.alice.post(REQUESTS, {"peer_user_id": BOB}, format="json")
        self.assertEqual(result.status_code, 503)
        self.assertEqual(result["Retry-After"], "5")
        self.assertFalse(Relationship.objects.exists())
        self.account.side_effect = self.account_response
        circuit.cache_clear()
        recovered = self.alice.post(REQUESTS, {"peer_user_id": BOB}, format="json")
        self.assertEqual(recovered.status_code, 201)

    def test_missing_peer_does_not_create_relationship(self):
        self.account.side_effect = [
            (200, {"user_id": str(ALICE)}),
            (404, None),
        ]
        result = self.alice.post(REQUESTS, {"peer_user_id": BOB}, format="json")
        self.assertEqual(result.status_code, 404)
        self.assertFalse(Relationship.objects.exists())

    @override_settings(USER_WRITE_PER_MINUTE=1)
    def test_write_budget_is_shared_across_routes_and_isolated_by_user(self):
        self.invite()
        blocked = self.alice.put(f"{BASE}/blocks/{BOB}")
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(self.bob.put(f"{BASE}/blocks/{ALICE}").status_code, 204)
