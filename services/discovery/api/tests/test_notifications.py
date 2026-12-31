from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient

from api.models import Listing
from api.tests.test_discovery import listing_payload


class PartyNotificationTests(TestCase):
    def setUp(self):
        self.host, self.guest = uuid4(), uuid4()
        self.subjects = {user: uuid4() for user in (self.host, self.guest)}
        callers = {str(user): user for user in self.subjects}
        self.enterContext(
            patch(
                "api.views.parties.get_caller",
                side_effect=lambda req: SimpleNamespace(
                    user_id=callers[req.headers["Authorization"]]
                ),
            )
        )
        self.enterContext(
            patch(
                "api.views.parties.get_current_user_from_headers",
                side_effect=lambda headers: SimpleNamespace(
                    supabase_user_id=self.subjects[callers[headers["Authorization"]]]
                ),
            )
        )
        data = listing_payload(self.host, capacity=1, filled_count=0)
        for key in ("starts_at", "ends_at"):
            data[key] = parse_datetime(data[key])
        self.party = Listing.objects.create(
            supabase_user_id=self.subjects[self.host], **data
        )
        self.emit = self.enterContext(patch("api.notifications.emit_notification"))
        self.base = f"/api/v1/discovery/listings/{self.party.pk}"

    def client_for(self, user):
        return APIClient(HTTP_AUTHORIZATION=str(user))

    def test_join_approval_and_leave_emit_notices(self):
        guest = self.client_for(self.guest)
        host = self.client_for(self.host)
        created = guest.post(self.base + "/join-requests")
        self.assertEqual(created.status_code, 201)
        kinds = [call.kwargs["kind"] for call in self.emit.call_args_list]
        self.assertEqual(kinds, ["JOIN_REQUEST"])

        self.emit.reset_mock()
        decision = self.base + f"/join-requests/{created.json()['id']}/decision"
        self.assertEqual(
            host.post(decision, {"accept": True}, format="json").status_code, 200
        )
        kinds = [call.kwargs["kind"] for call in self.emit.call_args_list]
        self.assertEqual(kinds, ["JOIN_APPROVED"])

        self.emit.reset_mock()
        left = guest.delete(self.base + f"/join-requests/{created.json()['id']}")
        self.assertEqual(left.status_code, 204)
        kinds = [call.kwargs["kind"] for call in self.emit.call_args_list]
        self.assertEqual(kinds, ["PARTY_LEFT"])
