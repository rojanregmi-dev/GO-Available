"""One authenticated socket per browser tab. Redis transports IDs, not chat bodies."""

import asyncio
import json
import time
from contextlib import suppress
from types import SimpleNamespace
from uuid import UUID, uuid4

from asgiref.sync import sync_to_async
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings
from redis.asyncio import Redis
from redis.exceptions import RedisError
from rest_framework.exceptions import APIException

from api.conversations.service import conversation_for
from api.dependencies import get_caller
from api.views.conversations import MessageResponse


@sync_to_async(thread_sensitive=False)
def authenticate(token):
    return get_caller(SimpleNamespace(headers={"Authorization": f"Bearer {token}"}))


@database_sync_to_async
def load_message(caller, event):
    # A notification already in flight must not grant access after a guest leaves.
    thread = conversation_for(caller, UUID(event["conversation_id"]))
    row = thread.message_set.filter(id=event["message_id"]).first()
    return MessageResponse(row).data if row else None


class LiveInbox(AsyncWebsocketConsumer):
    async def connect(self):
        origin = (
            dict(self.scope["headers"]).get(b"origin", b"").decode("ascii", "ignore")
        )
        if not origin or origin not in settings.WS_ORIGINS or not settings.REDIS_URL:
            await self.close(code=4403)
            return
        await self.accept()
        self.deadline = asyncio.get_running_loop().call_later(8, self.expire)
        self.task = None
        self.redis = None
        self.session = uuid4().hex

    def expire(self):
        asyncio.create_task(self.close(code=4401))

    async def receive(self, text_data=None, bytes_data=None):
        try:
            if not text_data or len(text_data) > 16384:
                raise ValueError
            data = json.loads(text_data)
            if not isinstance(data, dict):
                raise ValueError
            if not self.redis:
                token = data.get("token")
                if (
                    not isinstance(token, str)
                    or not token
                    or any(c.isspace() for c in token)
                ):
                    raise ValueError
                self.caller = await authenticate(token)
                self.key = f"goa:online:{self.caller.user_id}"
                self.redis = Redis.from_url(
                    settings.REDIS_URL, socket_connect_timeout=1
                )
                self.subscription = self.redis.pubsub()
                await self.subscription.subscribe(f"goa:user:{self.caller.user_id}")
                self.task = asyncio.create_task(self.listen())
                self.validated = time.monotonic()
                reply = "ready"
            elif data.get("type") == "ping":
                if time.monotonic() - self.validated >= 40:
                    caller = await authenticate(self.caller.authorization.split()[1])
                    if caller.user_id != self.caller.user_id:
                        raise ValueError
                    self.validated = time.monotonic()
                reply = "pong"
            else:
                raise ValueError
            async with self.redis.pipeline() as pipe:
                now = time.time()
                pipe.zremrangebyscore(self.key, "-inf", now)
                pipe.zadd(self.key, {self.session: now + 55})
                pipe.expire(self.key, 60)
                await asyncio.wait_for(pipe.execute(), 2)
            self.deadline.cancel()
            self.deadline = asyncio.get_running_loop().call_later(55, self.expire)
            await self.send(json.dumps({"type": reply}))
        except (ValueError, APIException):
            await self.close(code=4401)
        except (RedisError, OSError, asyncio.TimeoutError):
            await self.close(code=1013)

    async def listen(self):
        try:
            async for item in self.subscription.listen():
                if item["type"] != "message":
                    continue
                event = json.loads(item["data"])
                if event["type"] == "message":
                    # A connected tab can outlive its bearer token.
                    try:
                        caller = await authenticate(
                            self.caller.authorization.split()[1]
                        )
                        if caller.user_id != self.caller.user_id:
                            raise ValueError
                    except (ValueError, APIException):
                        await self.close(code=4401)
                        return
                    try:
                        event["message"] = await load_message(self.caller, event)
                    except APIException:
                        continue
                await self.send(json.dumps(event))
        except (RedisError, ValueError, OSError):
            await self.close(code=1013)

    async def disconnect(self, code):
        if not hasattr(self, "deadline"):
            return
        self.deadline.cancel()
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
        if self.redis:
            with suppress(RedisError, OSError, asyncio.TimeoutError):
                await asyncio.wait_for(self.redis.zrem(self.key, self.session), 2)
            await self.subscription.aclose()
            await self.redis.aclose()
