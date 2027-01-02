import uuid

from django.db import models


class DiscoveryIdentity(models.Model):
    """Binds one Supabase sign-in to one stable GO account id.

    Discovery stores the account id on listings. It does not store profile fields.
    """

    supabase_user_id = models.UUIDField(unique=True)
    user_id = models.UUIDField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return str(self.user_id)


class ViewerLocation(models.Model):
    user_id = models.UUIDField(unique=True)
    supabase_user_id = models.UUIDField(unique=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    radius_meters = models.PositiveIntegerField()
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user_id} @ {self.latitude},{self.longitude}"


class Listing(models.Model):
    class Mode(models.TextChoices):
        EARN = "EARN"
        ACTIVITY = "ACTIVITY"
        MEET = "MEET"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_post_id = models.UUIDField(null=True, editable=False)
    create_fingerprint = models.CharField(max_length=64, blank=True, editable=False)
    user_id = models.UUIDField()
    supabase_user_id = models.UUIDField()
    title = models.CharField(max_length=80)
    mode = models.CharField(max_length=16, choices=Mode.choices)
    place = models.CharField(max_length=120)
    note = models.CharField(max_length=500, blank=True)
    theme = models.CharField(max_length=40, blank=True)
    photo = models.CharField(max_length=80, blank=True)
    image = models.ImageField(upload_to="listings/", blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    latitude = models.FloatField()
    longitude = models.FloatField()
    capacity = models.PositiveIntegerField()
    filled_count = models.PositiveIntegerField(default=0)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["supabase_user_id", "client_post_id"],
                name="discovery_unique_client_post",
            )
        ]
        indexes = [
            models.Index(
                fields=["starts_at", "id"],
                condition=models.Q(closed_at__isnull=True),
                name="open_listing_start",
            ),
            models.Index(fields=["ends_at", "closed_at"]),
            models.Index(fields=["mode", "starts_at"]),
            models.Index(fields=["latitude", "longitude"]),
            models.Index(fields=["user_id"]),
        ]

    def __str__(self):
        return self.title


class JoinRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        WAITLISTED = "WAITLISTED", "Waitlisted"
        DECLINED = "DECLINED", "Declined"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(
        Listing, on_delete=models.CASCADE, related_name="join_requests"
    )
    user_id = models.UUIDField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["listing", "user_id"], name="discovery_one_request_per_guest"
            )
        ]
        indexes = [models.Index(fields=["user_id", "status"])]


class Admission(models.Model):
    """Durable approval event. Its ID lets Messaging replay without duplicates."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(
        Listing, on_delete=models.CASCADE, related_name="admissions"
    )
    user_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
