from unittest.mock import patch
from uuid import uuid4

from goa_runtime.identity import Principal
from goa_runtime.http import DependencyUnavailable, circuit
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Conversation, Message


class CommunityChatTests(TestCase):
    """Account supplies the caller, Social supplies the current group roster."""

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
        self.owner_id, self.member_id, community_id = uuid4(), uuid4(), uuid4()
        self.owner = APIClient(HTTP_AUTHORIZATION="Bearer owner")
        self.member = APIClient(HTTP_AUTHORIZATION="Bearer member")
        self.outsider = APIClient(HTTP_AUTHORIZATION="Bearer outsider")
        self.open_url = f"/api/v1/messaging/communities/{community_id}/conversation"
        self.group = {
            "id": str(community_id),
            "name": "Saturday crew",
            "member_ids": [str(self.owner_id), str(self.member_id)],
        }
        self.social_unavailable = False
        upstream = self.enterContext(patch("api.dependencies._get_json"))
        upstream.side_effect = self.upstream
        self.enterContext(
            patch("goa_runtime.identity.get_json", side_effect=self.upstream)
        )

    def upstream(self, origin, path, authorization, dependency, headers=None):
        if dependency == "Account":
            self.assertEqual(path, "/api/v1/account/me")
            users = {
                "Bearer owner": self.owner_id,
                "Bearer member": self.member_id,
                "Bearer outsider": uuid4(),
            }
            return {"user_id": str(users[authorization])}
        if dependency == "Discovery" and path == "/api/v1/discovery/parties":
            return []
        self.assertEqual(dependency, "Social")
        if path == "/api/v1/social/communities":
            if self.social_unavailable:
                raise DependencyUnavailable("Social Service is unavailable.")
            return [self.group]
        self.assertEqual(
            path, f"/api/v1/social/communities/{self.group['id']}/messaging-access"
        )
        if self.social_unavailable:
            raise DependencyUnavailable("Social Service is unavailable.")
        if authorization == "Bearer outsider":
            from rest_framework.exceptions import NotFound

            raise NotFound("Group not found.")
        return self.group

    def test_members_share_group_history(self):
        thread = self.owner.post(self.open_url).json()["id"]
        self.assertEqual(self.member.post(self.open_url).json()["id"], thread)
        url = f"/api/v1/messaging/conversations/{thread}/messages"
        sent = self.owner.post(
            url, {"body": "Hi crew", "client_message_id": uuid4()}, format="json"
        )
        self.assertEqual(sent.status_code, 201)
        self.assertEqual(self.member.get(url).json(), [sent.json()])
        self.assertEqual(self.outsider.post(self.open_url).status_code, 404)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(Message.objects.count(), 1)

    def test_group_chat_fails_closed_during_social_outage_and_recovers(self):
        thread = self.owner.post(self.open_url).json()["id"]
        url = f"/api/v1/messaging/conversations/{thread}/messages"
        self.social_unavailable = True
        denied = self.member.post(
            url, {"body": "Hi", "client_message_id": uuid4()}, format="json"
        )
        self.assertEqual(denied.status_code, 503)
        self.assertEqual(denied["Retry-After"], "5")
        inbox = self.owner.get("/api/v1/messaging/inbox")
        self.assertEqual(inbox.status_code, 200)
        self.assertFalse(inbox.json()["communities_available"])
        self.social_unavailable = False
        sent = self.member.post(
            url, {"body": "Back", "client_message_id": uuid4()}, format="json"
        )
        self.assertEqual(sent.status_code, 201)
        restored = self.owner.get("/api/v1/messaging/inbox")
        self.assertTrue(restored.json()["communities_available"])
