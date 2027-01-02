from unittest.mock import patch
from uuid import UUID, uuid4

from django.core.cache import cache
from goa_runtime.identity import Principal
from goa_runtime.http import circuit
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api.models import Conversation, Message

BASE = "/api/v1/messaging/conversations"
ACCOUNT = "https://account.example.invalid"
SOCIAL = "https://social.example.invalid"
ALICE = UUID(int=1)
BOB = UUID(int=2)
CAROL = UUID(int=3)


@override_settings(ACCOUNT_SERVICE_URL=ACCOUNT, SOCIAL_SERVICE_URL=SOCIAL)
class MessagingTests(TestCase):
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
        self.blocked = False
        self.are_friends = True
        self.social_unavailable = False
        self.account_unavailable = False
        self.enterContext(patch("goa_runtime.http.read", side_effect=self.upstream))
        self.alice = APIClient(HTTP_AUTHORIZATION="Bearer alice")
        self.bob = APIClient(HTTP_AUTHORIZATION="Bearer bob")
        self.carol = APIClient(HTTP_AUTHORIZATION="Bearer carol")

    def upstream(self, origin, path, headers, limit):
        user = {
            "Bearer alice": ALICE,
            "Bearer bob": BOB,
            "Bearer carol": CAROL,
        }.get(headers["Authorization"])
        if not user:
            return 401, None

        if origin + path == f"{ACCOUNT}/api/v1/account/me":
            if self.account_unavailable:
                raise OSError("Account unavailable")
            return 200, {"user_id": str(user)}

        if origin + path == f"{SOCIAL}/api/v1/social/communities":
            if self.social_unavailable:
                raise OSError("Social unavailable")
            return 200, []
        if path == "/api/v1/discovery/parties":
            return 200, []

        peer = BOB if user == ALICE else ALICE
        assert origin + path == f"{SOCIAL}/api/v1/social/messaging-permission/{peer}"
        if self.social_unavailable:
            raise OSError("Social unavailable")
        return 200, {"are_friends": self.are_friends, "blocked": self.blocked}

    def open_conversation(self):
        response = self.alice.post(BASE, {"peer_user_id": BOB}, format="json")
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def send(self, thread, *, client=None, body="  Hello  ", client_message_id=None):
        return (client or self.alice).post(
            f"{BASE}/{thread}/messages",
            {
                "client_message_id": client_message_id or uuid4(),
                "body": body,
                "sender_user_id": CAROL,
            },
            format="json",
        )

    def test_two_participants_share_one_conversation_and_can_exchange_messages(self):
        thread = self.open_conversation()
        same = self.bob.post(BASE, {"peer_user_id": ALICE}, format="json")
        self.assertEqual(same.status_code, 200)
        self.assertEqual(same.json()["id"], thread)
        self.assertEqual(Conversation.objects.count(), 1)

        first = self.send(thread)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["body"], "Hello")
        self.assertEqual(first.json()["sender_user_id"], str(ALICE))

        reply = self.send(thread, client=self.bob, body="Hi Alice")
        self.assertEqual(reply.status_code, 201)
        self.assertEqual(reply.json()["sender_user_id"], str(BOB))

        inbox = self.bob.get(BASE).json()
        self.assertEqual([row["id"] for row in inbox], [thread])
        history = f"{BASE}/{thread}/messages"
        page = self.alice.get(history, {"limit": 1}).json()
        self.assertEqual([row["id"] for row in page], [reply.json()["id"]])
        older = self.alice.get(history, {"before": page[0]["id"]}).json()
        self.assertEqual([row["id"] for row in older], [first.json()["id"]])

    def test_retries_do_not_duplicate_messages(self):
        thread = self.open_conversation()
        client_id = uuid4()
        initial = self.send(thread, client_message_id=client_id)
        repeated = self.send(thread, client_message_id=client_id, body="Hello")
        self.assertEqual(initial.status_code, 201)
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(initial.json(), repeated.json())
        conflicting = self.send(thread, client_message_id=client_id, body="Changed")
        self.assertEqual(conflicting.status_code, 409)
        self.assertEqual(Message.objects.count(), 1)

    def test_outsider_cannot_list_read_or_send_to_thread(self):
        thread = self.open_conversation()
        self.assertEqual(self.carol.get(BASE).json(), [])
        self.assertEqual(self.carol.get(f"{BASE}/{thread}/messages").status_code, 404)
        self.assertEqual(self.send(thread, client=self.carol).status_code, 404)

        other = Conversation.objects.create(first_user_id=BOB, second_user_id=CAROL)
        foreign_cursor = Message.objects.create(
            conversation=other,
            sender_user_id=CAROL,
            client_message_id=uuid4(),
            body="Other conversation",
            created_at=other.created_at,
        )
        response = self.alice.get(
            f"{BASE}/{thread}/messages", {"before": foreign_cursor.pk}
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Message.objects.count(), 1)

    def test_nonfriends_and_blocks_prevent_open_and_blocks_prevent_send(self):
        self.are_friends = False
        payload = {"peer_user_id": BOB}
        self.assertEqual(self.alice.post(BASE, payload, format="json").status_code, 403)
        self.assertEqual(Conversation.objects.count(), 0)
        self.are_friends = True
        thread = self.open_conversation()
        self.blocked = True
        self.assertEqual(self.alice.post(BASE, payload, format="json").status_code, 403)
        for client in (self.alice, self.bob):
            self.assertEqual(self.send(thread, client=client).status_code, 403)
            self.assertEqual(client.get(f"{BASE}/{thread}/messages").status_code, 200)
        self.assertEqual(Message.objects.count(), 0)

    def test_dependency_outages_fail_closed(self):
        thread = self.open_conversation()
        self.social_unavailable = True
        response = self.send(thread)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response["Retry-After"], "5")
        self.assertEqual(
            self.alice.post(BASE, {"peer_user_id": BOB}, format="json").status_code, 503
        )
        self.assertEqual(Message.objects.count(), 0)
        inbox = self.alice.get("/api/v1/messaging/inbox")
        self.assertEqual(inbox.status_code, 200)
        self.assertFalse(inbox.json()["communities_available"])
        self.assertTrue(inbox.json()["parties_available"])
        cache.clear()  # Exercise an Account cache miss during the outage.
        self.account_unavailable = True
        self.assertEqual(self.alice.get(BASE).status_code, 503)

    def test_direct_chat_and_inbox_recover_after_dependency_outages(self):
        thread = self.open_conversation()
        self.social_unavailable = True
        self.assertEqual(self.send(thread).status_code, 503)
        self.social_unavailable = False
        circuit.cache_clear()
        recovered = self.send(thread, body="Back")
        self.assertEqual(recovered.status_code, 201)
        inbox = self.alice.get("/api/v1/messaging/inbox")
        self.assertEqual(inbox.status_code, 200)
        self.assertTrue(inbox.json()["communities_available"])
        self.assertTrue(inbox.json()["parties_available"])
        cache.clear()
        self.account_unavailable = True
        self.assertEqual(self.alice.get(BASE).status_code, 503)
        self.account_unavailable = False
        circuit.cache_clear()
        self.assertEqual(self.alice.get(BASE).status_code, 200)

    def test_missing_identity_and_invalid_payloads_are_rejected(self):
        for client in (
            APIClient(HTTP_X_SUPABASE_USER_ID=str(ALICE)),
            APIClient(HTTP_AUTHORIZATION="Bearer invalid"),
        ):
            response = client.get(BASE)
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response["WWW-Authenticate"], "Bearer")

        self.assertEqual(
            self.alice.post(BASE, {"peer_user_id": ALICE}, format="json").status_code,
            400,
        )
        thread = self.open_conversation()
        for body in ("   ", "x" * 6001, 123, "\x00"):
            with self.subTest(body_type=type(body).__name__):
                self.assertEqual(self.send(thread, body=body).status_code, 400)
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(self.alice.get(BASE, {"limit": 201}).status_code, 400)

    def test_plan_card_is_visible_to_both_participants_in_text_history(self):
        thread = self.open_conversation()
        text = self.send(thread)
        self.assertEqual(text.status_code, 201)
        self.assertEqual(text.json()["kind"], "TEXT")
        self.assertIsNone(text.json()["payload"])

        plan = self.bob.post(
            f"{BASE}/{thread}/plans",
            {
                "client_message_id": uuid4(),
                "title": "  Pickup basketball  ",
                "planned_at": "2026-11-15T18:30:00-06:00",
                "place": "  Rec Center  ",
                "sender_user_id": CAROL,
            },
            format="json",
        )
        self.assertEqual(plan.status_code, 201)
        card = plan.json()
        self.assertEqual(card["sender_user_id"], str(BOB))
        self.assertEqual(card["kind"], "PLAN_CARD")
        self.assertEqual(card["body"], "Pickup basketball")
        self.assertEqual(
            card["payload"],
            {
                "title": "Pickup basketball",
                "planned_at": "2026-11-16T00:30:00.000000+00:00",
                "place": "Rec Center",
            },
        )
        for participant in (self.alice, self.bob):
            history = participant.get(f"{BASE}/{thread}/messages")
            self.assertEqual(history.json(), [card, text.json()])

    def test_plan_retries_reuse_card_and_conflict_with_changed_content(self):
        thread = self.open_conversation()
        url = f"{BASE}/{thread}/plans"
        client_id = uuid4()
        data = {
            "client_message_id": client_id,
            "title": "Coffee",
            "planned_at": "2026-11-15T10:00:00-06:00",
        }
        first = self.alice.post(url, data, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertIsNone(first.json()["payload"]["place"])
        data["planned_at"] = "2026-11-15T16:00:00Z"
        repeat = self.alice.post(url, data, format="json")
        self.assertEqual(repeat.status_code, 200)
        self.assertEqual(repeat.json(), first.json())
        changed = self.alice.post(url, {**data, "place": "Library"}, format="json")
        self.assertEqual(changed.status_code, 409)
        self.assertEqual(
            self.send(thread, body="Coffee", client_message_id=client_id).status_code,
            409,
        )
        self.assertEqual(Message.objects.count(), 1)

    def test_plan_creation_enforces_participants_blocks_and_validation(self):
        thread = self.open_conversation()
        url = f"{BASE}/{thread}/plans"
        data = {"client_message_id": uuid4(), "title": "Coffee"}
        self.assertEqual(self.carol.post(url, data, format="json").status_code, 404)
        self.blocked = True
        self.assertEqual(self.bob.post(url, data, format="json").status_code, 403)
        self.blocked = False
        self.social_unavailable = True
        self.assertEqual(self.alice.post(url, data, format="json").status_code, 503)
        self.social_unavailable = False
        for invalid in ({"title": " "}, {"title": 4}, {"planned_at": "later"}):
            with self.subTest(invalid=invalid):
                response = self.alice.post(url, {**data, **invalid}, format="json")
                self.assertEqual(response.status_code, 400)
        self.assertEqual(Message.objects.count(), 0)

    def test_receipts_are_per_recipient_and_never_skip_a_missing_message(self):
        thread = self.open_conversation()
        url = f"{BASE}/{thread}"
        first = self.send(thread, body="one").json()["id"]
        second = self.send(thread, body="two").json()["id"]

        def ack(client, message_id, state="delivered"):
            return client.post(
                url + "/receipts",
                {"message_ids": [message_id], "state": state},
                format="json",
            )

        def summary():
            with patch(
                "api.conversations.delivery.accessible_parties", return_value={}
            ), patch(
                "api.conversations.delivery.accessible_communities", return_value=set()
            ):
                return self.bob.get("/api/v1/messaging/inbox").json()["threads"][0]

        self.assertEqual(summary()["pending"], 2)
        self.assertEqual(summary()["last_message"]["body"], "two")
        self.assertEqual(ack(self.bob, second).status_code, 204)
        self.assertEqual(
            [row["id"] for row in self.bob.get(url + "/pending").json()], [first]
        )
        self.assertEqual(summary()["unread"], 2)
        self.assertEqual(summary()["pending"], 1)
        self.assertEqual(ack(self.bob, second, "read").status_code, 204)
        before = self.alice.get(url + "/receipts?message_id=" + second).json()[
            "receipts"
        ]
        self.assertEqual(len(before), 1)
        self.assertEqual(before[0]["user_id"], str(BOB))
        self.assertIsNotNone(before[0]["read_at"])
        self.assertEqual(ack(self.bob, second).status_code, 204)
        self.assertEqual(
            self.alice.get(url + "/receipts?message_id=" + second).json()["receipts"],
            before,
        )
        self.assertEqual(ack(self.carol, first).status_code, 404)
        self.assertEqual(ack(self.alice, first).status_code, 404)
        self.assertEqual(ack(self.bob, str(uuid4())).status_code, 404)
        self.assertEqual(summary()["unread"], 1)
        self.assertEqual(ack(self.bob, first, "read").status_code, 204)
        self.assertEqual(summary()["unread"], 0)
        self.assertEqual(self.bob.get(url + "/pending").json(), [])

    def test_blocked_peer_cannot_see_presence_or_read_receipts(self):
        thread = self.open_conversation()
        self.blocked = True
        with patch("api.views.delivery.online_members") as presence:
            result = self.bob.get(f"{BASE}/{thread}/receipts")
            self.assertEqual(result.json(), {"online": None, "receipts": []})
            presence.assert_not_called()

    @override_settings(REDIS_URL="redis://unused")
    def test_a_failed_notification_still_leaves_a_pending_message(self):
        from redis.exceptions import ConnectionError

        thread = self.open_conversation()
        with self.assertLogs("api.live", level="WARNING"), patch(
            "api.live.broker", side_effect=ConnectionError
        ), self.captureOnCommitCallbacks(execute=True):
            sent = self.send(thread, body="catch up")
            self.assertEqual(sent.status_code, 201)
        self.assertEqual(self.bob.get(f"{BASE}/{thread}/pending").json(), [sent.json()])

        from api.models import WakeupRetry
        from api.management.commands.retry_wakeups import dispatch

        job = WakeupRetry.objects.get()
        self.assertNotIn("catch up", str(job.event))
        with patch("api.management.commands.retry_wakeups.publish_event") as publish:
            self.assertTrue(dispatch())
            publish.assert_called_once_with(job.recipients, job.event)
            self.assertFalse(dispatch())
