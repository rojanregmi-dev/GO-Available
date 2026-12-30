from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient

from api.models import Listing
from api.tests.test_discovery import listing_payload


class PartyAccessTests(TestCase):
    def setUp(self):
        self.host, self.guest, self.other = (uuid4() for _ in range(3))
        self.subjects = {user: uuid4() for user in (self.host, self.guest, self.other)}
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
        # The existing listing API accepts ISO timestamps and sets the owner.
        data = listing_payload(self.host, capacity=1, filled_count=0)
        for key in ("starts_at", "ends_at"):
            data[key] = parse_datetime(data[key])
        self.party = Listing.objects.create(
            supabase_user_id=self.subjects[self.host], **data
        )
        self.base = f"/api/v1/discovery/listings/{self.party.pk}"

    def client_for(self, user):
        return APIClient(HTTP_AUTHORIZATION=str(user))

    def test_only_accepted_guests_can_see_party_and_repeat_approval_keeps_count(self):
        guest = self.client_for(self.guest)
        host = self.client_for(self.host)
        other = self.client_for(self.other)
        request = guest.post(self.base + "/join-requests")
        self.assertEqual(request.status_code, 201)
        join_id = request.json()["id"]
        other_request = other.post(self.base + "/join-requests")
        self.assertEqual(other_request.status_code, 201)

        decide = self.base + f"/join-requests/{join_id}/decision"
        self.assertEqual(guest.get(self.base + "/party").status_code, 404)
        self.assertEqual(
            guest.post(decide, {"accept": True}, format="json").status_code, 404
        )
        self.assertEqual(
            host.post(decide, {"accept": True}, format="json").status_code, 200
        )
        self.assertEqual(
            host.post(decide, {"accept": True}, format="json").status_code, 200
        )
        accepted = guest.get(self.base + "/party").json()
        self.assertEqual(accepted["member_ids"], [str(self.host), str(self.guest)])
        self.assertTrue(accepted["chat_open"])

        other_id = other_request.json()["id"]
        denied = host.post(
            self.base + f"/join-requests/{other_id}/decision",
            {"accept": True},
            format="json",
        )
        self.assertEqual(denied.status_code, 409)
        self.assertEqual(other.get(self.base + "/party").status_code, 404)
        self.party.refresh_from_db()
        self.assertEqual(self.party.filled_count, 1)

    def test_host_selects_waitlisted_guest_only_after_a_spot_opens(self):
        host, guest, other = [
            self.client_for(i) for i in (self.host, self.guest, self.other)
        ]
        url = self.base + "/join-requests"

        def accept(row):
            return host.post(
                f"{url}/{row['id']}/decision", {"accept": True}, format="json"
            )

        first = guest.post(url).json()
        self.assertEqual(accept(first).status_code, 200)
        waiting = other.post(url).json()
        self.assertEqual(waiting["status"], "WAITLISTED")
        self.assertEqual(other.post(url).json(), waiting)
        self.assertEqual(other.get(self.base + "/party").status_code, 404)
        self.assertEqual(accept(waiting).status_code, 409)
        self.assertEqual(other.delete(f"{url}/{first['id']}").status_code, 204)
        self.assertEqual(accept(waiting).status_code, 409)
        self.assertEqual(guest.delete(f"{url}/{first['id']}").status_code, 204)
        self.assertEqual(other.get(self.base + "/party").status_code, 404)
        self.assertEqual(accept(waiting).status_code, 200)
        self.assertEqual(accept(waiting).status_code, 200)
        roster = other.get(self.base + "/party").json()
        self.assertEqual(roster["member_ids"], [str(self.host), str(self.other)])
        self.assertEqual(len(roster["admissions"]), 2)
        self.assertEqual(guest.get(self.base + "/party").status_code, 404)
        self.party.refresh_from_db()
        self.assertEqual(self.party.filled_count, 1)

    def test_declined_waitlist_request_cannot_be_reset_by_the_guest(self):
        host = self.client_for(self.host)
        guest = self.client_for(self.guest)
        self.party.filled_count = self.party.capacity
        self.party.save()
        url = self.base + "/join-requests"
        waiting = guest.post(url).json()
        item = f"{url}/{waiting['id']}"
        declined = host.post(item + "/decision", {"accept": False}, format="json")
        self.assertEqual(declined.json()["status"], "DECLINED")
        self.assertEqual(guest.delete(item).status_code, 409)
        self.assertEqual(guest.post(url).json(), declined.json())
        self.assertEqual(guest.get(self.base + "/party").status_code, 404)

    def test_host_keeps_history_after_last_guest_leaves(self):
        from api.services.listings import update_listing
        from api.validation import ListingError

        host, guest = self.client_for(self.host), self.client_for(self.guest)
        joins = self.base + "/join-requests"
        created = guest.post(joins).json()
        decision = f"{joins}/{created['id']}/decision"
        self.assertEqual(
            host.post(decision, {"accept": True}, format="json").status_code, 200
        )
        self.assertEqual(guest.delete(f"{joins}/{created['id']}").status_code, 204)
        # Changing to another type would hide the host's existing group chat.
        with self.assertRaises(ListingError):
            update_listing(self.subjects[self.host], self.party.id, {"mode": "MEET"})
        self.assertEqual(guest.get(self.base + "/party").status_code, 404)
        history = host.get(self.base + "/party")
        self.assertEqual(history.status_code, 200)
        self.assertTrue(history.json()["chat_open"])
        parties = host.get("/api/v1/discovery/parties").json()
        self.assertTrue(parties[0]["chat_open"])
        self.assertEqual(history.json()["member_ids"], [str(self.host)])

    def test_capacity_changes_reconcile_waitlist_and_close_prevents_approval(self):
        from api.services.listings import close_listing, update_listing

        self.party.capacity = 2
        self.party.save()
        host, guest, other = (
            self.client_for(i) for i in (self.host, self.guest, self.other)
        )
        joins = self.base + "/join-requests"
        first = guest.post(joins).json()
        waiting = other.post(joins).json()
        self.assertEqual(
            host.post(
                f"{joins}/{first['id']}/decision", {"accept": True}, format="json"
            ).status_code,
            200,
        )
        update_listing(self.subjects[self.host], self.party.pk, {"capacity": 1})
        current = host.get(joins).json()
        self.assertEqual(
            next(row for row in current if row["id"] == waiting["id"])["status"],
            "WAITLISTED",
        )
        close_listing(self.subjects[self.host], self.party.pk)
        response = host.post(
            f"{joins}/{waiting['id']}/decision", {"accept": True}, format="json"
        )
        self.assertEqual(response.status_code, 409)
