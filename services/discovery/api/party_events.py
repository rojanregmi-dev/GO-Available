"""Invalidate private inboxes after a committed change. Redis carries no roster."""

import logging
from functools import lru_cache

from django.conf import settings
from django.db import transaction
from redis import Redis, RedisError


@lru_cache(maxsize=1)
def _broker(url):
    return Redis.from_url(url, socket_connect_timeout=0.4, socket_timeout=0.4)


def notify_party(listing, *extra):
    if not settings.REDIS_URL:
        return
    users = {
        listing.user_id,
        *extra,
        *listing.join_requests.values_list("user_id", flat=True),
    }

    def publish():
        try:
            with _broker(settings.REDIS_URL).pipeline(transaction=False) as pipe:
                for user in users:
                    pipe.publish(f"goa:user:{user}", '{"type":"party"}')
                pipe.execute()
        except (RedisError, ValueError):
            logging.getLogger(__name__).warning("Party refresh deferred to inbox sync")

    transaction.on_commit(publish, robust=True)
