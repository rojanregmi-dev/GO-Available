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


class Community(models.Model):
    """A named group owned by Social. Members share the same crew."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=40)
    owner_user_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["owner_user_id", "-created_at"])]


class CommunityMember(models.Model):
    community = models.ForeignKey(
        Community, on_delete=models.CASCADE, related_name="members"
    )
    user_id = models.UUIDField()
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["community", "user_id"], name="social_unique_community_member"
            )
        ]
        indexes = [models.Index(fields=["user_id", "-joined_at"])]


class Notification(models.Model):
    """In-app update for one recipient. New kinds reuse this row shape."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient_user_id = models.UUIDField()
    actor_user_id = models.UUIDField(null=True, blank=True)
    kind = models.CharField(max_length=40)
    subject_id = models.UUIDField(null=True, blank=True)
    payload = models.JSONField(default=dict)
    dedupe_key = models.CharField(max_length=120)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["recipient_user_id", "dedupe_key"],
                name="social_notification_dedupe",
            )
        ]
        indexes = [
            models.Index(
                fields=["recipient_user_id", "-created_at", "-id"],
                name="social_notification_inbox",
            ),
            models.Index(
                fields=["recipient_user_id"],
                condition=models.Q(read_at__isnull=True),
                name="social_unread_notifications",
            ),
        ]
