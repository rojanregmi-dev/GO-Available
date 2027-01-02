import re
import uuid
from datetime import date

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._]{2,29}$")


def validate_username(value):
    if not USERNAME_PATTERN.fullmatch(value):
        raise ValidationError(
            "Username must be 3-30 characters and use lowercase letters, numbers, dots, or underscores."
        )


def validate_date_of_birth(value):
    if value is None:
        return
    if value > timezone.localdate():
        raise ValidationError("Date of birth cannot be in the future.")
    if value < date(1900, 1, 1):
        raise ValidationError("Enter a valid date of birth.")


class Account(models.Model):
    user_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    supabase_user_id = models.UUIDField(unique=True)
    user_number = models.PositiveBigIntegerField(unique=True)
    username = models.CharField(
        max_length=30,
        unique=True,
        validators=[validate_username],
    )
    display_name = models.CharField(max_length=80, blank=True)
    date_of_birth = models.DateField(
        null=True, blank=True, validators=[validate_date_of_birth]
    )
    avatar = models.ImageField(upload_to="avatars/", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["username"]),
            models.Index(fields=["user_number"]),
        ]

    def __str__(self):
        return f"@{self.username}"


class CalendarEntry(models.Model):
    class Kind(models.TextChoices):
        PLAN = "PLAN", "Plan"
        EVENT = "EVENT", "Event"
        MEETING = "MEETING", "Meeting"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(
        Account, on_delete=models.CASCADE, related_name="calendar_entries"
    )
    title = models.CharField(max_length=80)
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.PLAN)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    place = models.CharField(max_length=120, blank=True)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at", "id"]
        indexes = [models.Index(fields=["account", "starts_at"])]

    def __str__(self):
        return self.title
