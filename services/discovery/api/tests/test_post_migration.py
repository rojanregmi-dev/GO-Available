from uuid import uuid4

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from api.tests.test_discovery import listing_payload

OLD = [("api", "0003_activity_waitlist")]
NEW = [("api", "0004_listing_client_post_id_listing_create_fingerprint_and_more")]


class LegacyPostMigrationTests(TransactionTestCase):
    def test_existing_post_guests_and_waitlist_are_preserved(self):
        executor = MigrationExecutor(connection)
        executor.migrate(OLD)
        self.addCleanup(self.restore_schema)
        old = executor.loader.project_state(OLD).apps
        host, guest, waiting = uuid4(), uuid4(), uuid4()
        listing = old.get_model("api", "Listing").objects.create(
            supabase_user_id=uuid4(),
            **listing_payload(host, capacity=1, filled_count=1)
        )
        requests = old.get_model("api", "JoinRequest").objects
        accepted = requests.create(
            listing_id=listing.pk, user_id=guest, status="ACCEPTED"
        )
        pending = requests.create(
            listing_id=listing.pk, user_id=waiting, status="PENDING"
        )
        self.restore_schema()
        from api.models import Admission, JoinRequest, Listing

        post = Listing.objects.get(pk=listing.pk)
        self.assertIsNone(post.client_post_id)
        self.assertEqual(post.filled_count, 1)
        self.assertEqual(JoinRequest.objects.get(pk=accepted.pk).status, "ACCEPTED")
        self.assertEqual(JoinRequest.objects.get(pk=pending.pk).status, "WAITLISTED")
        self.assertEqual(Admission.objects.get(listing_id=post.pk).user_id, guest)

    @staticmethod
    def restore_schema():
        MigrationExecutor(connection).migrate(NEW)
