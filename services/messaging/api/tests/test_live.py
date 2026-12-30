import time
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
        caller = Caller(user, "Bearer test", uuid4(), int(time.time()) + 120)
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

    @skipUnless(TEST_REDIS, "Set GOA_TEST_REDIS_URL to test live delivery")
    async def test_refresh_changes_token_without_authenticating_each_event(self):
        user, subject = uuid4(), uuid4()
        until = int(time.time()) + 100
        old = Caller(user, "Bearer first", subject, until)
        fresh = Caller(user, "Bearer second", subject, until + 60)
        other = Caller(user, "Bearer other", uuid4(), until + 60)
        client = socket()
        async with Redis.from_url(TEST_REDIS) as broker:
            with patch(
                "api.consumer.authenticate",
                new=AsyncMock(side_effect=[old, fresh, other]),
            ) as auth, patch(
                "api.consumer.load_message", new=AsyncMock(return_value={"body": "Hi"})
            ) as load:
                await client.send_input({"type": "websocket.connect"})
                await client.receive_output()
                await send(client, token="first")
                self.assertIn("ready", (await client.receive_output())["text"])
                await send(client, type="refresh", token="second")
                self.assertIn("refreshed", (await client.receive_output())["text"])
                for _ in range(3):
                    await broker.publish(f"goa:user:{user}", '{"type":"message"}')
                    self.assertIn("Hi", (await client.receive_output())["text"])
                self.assertEqual(auth.await_count, 2)
                self.assertEqual(load.await_count, 3)
                self.assertEqual(load.await_args.args[0], fresh)
                await send(client, type="refresh", token="other")
                self.assertEqual((await client.receive_output())["code"], 4401)
                await disconnect(client)

    @skipUnless(TEST_REDIS, "Set GOA_TEST_REDIS_URL to test token expiry")
    async def test_expiry_closes_socket_even_without_incoming_events(self):
        client = socket()
        await client.send_input({"type": "websocket.connect"})
        await client.receive_output()
        caller = Caller(uuid4(), "Bearer test", uuid4(), time.time() + 0.4)
        with patch("api.consumer.authenticate", new=AsyncMock(return_value=caller)):
            await send(client, token="test")
            self.assertIn("ready", (await client.receive_output())["text"])
            self.assertEqual((await client.receive_output(timeout=2))["code"], 4401)
            await disconnect(client)

    @override_settings(WS_FRAMES_PER_MINUTE=1)
    @skipUnless(TEST_REDIS, "Set GOA_TEST_REDIS_URL to test socket budgets")
    async def test_two_tabs_share_a_frame_budget(self):
        caller = Caller(uuid4(), "Bearer test", uuid4(), int(time.time()) + 120)
        tabs = [socket(), socket()]
        with patch("api.consumer.authenticate", new=AsyncMock(return_value=caller)):
            for client in tabs:
                await client.send_input({"type": "websocket.connect"})
                await client.receive_output()
                await send(client, token="test")
                self.assertIn("ready", (await client.receive_output())["text"])
            await send(tabs[0], type="ping")
            self.assertIn("pong", (await tabs[0].receive_output())["text"])
            await send(tabs[1], type="ping")
            self.assertEqual((await tabs[1].receive_output())["code"], 4429)
            for client in tabs:
                await disconnect(client)
