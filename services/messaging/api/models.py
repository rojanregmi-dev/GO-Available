import uuid

from django.db import models

from api.conversations.domain import MESSAGE_MAX_LENGTH


class Conversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    first_user_id = models.UUIDField(db_index=True, null=True)
    second_user_id = models.UUIDField(db_index=True, null=True)
    listing_id = models.UUIDField(unique=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        listing_id__isnull=True,
                        first_user_id__isnull=False,
                        second_user_id__isnull=False,
                        first_user_id__lt=models.F("second_user_id"),
                    )
                    | models.Q(
                        listing_id__isnull=False,
                        first_user_id__isnull=True,
                        second_user_id__isnull=True,
                    )
                ),
                name="messaging_pair_or_party",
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
        PLAN_CARD = "PLAN_CARD", "Plan card"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    sender_user_id = models.UUIDField()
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
                    models.Q(kind="TEXT", payload__isnull=True)
                    | models.Q(kind="PLAN_CARD", payload__isnull=False)
                ),
                name="messaging_message_kind_payload",
            ),
            models.UniqueConstraint(
                fields=["conversation", "sender_user_id", "client_message_id"],
                name="messaging_unique_client_message",
            ),
        ]
