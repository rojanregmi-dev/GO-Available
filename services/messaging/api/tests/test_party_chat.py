from unittest.mock import patch
from uuid import uuid4

from goa_runtime.identity import Principal
from goa_runtime.http import DependencyUnavailable, circuit
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Conversation, Message


class PartyChatTests(TestCase):
    """Account supplies the caller, Discovery supplies the current roster."""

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
        self.host_id, self.guest_id, listing_id = uuid4(), uuid4(), uuid4()
        self.host = APIClient(HTTP_AUTHORIZATION="Bearer host")
        self.guest = APIClient(HTTP_AUTHORIZATION="Bearer guest")
        self.open_url = f"/api/v1/messaging/parties/{listing_id}/conversation"
        self.party = {
            "id": str(listing_id),
            "title": "Basketball",
            "place": "Gym",
            "starts_at": "2026-01-01T16:00:00Z",
            "chat_open": True,
            "member_ids": [str(self.host_id), str(self.guest_id)],
        }
        self.discovery_unavailable = False
        upstream = self.enterContext(patch("api.dependencies._get_json"))
        upstream.side_effect = self.upstream
        self.enterContext(
            patch("goa_runtime.identity.get_json", side_effect=self.upstream)
        )

    def upstream(self, origin, path, authorization, dependency):
        if dependency == "Account":
            self.assertEqual(path, "/api/v1/account/me")
            users = {"Bearer host": self.host_id, "Bearer guest": self.guest_id}
            return {"user_id": str(users[authorization])}
        if dependency == "Social" and path == "/api/v1/social/communities":
            return []
        self.assertEqual(dependency, "Discovery")
        if path == "/api/v1/discovery/parties":
            if self.discovery_unavailable:
                raise DependencyUnavailable("Discovery Service is unavailable.")
            return [
                {
                    "id": self.party["id"],
                    "chat_open": self.party["chat_open"],
                    "role": "HOST",
                    "latest_join": None,
                }
            ]
        self.assertEqual(path, f"/api/v1/discovery/listings/{self.party['id']}/party")
        if self.discovery_unavailable:
            raise DependencyUnavailable("Discovery Service is unavailable.")
        return self.party

    def test_host_and_guest_share_history(self):
        thread = self.host.post(self.open_url).json()["id"]
        self.assertEqual(self.guest.post(self.open_url).json()["id"], thread)
        url = f"/api/v1/messaging/conversations/{thread}/messages"
        sent = self.host.post(
            url, {"body": "Hi", "client_message_id": uuid4()}, format="json"
        )
        self.assertEqual(sent.status_code, 201)
        self.assertEqual(self.guest.get(url).json(), [sent.json()])

    def test_closed_chat_does_not_create_a_conversation(self):
        self.party["chat_open"] = False
        self.assertEqual(self.host.post(self.open_url).status_code, 404)
        self.assertFalse(Conversation.objects.exists())

    def test_read_and_send_recheck_membership(self):
        thread = self.guest.post(self.open_url).json()["id"]
        self.party["member_ids"].remove(str(self.guest_id))
        url = f"/api/v1/messaging/conversations/{thread}/messages"
        self.assertEqual(self.guest.get(url).status_code, 404)
        sent = self.guest.post(
            url, {"body": "Hi", "client_message_id": uuid4()}, format="json"
        )
        self.assertEqual(sent.status_code, 404)
        self.assertFalse(Message.objects.exists())

    def test_approvals_replayed_once_and_departed_guests_lose_receipts(self):
        self.party["admissions"] = [{"id": str(uuid4()), "user_id": str(self.guest_id)}]
        thread = self.host.post(self.open_url).json()["id"]
        self.guest.post(self.open_url)
        url = f"/api/v1/messaging/conversations/{thread}"
        events = self.host.get(url + "/messages").json()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["kind"], "JOIN")
        sent = self.host.post(
            url + "/messages",
            {"client_message_id": uuid4(), "body": "hello"},
            format="json",
        )
        self.party["member_ids"].remove(str(self.guest_id))
        self.assertEqual(self.guest.get(url + "/pending").status_code, 404)
        self.assertEqual(
            self.guest.post(
                url + "/receipts",
                {"message_ids": [sent.json()["id"]], "state": "read"},
                format="json",
            ).status_code,
            404,
        )

    def test_party_chat_fails_closed_during_discovery_outage_and_recovers(self):
        thread = self.guest.post(self.open_url).json()["id"]
        url = f"/api/v1/messaging/conversations/{thread}/messages"
        self.discovery_unavailable = True
        denied = self.guest.post(
            url, {"body": "Hi", "client_message_id": uuid4()}, format="json"
        )
        self.assertEqual(denied.status_code, 503)
        self.assertEqual(denied["Retry-After"], "5")
        inbox = self.host.get("/api/v1/messaging/inbox")
        self.assertEqual(inbox.status_code, 200)
        self.assertFalse(inbox.json()["parties_available"])
        self.assertFalse(Message.objects.exists())
        self.discovery_unavailable = False
        sent = self.guest.post(
            url, {"body": "Hi", "client_message_id": uuid4()}, format="json"
        )
        self.assertEqual(sent.status_code, 201)
        restored = self.host.get("/api/v1/messaging/inbox")
        self.assertTrue(restored.json()["parties_available"])
