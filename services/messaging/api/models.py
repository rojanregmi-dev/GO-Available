import uuid

from django.db import models

from api.conversations.domain import MESSAGE_MAX_LENGTH


class Conversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    first_user_id = models.UUIDField(db_index=True, null=True)
    second_user_id = models.UUIDField(db_index=True, null=True)
    listing_id = models.UUIDField(unique=True, null=True)
    community_id = models.UUIDField(unique=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        listing_id__isnull=True,
                        community_id__isnull=True,
                        first_user_id__isnull=False,
                        second_user_id__isnull=False,
                        first_user_id__lt=models.F("second_user_id"),
                    )
                    | models.Q(
                        listing_id__isnull=False,
                        community_id__isnull=True,
                        first_user_id__isnull=True,
                        second_user_id__isnull=True,
                    )
                    | models.Q(
                        community_id__isnull=False,
                        listing_id__isnull=True,
                        first_user_id__isnull=True,
                        second_user_id__isnull=True,
                    )
                ),
                name="messaging_pair_party_or_community",
            ),
            models.UniqueConstraint(
                fields=["first_user_id", "second_user_id"],
                name="messaging_unique_pair",
            ),
        ]

    def other_participant(self, user_id):
        if user_id == self.first_user_id:
            return self.second_user_id
        if user_id == self.second_user_id:
            return self.first_user_id
        raise ValueError("User is not a conversation participant.")


class Message(models.Model):
    class Kind(models.TextChoices):
        TEXT = "TEXT", "Text"
        JOIN = "JOIN", "Joined the group"
        PLAN_CARD = "PLAN_CARD", "Plan card"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    sender_user_id = models.UUIDField()
    admission_id = models.UUIDField(null=True, unique=True)
    client_message_id = models.UUIDField()
    body = models.CharField(max_length=MESSAGE_MAX_LENGTH)
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.TEXT)
    payload = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField()

    class Meta:
        indexes = [
            models.Index(
                fields=["conversation", "-created_at", "-id"],
                name="messaging_history_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        kind="TEXT", payload__isnull=True, admission_id__isnull=True
                    )
                    | models.Q(
                        kind="JOIN", payload__isnull=True, admission_id__isnull=False
                    )
                    | models.Q(
                        kind="PLAN_CARD",
                        payload__isnull=False,
                        admission_id__isnull=True,
                    )
                ),
                name="messaging_message_kind_payload",
            ),
            models.UniqueConstraint(
                fields=["conversation", "sender_user_id", "client_message_id"],
                name="messaging_unique_client_message",
            ),
        ]


class Receipt(models.Model):
    """A delivery is confirmed by a recipient device, never inferred from presence."""

    message = models.ForeignKey(
        Message, on_delete=models.CASCADE, related_name="receipts"
    )
    user_id = models.UUIDField()
    delivered_at = models.DateTimeField()
    read_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user_id", "message"], name="one_receipt_per_recipient"
            )
        ]


class WakeupRetry(models.Model):
    """Durable retry queue for failed inbox invalidations. Never store message text."""

    recipients = models.JSONField()
    event = models.JSONField()
    attempts = models.PositiveSmallIntegerField(default=0)
    due = models.DateTimeField(db_index=True)
