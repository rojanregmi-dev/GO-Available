"""Record, list, and mark in-app notifications. New kinds reuse this store."""

import json
import logging
import re
from functools import lru_cache
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from redis import Redis, RedisError
from rest_framework.exceptions import NotFound, ValidationError

from api.models import Notification

KIND = re.compile(r"^[A-Z][A-Z0-9_]{1,39}$")
DEDUPE = re.compile(r"^[A-Za-z0-9:._-]{1,120}$")
PAGE_SIZE = 50
PAYLOAD_LIMIT = 2048


@lru_cache(maxsize=1)
def _broker(url):
    return Redis.from_url(url, socket_connect_timeout=0.4, socket_timeout=0.4)


def _uuid(value, field, *, required=False):
    if value in (None, ""):
        if required:
            raise ValidationError({field: "This field is required."})
        return None
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except (TypeError, ValueError) as exc:
        raise ValidationError({field: "Enter a valid UUID."}) from exc


def _payload(value):
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise ValidationError({"payload": "Use an object of update details."})
    encoded = json.dumps(value, default=str)
    if len(encoded) > PAYLOAD_LIMIT:
        raise ValidationError({"payload": "Keep update details under 2 KB."})
    return json.loads(encoded)


def publish(user_id):
    if not settings.REDIS_URL:
        return

    def send():
        try:
            _broker(settings.REDIS_URL).publish(
                f"goa:user:{user_id}", '{"type":"notification"}'
            )
        except (RedisError, ValueError):
            logging.getLogger(__name__).warning(
                "Notification refresh deferred to inbox sync"
            )

    transaction.on_commit(send, robust=True)


def record(
    *,
    recipient_user_id,
    kind,
    dedupe_key,
    actor_user_id=None,
    subject_id=None,
    payload=None,
):
    recipient = _uuid(recipient_user_id, "recipient_user_id", required=True)
    actor = _uuid(actor_user_id, "actor_user_id")
    subject = _uuid(subject_id, "subject_id")
    if not isinstance(kind, str) or not KIND.fullmatch(kind):
        raise ValidationError({"kind": "Use an uppercase notification kind."})
    if not isinstance(dedupe_key, str) or not DEDUPE.fullmatch(dedupe_key):
        raise ValidationError({"dedupe_key": "Use a stable retry key."})
    details = _payload(payload)
    if actor is not None and actor == recipient:
        return None, False
    item, created = Notification.objects.get_or_create(
        recipient_user_id=recipient,
        dedupe_key=dedupe_key,
        defaults={
            "actor_user_id": actor,
            "kind": kind,
            "subject_id": subject,
            "payload": details,
        },
    )
    if created:
        publish(recipient)
    return item, created


def inbox(user_id, *, before=None, limit=PAGE_SIZE):
    records = Notification.objects.filter(recipient_user_id=user_id)
    unread = records.filter(read_at__isnull=True).count()
    if before is not None:
        cursor = records.filter(pk=before).first()
        if cursor is None:
            raise NotFound("Notification cursor not found.")
        records = records.filter(
            Q(created_at__lt=cursor.created_at)
            | Q(created_at=cursor.created_at, id__lt=cursor.pk)
        )
    items = list(records.order_by("-created_at", "-id")[:limit])
    return unread, items


def mark_read(user_id, notification_id):
    item = Notification.objects.filter(
        pk=notification_id, recipient_user_id=user_id
    ).first()
    if item is None:
        raise NotFound("Notification not found.")
    if item.read_at is None:
        item.read_at = timezone.now()
        item.save(update_fields=["read_at"])
    return item


def mark_all_read(user_id):
    return Notification.objects.filter(
        recipient_user_id=user_id, read_at__isnull=True
    ).update(read_at=timezone.now())
