"""Best-effort notification writes. A Social outage must not undo the original action."""

import json
import logging

import urllib3
from django.conf import settings
from django.db import transaction

from .observability import trace_headers

logger = logging.getLogger(__name__)
pool = urllib3.PoolManager(
    num_pools=4, maxsize=8, block=True, cert_reqs="CERT_REQUIRED"
)


def emit_notification(
    *,
    recipient_user_id,
    kind,
    dedupe_key,
    actor_user_id=None,
    subject_id=None,
    payload=None,
):
    origin = getattr(settings, "SOCIAL_SERVICE_URL", "")
    key = getattr(settings, "NOTIFICATION_INGEST_KEY", "")
    if not origin or not key:
        return

    body = {
        "recipient_user_id": str(recipient_user_id),
        "kind": kind,
        "dedupe_key": dedupe_key,
        "payload": payload or {},
    }
    if actor_user_id is not None:
        body["actor_user_id"] = str(actor_user_id)
    if subject_id is not None:
        body["subject_id"] = str(subject_id)

    def send():
        try:
            response = pool.request(
                "POST",
                origin + "/api/v1/social/notifications/ingest",
                body=json.dumps(body).encode(),
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "X-Notification-Key": key,
                    **trace_headers(),
                },
                redirect=False,
                retries=False,
                timeout=urllib3.Timeout(connect=0.4, read=1, total=1.4),
                pool_timeout=0.25,
            )
            if response.status not in (200, 201):
                logger.warning("Notification ingest deferred")
        except (urllib3.exceptions.HTTPError, OSError, ValueError):
            logger.warning("Notification ingest deferred")

    transaction.on_commit(send, robust=True)
