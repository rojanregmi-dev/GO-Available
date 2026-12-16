import uuid

from django.db import models


class Relationship(models.Model):
    """One row per pair gives friendship and blocks the same write lock."""

    class Status(models.TextChoices):
        NONE = "NONE", "None"
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    first_user_id = models.UUIDField()
    second_user_id = models.UUIDField()
    request_id = models.UUIDField(null=True, unique=True)
    requester_user_id = models.UUIDField(null=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.NONE)
    first_blocked = models.BooleanField(default=False)
    second_blocked = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["second_user_id"])]
        constraints = [
            models.UniqueConstraint(
                fields=["first_user_id", "second_user_id"], name="social_unique_pair"
            ),
            models.CheckConstraint(
                condition=models.Q(first_user_id__lt=models.F("second_user_id")),
                name="social_ordered_pair",
            ),
        ]

    @property
    def blocked(self):
        return self.first_blocked or self.second_blocked

    def block_field(self, user_id):
        return "first_blocked" if self.first_user_id == user_id else "second_blocked"

    def peer(self, user_id):
        return (
            self.second_user_id if self.first_user_id == user_id else self.first_user_id
        )
