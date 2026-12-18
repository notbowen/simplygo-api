"""Adversarial regression probes for config boundaries, real loopback HTTP, V5 dates, and MFA isolation."""

from __future__ import annotations

import concurrent.futures
import http.server
import json
import os
import socket
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from datetime import date
from pathlib import Path
from typing import Any

from simplygo import (
    Card,
    CardType,
    SimplyGoAuthError,
    SimplyGoClient,
    SimplyGoConfig,
    SimplyGoConfigError,
    SimplyGoHttpError,
    SimplyGoTransportError,
    SimplyGoTwoFactorRequiredError,
    TokenSession,
    default_device_id,
    load_session,
    save_session,
)
from simplygo.transport import HttpResponse


class _LoopbackState:
    def __init__(self) -> None:
        self.requests: list[tuple[str, str, dict[str, str], bytes]] = []
        self.fail_refresh: bool = False
        self.slow_delay: float = 0.25


def _make_handler(state: _LoopbackState) -> type[http.server.BaseHTTPRequestHandler]:
    class _Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _read_body(self) -> bytes:
            length = int(self.headers.get("Content-Length", "0") or "0")
            return self.rfile.read(length) if length else b""

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            lower_headers = {k.lower(): v for k, v in self.headers.items()}
            state.requests.append(("GET", self.path, lower_headers, self._read_body()))

            if self.path.startswith("/v1/app/"):
                self._send_json(
                    200,
                    {
                        "code": "200",
                        "message": "OK",
                        "data": {
                            "ezl_tl_merged": True,
                            "force_update": False,
                            "normal_update": False,
                            "latest_version": "9.33.2",
                            "update_desc": "",
                        },
                    },
                )
            elif self.path == "/v1/users/profile":
                if lower_headers.get("x-auth-token") == "atk-expired":
                    self._send_json(401, {"code": "401", "message": "Expired"})
                else:
                    self._send_json(
                        200,
                        {
                            "code": "200",
                            "message": "OK",
                            "data": {
                                "client_id": "cid-live",
                                "access_token": lower_headers.get("x-auth-token", ""),
                                "refresh_token": "rtk-1",
                                "email": "live@example.com",
                                "first_name": "Live",
                            },
                        },
                    )
            elif self.path == "/v2/cards":
                self._send_json(
                    200,
                    {
                        "code": "200",
                        "message": "OK",
                        "error": [],
                        "data": {
                            "all_cards": [
                                {
                                    "can": "1234567890123456",
                                    "type": "ABT",
                                    "tokenized_date": "25032024",
                                }
                            ],
                            "success": [],
                            "failed": [],
                        },
                    },
                )
            elif self.path.startswith("/v1/card/detail"):
                self._send_json(
                    200,
                    {
                        "code": "200",
                        "message": "OK",
                        "data": {
                            "amount": "12.34",
                            "card_transactions": [],
                        },
                    },
                )
            elif self.path == "/slow":
                time.sleep(state.slow_delay)
                try:
                    self._send_json(200, {"code": "200", "message": "OK", "data": {}})
                except BrokenPipeError:
                    pass
            else:
                self._send_json(404, {"code": "404", "message": "Not found"})

        def do_POST(self) -> None:
            lower_headers = {k.lower(): v for k, v in self.headers.items()}
            body = self._read_body()
            state.requests.append(("POST", self.path, lower_headers, body))

            if self.path == "/v1/user/refresh_token":
                parsed = json.loads(body.decode("utf-8"))
                if state.fail_refresh or parsed.get("refresh_token") == "rtk-bad":
                    self._send_json(401, {"code": "401", "message": "Refresh rejected"})
                else:
                    self._send_json(
                        200,
                        {
                            "code": "200",
                            "message": "OK",
                            "data": {"access_token": "atk-refreshed"},
                        },
                    )
            elif self.path == "/v2/users/login":
                self._send_json(
                    200,
                    {
                        "code": "200",
                        "message": "OK",
                        "data": {
                            "client_id": "cid-live",
                            "access_token": "atk-logged-in",
                            "refresh_token": "rtk-live",
                            "tfa": False,
                            "is_ezl3_user": True,
                        },
                    },
                )
            elif self.path == "/v5/abt/1234567890123456/transactions":
                self._send_json(
                    200,
                    {
                        "code": "200",
                        "message": "OK",
                        "data": {"next_query_detail": None, "transactions_by_date": []},
                    },
                )
            else:
                self._send_json(404, {"code": "404", "message": "Not found"})

    return _Handler


class _OneShotTransport:
    def __init__(self, responses: list[HttpResponse]) -> None:
        self._responses = list(responses)
        self.calls: int = 0

    def request(
        self,
        method: str,
        url: str,
        headers: Any,
        body: bytes | None = None,
        timeout: float = 30.0,
    ) -> HttpResponse:
        self.calls += 1
        return self._responses.pop(0)


class TestConfigAndBoundaryProbes(unittest.TestCase):
    def test_dotenv_export_hashes_in_quotes_and_equals_in_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            env_path.write_text(
                'export SIMPLYGO_MOBILE_OR_EMAIL="user#tag@example.com"\n'
                "SIMPLYGO_PASSWORD=pw=with=equals\n"
                "SIMPLYGO_PIN_CODE='99#00'\n"
                '  export   SIMPLYGO_DEVICE_NAME = "Pixel #7" \n',
                encoding="utf-8",
            )
            cfg = SimplyGoConfig.from_file(env_path)
            self.assertEqual(cfg.mobile_or_email, "user#tag@example.com")
            self.assertEqual(cfg.password, "pw=with=equals")
            self.assertEqual(cfg.pin_code, "99#00")
            self.assertEqual(cfg.device_name, "Pixel #7")

    def test_nan_and_inf_json_timeout_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            for raw_json in ('{"timeout": NaN}', '{"timeout": Infinity}', '{"timeout": -1}'):
                with self.subTest(raw_json=raw_json):
                    cfg_path = Path(tmpdir) / "bad_timeout.json"
                    cfg_path.write_text(raw_json, encoding="utf-8")
                    with self.assertRaises(SimplyGoConfigError):
                        SimplyGoConfig.from_file(cfg_path)

    def test_empty_object_and_empty_file_token_store_and_save_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            empty_obj = tmp / "empty_obj.json"
            empty_obj.write_text("{}", encoding="utf-8")
            sess = load_session(empty_obj)
            self.assertEqual(sess, TokenSession())
            self.assertFalse(sess.is_authenticated)

            zero_byte = tmp / "zero.json"
            zero_byte.write_text("", encoding="utf-8")
            with self.assertRaises(SimplyGoConfigError):
                load_session(zero_byte)

            # Overwriting an existing 0o644 file must tighten permissions to 0o600
            perm_path = tmp / "existing_perm.json"
            perm_path.write_text("{}", encoding="utf-8")
            os.chmod(perm_path, 0o644)
            save_session(
                perm_path,
                TokenSession(access_token="a", client_id="c", refresh_token="r"),
            )
            self.assertEqual(stat.S_IMODE(os.stat(perm_path).st_mode), 0o600)

        self.assertEqual(default_device_id(), default_device_id())


class TestLoopbackUrllibTransportAndLiveFlow(unittest.TestCase):
    def setUp(self) -> None:
        self.state = _LoopbackState()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(self.state))
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)

    def test_wire_headers_on_real_get_and_post_over_urllib_transport(self) -> None:
        client = SimplyGoClient(SimplyGoConfig(base_url=self.base_url))
        status = client.get_app_status()
        self.assertEqual(status.latest_version, "9.33.2")

        method, path, get_hdrs, _ = self.state.requests[-1]
        self.assertEqual(method, "GET")
        self.assertEqual(path, "/v1/app/android/9.33.2/status")
        self.assertEqual(get_hdrs.get("x-auth-token"), "")
        self.assertEqual(get_hdrs.get("x-client-id"), "")
        self.assertEqual(get_hdrs.get("x-app-type"), "ANDROID")
        self.assertEqual(get_hdrs.get("x-app-version"), "9.33.2")
        self.assertEqual(get_hdrs.get("x-device-model"), "Google Pixel 7")
        self.assertEqual(get_hdrs.get("x-os-version"), "Android 14 ( API 34)")
        self.assertEqual(get_hdrs.get("content-type"), "application/json")
        self.assertEqual(get_hdrs.get("accept"), "application/json,image/*")

        client.login("91234567", "secret")
        post_method, post_path, post_hdrs, post_body = self.state.requests[-1]
        self.assertEqual(post_method, "POST")
        self.assertEqual(post_path, "/v2/users/login")
        self.assertEqual(post_hdrs.get("content-type"), "application/json")
        self.assertEqual(post_hdrs.get("accept"), "application/json,image/*")
        self.assertEqual(post_hdrs.get("x-auth-token"), "")
        self.assertEqual(post_hdrs.get("x-client-id"), "")
        self.assertEqual(json.loads(post_body.decode("utf-8"))["mobile_or_email"], "91234567")

    def test_real_401_refresh_single_retry_and_401_refresh_failure(self) -> None:
        client = SimplyGoClient(
            SimplyGoConfig(
                base_url=self.base_url,
                access_token="atk-expired",
                client_id="cid-live",
                refresh_token="rtk-1",
            )
        )
        profile = client.get_profile()
        self.assertEqual(profile.email, "live@example.com")
        self.assertEqual(
            [(m, p) for m, p, _, _ in self.state.requests],
            [
                ("GET", "/v1/users/profile"),
                ("POST", "/v1/user/refresh_token"),
                ("GET", "/v1/users/profile"),
            ],
        )
        self.assertEqual(self.state.requests[2][2].get("x-auth-token"), "atk-refreshed")

        # Refresh rejection -> SimplyGoAuthError, no retry loop
        self.state.requests.clear()
        self.state.fail_refresh = True
        bad_client = SimplyGoClient(
            SimplyGoConfig(
                base_url=self.base_url,
                access_token="atk-expired",
                client_id="cid-live",
                refresh_token="rtk-bad",
            )
        )
        with self.assertRaises(SimplyGoAuthError):
            bad_client.get_profile()
        self.assertEqual(
            [(m, p) for m, p, _, _ in self.state.requests],
            [
                ("GET", "/v1/users/profile"),
                ("POST", "/v1/user/refresh_token"),
            ],
        )

    def test_real_timeout_and_connection_refused_raise_transport_error(self) -> None:
        slow_client = SimplyGoClient(SimplyGoConfig(base_url=self.base_url, timeout=0.05))
        with self.assertRaises(SimplyGoTransportError):
            slow_client._request("GET", "slow")

        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        closed_port = sock.getsockname()[1]
        sock.close()
        refused_client = SimplyGoClient(SimplyGoConfig(base_url=f"http://127.0.0.1:{closed_port}"))
        with self.assertRaises(SimplyGoTransportError):
            refused_client.get_app_status()

    def test_concurrent_loopback_requests_succeed(self) -> None:
        client = SimplyGoClient(SimplyGoConfig(base_url=f"{self.base_url}/"))
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            versions = list(pool.map(lambda _: client.get_app_status().latest_version, range(18)))
        self.assertEqual(versions, ["9.33.2"] * 18)

    def test_live_api_test_runs_and_passes_against_loopback_with_config_file_and_base_url(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_file = Path(tmpdir) / "live_creds.json"
            cfg_file.write_text(
                json.dumps(
                    {
                        "access_token": "atk-live",
                        "client_id": "cid-live",
                        "refresh_token": "rtk-1",
                    }
                ),
                encoding="utf-8",
            )
            env = dict(os.environ)
            env["PYTHONPATH"] = str(repo_root / "src")
            env["SIMPLYGO_BASE_URL"] = self.base_url
            env["SIMPLYGO_CONFIG_FILE"] = str(cfg_file)
            proc = subprocess.run(
                ["python3", "-m", "unittest", "tests/test_live_api.py", "-v"],
                cwd=repo_root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
            self.assertNotIn("skipped", proc.stderr.lower())


class TestV5AndMfaEdgeProbes(unittest.TestCase):
    def test_tokenized_date_ddmmyyyy_vs_yyyymmdd_and_invalid_dates(self) -> None:
        captured: list[dict[str, Any]] = []

        class CaptureTransport:
            def request(self, method: str, url: str, headers: Any, body: bytes | None = None, timeout: float = 30.0) -> HttpResponse:
                assert body is not None
                captured.append(json.loads(body.decode("utf-8")))
                return HttpResponse(
                    200,
                    {},
                    json.dumps({"code": "200", "message": "OK", "data": {"transactions_by_date": []}}).encode("utf-8"),
                )

        client = SimplyGoClient(
            SimplyGoConfig(access_token="atk", client_id="cid"),
            transport=CaptureTransport(),
        )
        client.get_abt_transactions("1111", start_date="20240301", end_date="20240331", tokenized_date="25032024")
        client.get_abt_transactions("1111", start_date="20240301", end_date="20240331", tokenized_date="20240325")
        client.get_abt_transactions("1111", start_date="20240301", end_date="20240331", tokenized_date="20241201")
        client.get_abt_transactions("1111", start_date="20240301", end_date="20240331", tokenized_date=date(2024, 3, 25))

        self.assertEqual([item["tokenized_date"] for item in captured], ["20240325", "20240325", "20241201", "20240325"])

        for bad_date in ("", "   ", "20241301", "20240230", "2024/03/25", "invalid"):
            with self.subTest(bad_date=bad_date):
                with self.assertRaises(ValueError):
                    client.get_abt_transactions("1111", start_date=bad_date, end_date="20240331")

    def test_empty_transactions_by_date_and_immediate_repeated_cursor_termination(self) -> None:
        transport = _OneShotTransport(
            [
                HttpResponse(
                    200,
                    {},
                    json.dumps(
                        {
                            "code": "200",
                            "message": "OK",
                            "data": {
                                "next_query_detail": {"start_date": "20240301", "end_date": "20240331"},
                                "transactions_by_date": [],
                            },
                        }
                    ).encode("utf-8"),
                )
            ]
        )
        client = SimplyGoClient(SimplyGoConfig(access_token="atk", client_id="cid"), transport=transport)
        pages = list(
            client.iter_card_transactions(
                Card(can="1111", type="CBT"),
                start_date="20240301",
                end_date="20240331",
            )
        )
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0].transactions, [])
        self.assertEqual(transport.calls, 1)

    def test_cards_v2_string_error_and_int_non_200_code(self) -> None:
        for payload in (
            {"code": "200", "message": "err", "error": "backend failed", "data": None},
            {"code": 503, "message": "unavailable", "error": [], "data": None},
        ):
            with self.subTest(payload=payload):
                transport = _OneShotTransport(
                    [HttpResponse(200, {}, json.dumps(payload).encode("utf-8"))]
                )
                client = SimplyGoClient(
                    SimplyGoConfig(access_token="atk", client_id="cid"),
                    transport=transport,
                )
                with self.assertRaises(SimplyGoHttpError):
                    client.get_cards_v2()

    def test_e412_and_e451_mfa_isolation_with_preexisting_token_store(self) -> None:
        for code in ("E412", "E451"):
            with self.subTest(code=code):
                with tempfile.TemporaryDirectory() as tmpdir:
                    store_path = Path(tmpdir) / "tokens.json"
                    prior = TokenSession(
                        access_token="prior-atk",
                        client_id="prior-cid",
                        refresh_token="prior-rtk",
                    )
                    save_session(store_path, prior)

                    transport = _OneShotTransport(
                        [
                            HttpResponse(
                                400,
                                {},
                                json.dumps(
                                    {"code": code, "message": "OTP required", "data": "temp-cid-xyz"}
                                ).encode("utf-8"),
                            )
                        ]
                    )
                    client = SimplyGoClient(
                        SimplyGoConfig(
                            mobile_or_email="91234567",
                            password="pw",
                            token_store_path=store_path,
                        ),
                        transport=transport,
                    )
                    with self.assertRaises(SimplyGoTwoFactorRequiredError) as ctx:
                        client.login()

                    self.assertEqual(ctx.exception.challenge_code, code)
                    self.assertEqual(ctx.exception.temp_client_id, "temp-cid-xyz")
                    self.assertEqual(client.session, TokenSession())
                    self.assertFalse(client.session.is_authenticated)
                    self.assertNotIn("temp-cid-xyz", store_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
