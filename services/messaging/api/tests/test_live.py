import json
import os
from unittest import skipUnless
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from asgiref.testing import ApplicationCommunicator
from django.test import SimpleTestCase, override_settings
from redis.asyncio import Redis

from api.dependencies import Caller
from config.asgi import application

ORIGIN = "https://web.example.test"
TEST_REDIS = os.getenv("GOA_TEST_REDIS_URL")


def socket(origin=ORIGIN):
    return ApplicationCommunicator(
        application,
        {
            "type": "websocket",
            "path": "/api/v1/messaging/live",
            "headers": [(b"origin", origin.encode())],
        },
    )


async def send(client, **payload):
    await client.send_input({"type": "websocket.receive", "text": json.dumps(payload)})


async def disconnect(client):
    await client.send_input({"type": "websocket.disconnect", "code": 1000})
    await client.wait()


@override_settings(WS_ORIGINS=[ORIGIN], REDIS_URL=TEST_REDIS or "redis://invalid")
class SocketTests(SimpleTestCase):
    async def test_origin_and_first_frame_required(self):
        foreign = socket("https://other.example.test")
        await foreign.send_input({"type": "websocket.connect"})
        self.assertEqual((await foreign.receive_output())["code"], 4403)
        await disconnect(foreign)

        client = socket()
        await client.send_input({"type": "websocket.connect"})
        self.assertEqual((await client.receive_output())["type"], "websocket.accept")
        await send(client, type="ping")
        self.assertEqual((await client.receive_output())["code"], 4401)
        await disconnect(client)

    @skipUnless(TEST_REDIS, "Set GOA_TEST_REDIS_URL to test live delivery")
    async def test_private_events_and_independent_tab_lifetimes(self):
        user = uuid4()
        key = f"goa:online:{user}"
        caller = Caller(user, "Bearer test")
        tabs = [socket(), socket()]
        async with Redis.from_url(TEST_REDIS) as broker:
            with patch("api.consumer.authenticate", new=AsyncMock(return_value=caller)):
                for client in tabs:
                    await client.send_input({"type": "websocket.connect"})
                    await client.receive_output()
                    await send(client, token="test")
                    self.assertIn("ready", (await client.receive_output())["text"])
                self.assertEqual(await broker.zcard(key), 2)
                await disconnect(tabs[0])
                self.assertEqual(await broker.zcard(key), 1)
                await broker.publish(f"goa:user:{uuid4()}", '{"type":"other"}')
                await broker.publish(f"goa:user:{user}", '{"type":"party"}')
                self.assertEqual(
                    json.loads((await tabs[1].receive_output())["text"]),
                    {"type": "party"},
                )
                await send(tabs[1], type="ping")
                self.assertIn("pong", (await tabs[1].receive_output())["text"])
                await disconnect(tabs[1])
                self.assertFalse(await broker.exists(key))
