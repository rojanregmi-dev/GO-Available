import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import jwt
import urllib3
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.test import SimpleTestCase, override_settings
from redis.exceptions import ConnectionError
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APIClient

from goa_runtime.http import DependencyUnavailable, circuit, get_json
from goa_runtime.identity import get_caller
from goa_runtime.limits import retry_after


class RuntimeTests(SimpleTestCase):
    def setUp(self):
        self.subject = uuid4()
        self.key = ec.generate_private_key(ec.SECP256R1())
        jwks = self.enterContext(patch("goa_runtime.identity.keys"))
        jwks.return_value.get_signing_key_from_jwt.return_value.key = (
            self.key.public_key()
        )
        self.account = self.enterContext(
            patch(
                "goa_runtime.identity.get_json", return_value={"user_id": str(uuid4())}
            )
        )
        self.client = APIClient()

    def bearer(self, **extra):
        claims = {
            "iss": settings.SUPABASE_JWT_ISSUER,
            "aud": settings.SUPABASE_JWT_AUDIENCE,
            "sub": str(self.subject),
            "exp": int(time.time()) + 180,
            **extra,
        }
        return "Bearer " + jwt.encode(
            claims, self.key, algorithm="ES256", headers={"kid": "test"}
        )

    def test_invalid_tokens_rejected_before_account_lookup(self):
        for extra in (
            {"exp": 1},
            {"iss": "https://invalid.example"},
            {"aud": "other"},
            {"sub": "bad"},
        ):
            result = self.client.get(
                "/api/v1/messaging/inbox", HTTP_AUTHORIZATION=self.bearer(**extra)
            )
            self.assertEqual(result.status_code, 401)
        self.account.assert_not_called()
        oversized = self.client.get(
            "/api/v1/messaging/inbox",
            HTTP_AUTHORIZATION="Bearer " + ("a" * 16385),
        )
        self.assertEqual(oversized.status_code, 401)
        self.account.assert_not_called()

    def test_cached_mapping_uses_current_token_and_checks_expiry(self):
        def resolve(authorization):
            return get_caller(SimpleNamespace(headers={"Authorization": authorization}))

        first = resolve(self.bearer())
        renewed = self.bearer(jti=str(uuid4()))
        second = resolve(renewed)
        self.assertEqual(second.user_id, first.user_id)
        self.assertEqual(second.authorization, renewed)
        self.account.assert_called_once()

        with self.assertRaises(AuthenticationFailed):
            resolve(self.bearer(exp=1))

    @override_settings(USER_WRITE_PER_MINUTE=1)
    def test_new_token_does_not_reset_budget_across_write_routes(self):
        first = self.client.post(
            "/api/v1/messaging/conversations",
            {},
            format="json",
            HTTP_AUTHORIZATION=self.bearer(),
        )
        self.assertEqual(first.status_code, 400)
        next_request = self.client.post(
            f"/api/v1/messaging/conversations/{uuid4()}/receipts",
            {},
            format="json",
            HTTP_AUTHORIZATION=self.bearer(),
        )
        self.assertEqual(next_request.status_code, 429)
        self.assertGreater(int(next_request["Retry-After"]), 0)

    def test_trace_id_crosses_service_boundary_without_leaking_between_requests(self):
        from goa_runtime.observability import trace_headers

        trace = uuid4().hex
        with patch(
            "goa_runtime.http.read", return_value=(200, {"user_id": str(uuid4())})
        ) as read:
            with patch("goa_runtime.identity.get_json", side_effect=get_json):
                response = self.client.post(
                    "/api/v1/messaging/conversations",
                    {},
                    format="json",
                    HTTP_AUTHORIZATION=self.bearer(),
                    HTTP_X_REQUEST_ID=trace,
                )
        self.assertEqual(response["X-Request-ID"], trace)
        self.assertEqual(read.call_args.args[2]["X-Request-ID"], trace)
        self.assertEqual(len(read.call_args.args[2]["X-Parent-Span"]), 16)
        self.assertEqual(trace_headers(), {})
        bad = self.client.get("/api/v1/health", HTTP_X_REQUEST_ID="untrusted")
        self.assertRegex(bad["X-Request-ID"], "^[a-f0-9]{32}$")

    def test_concurrent_limit_is_atomic(self):
        with ThreadPoolExecutor(max_workers=8) as workers:
            waits = list(
                workers.map(lambda _: retry_after("race", self.subject, 4), range(20))
            )
        self.assertEqual(waits.count(0), 4)

    @override_settings(HTTP_IP_PER_MINUTE=1)
    def test_untrusted_forwarded_header_cannot_reset_ip_limit(self):
        with self.settings(RATE_LIMIT_NAMESPACE=uuid4().hex):
            url = "/api/v1/messaging/inbox"
            self.assertEqual(
                self.client.get(url, HTTP_X_FORWARDED_FOR="192.0.2.1").status_code, 401
            )
            self.assertEqual(
                self.client.get(url, HTTP_X_FORWARDED_FOR="192.0.2.2").status_code, 429
            )

    def test_redis_outage_is_retryable_and_probe_is_unthrottled(self):
        with patch("goa_runtime.limits.store", side_effect=ConnectionError()):
            result = self.client.get("/api/v1/messaging/inbox")
            self.assertEqual(result.status_code, 503)
            self.assertIn("Retry-After", result)
            ready = self.client.get("/api/v1/ready")
            self.assertEqual(ready.status_code, 503)
            self.assertEqual(ready.json()["rate_limits"], "unavailable")
            probe = self.client.get("/api/v1/health")
            self.assertEqual(probe.status_code, 200)
            self.assertEqual(probe["X-Frame-Options"], "DENY")
            self.assertEqual(probe["X-Content-Type-Options"], "nosniff")
            self.assertEqual(probe["Cache-Control"], "no-store")
            self.assertEqual(
                probe["Permissions-Policy"],
                "camera=(), microphone=(), geolocation=()",
            )


class DependencyTests(SimpleTestCase):
    def setUp(self):
        circuit.cache_clear()
        self.addCleanup(circuit.cache_clear)
        self.request = self.enterContext(patch("goa_runtime.http.pool.request"))

    def fetch(self):
        return get_json(
            "https://account.example.test", "/me", "Bearer example", "Account"
        )

    def test_read_timeout_retries_once(self):
        ok = Mock(status=200)
        ok.read.return_value = b'{"ok":true}'
        self.request.side_effect = [
            urllib3.exceptions.ReadTimeoutError(None, "/", "slow"),
            ok,
        ]
        self.assertEqual(self.fetch(), {"ok": True})
        self.assertEqual(self.request.call_count, 2)

    def test_transient_get_retries_once_and_redirects_are_rejected(self):
        ok = Mock(status=200)
        ok.read.return_value = b'{"ok":true}'
        self.request.side_effect = [Mock(status=503), ok, Mock(status=302)]
        self.assertEqual(self.fetch(), {"ok": True})
        with self.assertRaises(DependencyUnavailable):
            self.fetch()
        self.assertEqual(self.request.call_count, 3)
        self.assertFalse(self.request.call_args.kwargs["redirect"])

    def test_circuit_opens_and_recovers(self):
        with patch("goa_runtime.http.time.monotonic", return_value=100) as clock:
            self.request.side_effect = OSError("offline")
            for _ in range(4):
                with self.assertRaises(DependencyUnavailable):
                    self.fetch()
            self.assertEqual(self.request.call_count, 3)
            clock.return_value = 106
            self.request.side_effect = None
            self.request.return_value.status = 200
            self.request.return_value.read.return_value = b"{}"
            self.assertEqual(self.fetch(), {})
            self.assertEqual(self.fetch(), {})


class GoldenSignalTests(SimpleTestCase):
    def setUp(self):
        from goa_runtime import observability

        observability._inflight = 0
        self.client = APIClient()

    def test_user_traffic_is_shed_when_the_process_cap_is_zero(self):
        with patch.dict("os.environ", {"GOA_MAX_INFLIGHT": "0"}):
            busy = self.client.get("/api/v1/messaging/inbox")
            health = self.client.get("/api/v1/health")
        self.assertEqual(busy.status_code, 503)
        self.assertEqual(busy["Retry-After"], "1")
        self.assertEqual(health.status_code, 200)

    def test_probe_traffic_does_not_count_against_the_user_cap(self):
        with patch.dict("os.environ", {"GOA_MAX_INFLIGHT": "1"}):
            self.assertEqual(self.client.get("/api/v1/health").status_code, 200)
            inbox = self.client.get("/api/v1/messaging/inbox")
        self.assertEqual(inbox.status_code, 401)
