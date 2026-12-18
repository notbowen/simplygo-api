"""Tests for simplygo.transport, request headers, auth, MFA, and 401 token refresh."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
import urllib.error
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest import mock

from simplygo.client import SimplyGoClient
from simplygo.config import (
    DEFAULT_APP_TYPE,
    DEFAULT_APP_VERSION,
    DEFAULT_DEVICE_MODEL,
    DEFAULT_OS_VERSION,
    SimplyGoConfig,
    TokenSession,
    load_session,
    save_session,
)
from simplygo.exceptions import (
    SimplyGoAuthError,
    SimplyGoTransportError,
    SimplyGoTwoFactorRequiredError,
)
from simplygo.models import UserProfile
from simplygo.transport import HttpResponse, UrllibTransport


@dataclass
class RecordedRequest:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes | None
    timeout: float

    def json_body(self) -> dict[str, Any]:
        assert self.body is not None
        return json.loads(self.body.decode("utf-8"))


class StubTransport:
    """In-memory HttpTransport stub for black-box client tests."""

    def __init__(
        self,
        responses: list[HttpResponse | Callable[[RecordedRequest], HttpResponse]] | None = None,
    ) -> None:
        self._queue: list[HttpResponse | Callable[[RecordedRequest], HttpResponse]] = list(
            responses or []
        )
        self.requests: list[RecordedRequest] = []

    def add_json(
        self,
        status_code: int,
        payload: Any,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload).encode("utf-8")
        self._queue.append(
            HttpResponse(
                status_code=status_code,
                headers=headers or {"Content-Type": "application/json"},
                body=body,
            )
        )

    def request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None = None,
        timeout: float = 30.0,
    ) -> HttpResponse:
        recorded = RecordedRequest(
            method=method,
            url=url,
            headers=dict(headers),
            body=body,
            timeout=timeout,
        )
        self.requests.append(recorded)
        if not self._queue:
            raise AssertionError(f"Unexpected HTTP request: {method} {url}")
        next_item = self._queue.pop(0)
        if callable(next_item):
            return next_item(recorded)
        return next_item


def _envelope(data: Any = None, code: str = "200", message: str = "Success") -> dict[str, Any]:
    return {"code": code, "message": message, "data": data}


def _user_payload(
    *,
    access_token: str = "atk-123",
    client_id: str = "cid-123",
    refresh_token: str = "rtk-123",
    tfa: bool = False,
    is_ezl3_user: bool = True,
) -> dict[str, Any]:
    return {
        "client_id": client_id,
        "access_token": access_token,
        "refresh_token": refresh_token,
        "email": "user@example.com",
        "mobile_number": "91234567",
        "first_name": "Alice",
        "last_name": "Tan",
        "tfa": tfa,
        "is_ezl3_user": is_ezl3_user,
    }


class TestUrllibTransport(unittest.TestCase):
    def test_200_response(self) -> None:
        fake_resp = mock.MagicMock()
        fake_resp.status = 200
        fake_resp.getcode.return_value = 200
        fake_resp.headers.items.return_value = [("Content-Type", "application/json")]
        fake_resp.read.return_value = b'{"ok": true}'
        cm = mock.MagicMock()
        cm.__enter__.return_value = fake_resp
        cm.__exit__.return_value = False

        transport = UrllibTransport()
        with mock.patch("urllib.request.urlopen", return_value=cm) as mock_open:
            resp = transport.request(
                "POST",
                "https://simplygobff.ezlink.com.sg/v2/users/login",
                {"Content-Type": "application/json"},
                b'{"a": 1}',
                timeout=12.5,
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.body, b'{"ok": true}')
        req_obj = mock_open.call_args[0][0]
        self.assertEqual(req_obj.get_method(), "POST")
        self.assertEqual(mock_open.call_args[1]["timeout"], 12.5)

    def test_http_error_returns_http_response(self) -> None:
        err_body = b'{"code": "E412", "message": "OTP required"}'
        http_err = urllib.error.HTTPError(
            url="https://simplygobff.ezlink.com.sg/v2/users/login",
            code=401,
            msg="Unauthorized",
            hdrs={"Content-Type": "application/json"},  # type: ignore[arg-type]
            fp=io.BytesIO(err_body),
        )
        transport = UrllibTransport()
        with mock.patch("urllib.request.urlopen", side_effect=http_err):
            resp = transport.request(
                "GET",
                "https://simplygobff.ezlink.com.sg/v1/users/profile",
                {},
            )

        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.body, err_body)

    def test_url_error_and_timeout_raise_transport_error(self) -> None:
        transport = UrllibTransport()
        with mock.patch(
            "urllib.request.urlopen", side_effect=urllib.error.URLError("DNS failure")
        ):
            with self.assertRaises(SimplyGoTransportError):
                transport.request("GET", "https://simplygobff.ezlink.com.sg/v1/users/profile", {})

        with mock.patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")):
            with self.assertRaises(SimplyGoTransportError):
                transport.request("GET", "https://simplygobff.ezlink.com.sg/v1/users/profile", {})


class TestHeadersAndSerialization(unittest.TestCase):
    def test_exact_headers_on_get_and_post_when_unauthenticated_and_authenticated(self) -> None:
        transport = StubTransport()
        transport.add_json(
            200,
            _envelope(
                {
                    "ezl_tl_merged": True,
                    "force_update": False,
                    "normal_update": False,
                    "latest_version": "9.33.2",
                    "update_desc": "",
                }
            ),
        )
        transport.add_json(200, _envelope(_user_payload()))
        transport.add_json(200, _envelope(_user_payload()))

        cfg = SimplyGoConfig(
            mobile_or_email="91234567",
            password="pw",
            device_id="dev-abc",
            device_name="Custom Phone",
            device_model="Custom Model",
            os_version="Android 15 ( API 35)",
        )
        client = SimplyGoClient(cfg, transport=transport)

        # Unauthenticated GET
        client.get_app_status()
        get_headers = transport.requests[0].headers
        self.assertEqual(get_headers["X-AUTH-TOKEN"], "")
        self.assertEqual(get_headers["X-CLIENT-ID"], "")
        self.assertEqual(get_headers["Content-Type"], "application/json")
        self.assertEqual(get_headers["Accept"], "application/json,image/*")
        self.assertEqual(get_headers["X-APP-TYPE"], DEFAULT_APP_TYPE)
        self.assertEqual(get_headers["X-APP-VERSION"], DEFAULT_APP_VERSION)
        self.assertEqual(get_headers["X-DEVICE-MODEL"], "Custom Model")
        self.assertEqual(get_headers["X-OS-VERSION"], "Android 15 ( API 35)")

        # Unauthenticated POST (login)
        client.login()
        post_headers = transport.requests[1].headers
        self.assertEqual(post_headers["X-AUTH-TOKEN"], "")
        self.assertEqual(post_headers["X-CLIENT-ID"], "")
        self.assertEqual(post_headers["Content-Type"], "application/json")
        self.assertEqual(post_headers["Accept"], "application/json,image/*")
        self.assertEqual(post_headers["X-APP-TYPE"], "ANDROID")
        self.assertEqual(post_headers["X-APP-VERSION"], "9.33.2")

        # Authenticated GET
        client.get_profile()
        auth_headers = transport.requests[2].headers
        self.assertEqual(auth_headers["X-AUTH-TOKEN"], "atk-123")
        self.assertEqual(auth_headers["X-CLIENT-ID"], "cid-123")

    def test_default_device_headers_and_build_headers(self) -> None:
        client = SimplyGoClient(SimplyGoConfig(), transport=StubTransport())
        headers = client.build_headers({"X-EXTRA": "1"})
        self.assertEqual(headers["X-AUTH-TOKEN"], "")
        self.assertEqual(headers["X-CLIENT-ID"], "")
        self.assertEqual(headers["X-DEVICE-MODEL"], DEFAULT_DEVICE_MODEL)
        self.assertEqual(headers["X-OS-VERSION"], DEFAULT_OS_VERSION)
        self.assertEqual(headers["X-EXTRA"], "1")


class TestLoginAndOtpFlows(unittest.TestCase):
    def test_login_success_saves_token_store_and_omits_none_pin_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "session.json"
            transport = StubTransport()
            transport.add_json(200, _envelope(_user_payload()))

            cfg = SimplyGoConfig(
                mobile_or_email="91234567",
                password="secret",
                device_id="dev-1",
                device_name="Pixel 7",
                token_store_path=store_path,
            )
            client = SimplyGoClient(cfg, transport=transport)
            profile = client.login()

            self.assertIsInstance(profile, UserProfile)
            self.assertEqual(profile.client_id, "cid-123")
            self.assertTrue(client.session.is_authenticated)
            self.assertEqual(client.session.access_token, "atk-123")

            sent_body = transport.requests[0].json_body()
            self.assertEqual(
                sent_body,
                {
                    "mobile_or_email": "91234567",
                    "password": "secret",
                    "device_id": "dev-1",
                    "device_name": "Pixel 7",
                },
            )
            self.assertNotIn("pin_code", sent_body)

            persisted = load_session(store_path)
            self.assertEqual(persisted, client.session)

    def test_login_with_pin_code_includes_pin_code(self) -> None:
        transport = StubTransport()
        transport.add_json(200, _envelope(_user_payload()))
        cfg = SimplyGoConfig(mobile_or_email="91234567", password="secret")
        client = SimplyGoClient(cfg, transport=transport)

        client.login(pin_code="123456")
        sent_body = transport.requests[0].json_body()
        self.assertEqual(sent_body["pin_code"], "123456")

    def test_login_mfa_error_codes_and_200_flags_leave_session_unauthenticated(self) -> None:
        cases = [
            (
                "E412",
                400,
                {"code": "E412", "message": "New device OTP required", "data": "temp-cid-412"},
                "E412",
                "temp-cid-412",
            ),
            (
                "E451",
                400,
                {"code": "E451", "message": "2FA required", "data": "temp-cid-451"},
                "E451",
                "temp-cid-451",
            ),
            (
                "200_tfa_true",
                200,
                _envelope(_user_payload(tfa=True, is_ezl3_user=True)),
                "TFA",
                "cid-123",
            ),
            (
                "200_not_ezl3",
                200,
                _envelope(_user_payload(tfa=False, is_ezl3_user=False)),
                "TFA",
                "cid-123",
            ),
        ]
        for label, status, payload, expected_challenge, expected_temp_cid in cases:
            with self.subTest(case=label):
                with tempfile.TemporaryDirectory() as tmpdir:
                    store_path = Path(tmpdir) / "session.json"
                    transport = StubTransport()
                    transport.add_json(status, payload)
                    cfg = SimplyGoConfig(
                        mobile_or_email="91234567",
                        password="secret",
                        token_store_path=store_path,
                    )
                    client = SimplyGoClient(cfg, transport=transport)

                    with self.assertRaises(SimplyGoTwoFactorRequiredError) as ctx:
                        client.login()

                    exc = ctx.exception
                    self.assertEqual(exc.challenge_code, expected_challenge)
                    self.assertEqual(exc.temp_client_id, expected_temp_cid)
                    self.assertFalse(client.session.is_authenticated)
                    self.assertEqual(client.session, TokenSession())
                    self.assertFalse(store_path.exists())
                    if status == 200:
                        self.assertIsNotNone(exc.user)

    def test_send_mobile_and_email_otp_handle_null_data(self) -> None:
        transport = StubTransport()
        transport.add_json(200, _envelope(None))
        transport.add_json(200, _envelope(None))

        client = SimplyGoClient(SimplyGoConfig(), transport=transport)
        client.send_mobile_otp("91234567")
        client.send_email_otp("user@example.com")

        self.assertEqual(
            transport.requests[0].url,
            "https://simplygobff.ezlink.com.sg/v1/mobile-otp",
        )
        self.assertEqual(transport.requests[0].json_body(), {"mobile": "91234567"})

        self.assertEqual(
            transport.requests[1].url,
            "https://simplygobff.ezlink.com.sg/v1/email-otp",
        )
        self.assertEqual(
            transport.requests[1].json_body(),
            {"email": "user@example.com", "check_availability": False},
        )


class TestAutomaticRefreshAndSessionLifecycle(unittest.TestCase):
    def test_401_triggers_refresh_persists_session_and_retries_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "session.json"
            transport = StubTransport()
            # 1. Original GET returns 401
            transport.add_json(401, {"code": "401", "message": "Expired"})
            # 2. Refresh token succeeds
            transport.add_json(200, _envelope({"access_token": "atk-new"}))
            # 3. Retried GET succeeds
            transport.add_json(200, _envelope(_user_payload(access_token="atk-new")))

            cfg = SimplyGoConfig(
                access_token="atk-old",
                client_id="cid-1",
                refresh_token="rtk-1",
                token_store_path=store_path,
            )
            client = SimplyGoClient(cfg, transport=transport)
            profile = client.get_profile()

            self.assertEqual(profile.client_id, "cid-123")
            self.assertEqual(len(transport.requests), 3)
            self.assertEqual(transport.requests[0].headers["X-AUTH-TOKEN"], "atk-old")
            self.assertEqual(
                transport.requests[1].url,
                "https://simplygobff.ezlink.com.sg/v1/user/refresh_token",
            )
            self.assertEqual(
                transport.requests[1].json_body(),
                {
                    "access_token": "atk-old",
                    "client_id": "cid-1",
                    "refresh_token": "rtk-1",
                },
            )
            self.assertEqual(transport.requests[2].headers["X-AUTH-TOKEN"], "atk-new")
            self.assertEqual(client.session.access_token, "atk-new")
            self.assertEqual(load_session(store_path).access_token, "atk-new")

    def test_401_after_retry_does_not_loop(self) -> None:
        transport = StubTransport()
        transport.add_json(401, {"code": "401", "message": "Expired"})
        transport.add_json(200, _envelope({"access_token": "atk-new"}))
        transport.add_json(401, {"code": "401", "message": "Still unauthorized"})

        cfg = SimplyGoConfig(
            access_token="atk-old",
            client_id="cid-1",
            refresh_token="rtk-1",
        )
        client = SimplyGoClient(cfg, transport=transport)

        with self.assertRaises(SimplyGoAuthError):
            client.get_profile()
        self.assertEqual(len(transport.requests), 3)

    def test_refresh_failure_modes_raise_auth_error_without_loop(self) -> None:
        failure_payloads = [
            ("non_200", HttpResponse(status_code=401, headers={}, body=b'{"message":"bad"}')),
            ("invalid_json", HttpResponse(status_code=200, headers={}, body=b"not-json")),
            (
                "empty_access_token",
                HttpResponse(
                    status_code=200,
                    headers={},
                    body=json.dumps(_envelope({"access_token": ""})).encode("utf-8"),
                ),
            ),
            (
                "missing_access_token",
                HttpResponse(
                    status_code=200,
                    headers={},
                    body=json.dumps(_envelope({})).encode("utf-8"),
                ),
            ),
        ]
        for label, refresh_resp in failure_payloads:
            with self.subTest(mode=label):
                transport = StubTransport(
                    [
                        HttpResponse(status_code=401, headers={}, body=b'{"message":"expired"}'),
                        refresh_resp,
                    ]
                )
                cfg = SimplyGoConfig(
                    access_token="atk-old",
                    client_id="cid-1",
                    refresh_token="rtk-1",
                )
                client = SimplyGoClient(cfg, transport=transport)
                with self.assertRaises(SimplyGoAuthError):
                    client.get_profile()
                self.assertEqual(len(transport.requests), 2)

    def test_excluded_endpoints_do_not_attempt_refresh_on_401(self) -> None:
        cfg = SimplyGoConfig(
            access_token="atk-1",
            client_id="cid-1",
            refresh_token="rtk-1",
            mobile_or_email="91234567",
            password="pw",
        )
        excluded_calls: list[tuple[str, Callable[[SimplyGoClient], Any]]] = [
            ("refresh_token", lambda c: c.refresh_access_token()),
            ("login", lambda c: c.login()),
            ("app_status", lambda c: c.get_app_status()),
            ("mobile_otp", lambda c: c.send_mobile_otp("91234567")),
            ("email_otp", lambda c: c.send_email_otp("a@b.com")),
        ]
        for label, fn in excluded_calls:
            with self.subTest(endpoint=label):
                transport = StubTransport(
                    [HttpResponse(status_code=401, headers={}, body=b'{"message":"unauth"}')]
                )
                client = SimplyGoClient(cfg, transport=transport)
                with self.assertRaises(SimplyGoAuthError):
                    fn(client)
                self.assertEqual(len(transport.requests), 1)

    def test_mismatched_x_auth_token_does_not_attempt_refresh(self) -> None:
        cfg = SimplyGoConfig(
            access_token="atk-old",
            client_id="cid-1",
            refresh_token="rtk-1",
        )
        client: SimplyGoClient

        def mutate_token_and_401(_req: RecordedRequest) -> HttpResponse:
            # Simulate concurrent token update so failed request's X-AUTH-TOKEN != session.access_token
            client.session.access_token = "atk-already-updated"
            return HttpResponse(status_code=401, headers={}, body=b'{"message":"expired"}')

        transport = StubTransport([mutate_token_and_401])
        client = SimplyGoClient(cfg, transport=transport)

        with self.assertRaises(SimplyGoAuthError):
            client.get_profile()
        self.assertEqual(len(transport.requests), 1)

    def test_ensure_authenticated_all_four_branches(self) -> None:
        # 1. Already authenticated
        t1 = StubTransport()
        c1 = SimplyGoClient(
            SimplyGoConfig(access_token="atk", client_id="cid"),
            transport=t1,
        )
        sess1 = c1.ensure_authenticated()
        self.assertEqual(sess1.access_token, "atk")
        self.assertEqual(len(t1.requests), 0)

        # 2. Has refresh_token + client_id without access_token -> refresh
        t2 = StubTransport()
        t2.add_json(200, _envelope({"access_token": "atk-refreshed"}))
        c2 = SimplyGoClient(
            SimplyGoConfig(client_id="cid", refresh_token="rtk"),
            transport=t2,
        )
        sess2 = c2.ensure_authenticated()
        self.assertEqual(sess2.access_token, "atk-refreshed")
        self.assertTrue(t2.requests[0].url.endswith("/v1/user/refresh_token"))

        # 3. Has mobile_or_email + password -> login (including pin_code if configured)
        t3 = StubTransport()
        t3.add_json(200, _envelope(_user_payload(access_token="atk-login", client_id="cid-login")))
        c3 = SimplyGoClient(
            SimplyGoConfig(mobile_or_email="91234567", password="pw", pin_code="654321"),
            transport=t3,
        )
        sess3 = c3.ensure_authenticated()
        self.assertEqual(sess3.access_token, "atk-login")
        self.assertEqual(t3.requests[0].json_body()["pin_code"], "654321")

        # 4. Partial / missing credentials -> SimplyGoAuthError
        for bad_cfg in (
            SimplyGoConfig(),
            SimplyGoConfig(access_token="atk-only"),
            SimplyGoConfig(refresh_token="rtk-only"),
            SimplyGoConfig(mobile_or_email="91234567"),
        ):
            c4 = SimplyGoClient(bad_cfg, transport=StubTransport())
            with self.assertRaises(SimplyGoAuthError):
                c4.ensure_authenticated()

    def test_verify_session_validity_and_logout(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "session.json"
            initial = TokenSession(
                access_token="atk-1",
                client_id="cid-1",
                refresh_token="rtk-1",
            )
            save_session(store_path, initial)

            transport = StubTransport()
            # Raw object without {code, message, data} envelope
            transport.add_json(200, {"valid": True, "ttl": 300})
            # Logout with data: null
            transport.add_json(200, _envelope(None))

            client = SimplyGoClient(
                SimplyGoConfig(token_store_path=store_path),
                transport=transport,
            )
            self.assertTrue(client.session.is_authenticated)

            validity = client.verify_session_validity()
            self.assertEqual(validity, {"valid": True, "ttl": 300})
            self.assertEqual(
                transport.requests[0].url,
                "https://simplygobff.ezlink.com.sg/session_validity",
            )

            client.logout()
            self.assertEqual(
                transport.requests[1].url,
                "https://simplygobff.ezlink.com.sg/v1/user/logout",
            )
            self.assertFalse(client.session.is_authenticated)
            self.assertEqual(client.session, TokenSession())
            self.assertFalse(store_path.exists())


if __name__ == "__main__":
    unittest.main()
