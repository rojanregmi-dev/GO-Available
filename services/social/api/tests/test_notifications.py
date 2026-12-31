from unittest.mock import patch
from uuid import UUID, uuid4

from goa_runtime.identity import Principal
from goa_runtime.http import circuit
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api.models import Notification

BASE = "/api/v1/social"
NOTICES = f"{BASE}/notifications"
ACCOUNT = "https://account.example.invalid"
ALICE, BOB, CAROL = (UUID(int=i) for i in range(1, 4))


@override_settings(
    ACCOUNT_SERVICE_URL=ACCOUNT,
    SOCIAL_MESSAGING_KEY="test-key",
    NOTIFICATION_INGEST_KEY="notice-key",
)
class NotificationTests(TestCase):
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
            return 200, {"user_id": str(user)}
        peer = ALICE if user == BOB else BOB
        return 200, [{"user_id": str(peer)}]

    def ingest(self, **payload):
        body = {
            "recipient_user_id": str(BOB),
            "actor_user_id": str(ALICE),
            "kind": "COMMUNITY_INVITE",
            "dedupe_key": "community-invite:1",
            "payload": {"title": "Saturday crew"},
            **payload,
        }
        return APIClient().post(
            f"{NOTICES}/ingest",
            body,
            format="json",
            HTTP_X_NOTIFICATION_KEY="notice-key",
        )

    def test_inbox_requires_identity(self):
        self.assertEqual(APIClient().get(NOTICES).status_code, 401)

    def test_friend_request_and_decision_create_one_notice_each(self):
        created = self.alice.post(
            f"{BASE}/relationships", {"peer_user_id": BOB}, format="json"
        )
        self.assertEqual(created.status_code, 201)
        inbox = self.bob.get(NOTICES).json()
        self.assertEqual(inbox["unread"], 1)
        self.assertEqual(inbox["items"][0]["kind"], "FRIEND_REQUEST")
        self.assertEqual(self.alice.get(NOTICES).json()["items"], [])

        retry = self.alice.post(
            f"{BASE}/relationships", {"peer_user_id": BOB}, format="json"
        )
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(Notification.objects.count(), 1)

        decision = f"{BASE}/relationships/{created.data['id']}/decision"
        self.assertEqual(
            self.bob.post(decision, {"accept": True}, format="json").status_code, 200
        )
        alice_inbox = self.alice.get(NOTICES).json()
        self.assertEqual(alice_inbox["items"][0]["kind"], "FRIEND_ACCEPTED")

    def test_recipient_can_mark_one_or_all_notices_read(self):
        self.ingest()
        notice_id = self.bob.get(NOTICES).json()["items"][0]["id"]
        self.assertEqual(
            self.carol.post(f"{NOTICES}/{notice_id}/read").status_code, 404
        )
        marked = self.bob.post(f"{NOTICES}/{notice_id}/read")
        self.assertEqual(marked.status_code, 200)
        self.assertIsNotNone(marked.json()["read_at"])
        self.assertEqual(self.bob.get(NOTICES).json()["unread"], 0)

        self.ingest(dedupe_key="community-invite:2")
        self.assertEqual(self.bob.post(f"{NOTICES}/read-all").status_code, 204)
        self.assertEqual(self.bob.get(NOTICES).json()["unread"], 0)

    def test_ingest_accepts_new_kinds_and_retries_without_duplicates(self):
        first = self.ingest()
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["kind"], "COMMUNITY_INVITE")
        retry = self.ingest()
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json()["id"], first.json()["id"])
        self.assertEqual(Notification.objects.count(), 1)

    def test_ingest_requires_the_server_key(self):
        body = {
            "recipient_user_id": str(BOB),
            "kind": "MESSAGE",
            "dedupe_key": "message:1",
        }
        self.assertEqual(
            APIClient().post(f"{NOTICES}/ingest", body, format="json").status_code, 403
        )
        with self.settings(NOTIFICATION_INGEST_KEY=""):
            self.assertEqual(
                APIClient()
                .post(
                    f"{NOTICES}/ingest",
                    body,
                    format="json",
                    HTTP_X_NOTIFICATION_KEY="notice-key",
                )
                .status_code,
                503,
            )
