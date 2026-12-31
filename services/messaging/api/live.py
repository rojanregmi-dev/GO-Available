"""Best-effort wakeups only. Message bodies and acknowledgments live in PostgreSQL."""

import json
import logging
from functools import lru_cache
from time import time

from django.utils import timezone
from api.models import WakeupRetry
from django.conf import settings
from django.db import transaction
from redis import Redis, RedisError


@lru_cache(maxsize=1)
def broker(url):
    return Redis.from_url(url, socket_connect_timeout=0.4, socket_timeout=0.4)


def publish_event(recipients, event):
    payload = json.dumps(event, default=str)
    with broker(settings.REDIS_URL).pipeline(transaction=False) as pipe:
        for user in recipients:
            pipe.publish(f"goa:user:{user}", payload)
        pipe.execute()


def notify(users, **event):
    if not settings.REDIS_URL:
        return
    recipients = set(users)

    def publish():
        try:
            publish_event(recipients, event)
        except (RedisError, ValueError):
            WakeupRetry.objects.create(
                recipients=list(map(str, recipients)),
                event=json.loads(json.dumps(event, default=str)),
                due=timezone.now(),
            )
            logging.getLogger(__name__).warning("Live update deferred to inbox sync")

    transaction.on_commit(publish, robust=True)


def online_members(users):
    if not settings.REDIS_URL:
        return None
    try:
        with broker(settings.REDIS_URL).pipeline(transaction=False) as pipe:
            now = time()
            for user in users:
                pipe.zcount(f"goa:online:{user}", now, "+inf")
            return [user for user, count in zip(users, pipe.execute()) if count]
    except (RedisError, ValueError):
        return None
