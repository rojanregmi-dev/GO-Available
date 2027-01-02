from unittest.mock import patch
from uuid import UUID, uuid4

from goa_runtime.identity import Principal
from goa_runtime.http import circuit
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api.models import Community, Notification

BASE = "/api/v1/social"
GROUPS = f"{BASE}/communities"
REQUESTS = f"{BASE}/relationships"
ACCOUNT = "https://account.example.invalid"
ALICE, BOB, CAROL = (UUID(int=i) for i in range(1, 4))


@override_settings(ACCOUNT_SERVICE_URL=ACCOUNT, SOCIAL_MESSAGING_KEY="test-key")
class CommunityTests(TestCase):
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
        for peer in (ALICE, BOB, CAROL):
            if origin + path == f"{ACCOUNT}/api/v1/account/people?user_id={peer}":
                return 200, [{"user_id": str(peer)}]
        self.fail(f"unexpected account lookup {path}")

    def befriend(self, client, peer):
        response = client.post(REQUESTS, {"peer_user_id": peer}, format="json")
        self.assertEqual(response.status_code, 201)
        decision = (self.bob if peer == BOB else self.carol).post(
            f"{REQUESTS}/{response.data['id']}/decision",
            {"accept": True},
            format="json",
        )
        self.assertEqual(decision.status_code, 200)

    def test_create_named_group_and_hide_it_from_outsiders(self):
        created = self.alice.post(GROUPS, {"name": "  Saturday   crew "}, format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["name"], "Saturday crew")
        self.assertEqual(created.data["member_count"], 1)
        self.assertEqual(created.data["members"][0]["user_id"], str(ALICE))

        listed = self.alice.get(GROUPS)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data[0]["name"], "Saturday crew")
        self.assertNotIn("members", listed.data[0])

        hidden = self.bob.get(f"{GROUPS}/{created.data['id']}")
        self.assertEqual(hidden.status_code, 404)
        access = self.alice.get(
            f"{GROUPS}/{created.data['id']}/messaging-access",
            HTTP_X_MESSAGING_KEY="test-key",
        )
        self.assertEqual(access.status_code, 200)
        self.assertEqual(access.data["name"], "Saturday crew")
        self.assertEqual(access.data["member_ids"], [str(ALICE)])
        denied = self.alice.get(f"{GROUPS}/{created.data['id']}/messaging-access")
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(APIClient().get(GROUPS).status_code, 401)

    def test_owner_can_add_a_friend_and_the_friend_is_notified(self):
        self.befriend(self.alice, BOB)
        created = self.alice.post(GROUPS, {"name": "Court regulars"}, format="json")
        added = self.alice.post(
            f"{GROUPS}/{created.data['id']}/members",
            {"peer_user_id": BOB},
            format="json",
        )
        self.assertEqual(added.status_code, 201)
        self.assertEqual(added.data["member_count"], 2)
        visible = self.bob.get(f"{GROUPS}/{created.data['id']}")
        self.assertEqual(visible.status_code, 200)
        notice = Notification.objects.get(recipient_user_id=BOB, kind="COMMUNITY_ADDED")
        self.assertEqual(notice.payload["title"], "Court regulars")
        self.assertEqual(str(notice.subject_id), created.data["id"])

        stranger = self.alice.post(
            f"{GROUPS}/{created.data['id']}/members",
            {"peer_user_id": CAROL},
            format="json",
        )
        self.assertEqual(stranger.status_code, 403)

    def test_leaving_transfers_ownership_then_deletes_the_empty_group(self):
        self.befriend(self.alice, BOB)
        created = self.alice.post(GROUPS, {"name": "Trail club"}, format="json")
        group_id = created.data["id"]
        self.alice.post(
            f"{GROUPS}/{group_id}/members", {"peer_user_id": BOB}, format="json"
        )
        left = self.alice.post(f"{GROUPS}/{group_id}/leave")
        self.assertEqual(left.status_code, 204)
        remaining = self.bob.get(f"{GROUPS}/{group_id}")
        self.assertEqual(remaining.status_code, 200)
        self.assertEqual(remaining.data["owner_user_id"], str(BOB))
        gone = self.bob.post(f"{GROUPS}/{group_id}/leave")
        self.assertEqual(gone.status_code, 204)
        self.assertFalse(Community.objects.filter(id=group_id).exists())

    def test_short_names_are_rejected(self):
        response = self.alice.post(GROUPS, {"name": "Go"}, format="json")
        self.assertEqual(response.status_code, 400)
