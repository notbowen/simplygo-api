"""Tests for simplygo.config and TokenSession persistence."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from simplygo.config import (
    DEFAULT_APP_TYPE,
    DEFAULT_APP_VERSION,
    DEFAULT_BASE_URL,
    DEFAULT_DEVICE_MODEL,
    DEFAULT_DEVICE_NAME,
    DEFAULT_OS_VERSION,
    DEFAULT_TIMEOUT,
    SimplyGoConfig,
    TokenSession,
    clear_session,
    default_device_id,
    load_session,
    save_session,
)
from simplygo.exceptions import SimplyGoConfigError


class TestTokenSession(unittest.TestCase):
    def test_is_authenticated(self) -> None:
        self.assertFalse(TokenSession().is_authenticated)
        self.assertFalse(TokenSession(access_token="tok").is_authenticated)
        self.assertFalse(TokenSession(client_id="cid").is_authenticated)
        self.assertFalse(
            TokenSession(client_id="cid", refresh_token="ref").is_authenticated
        )
        self.assertTrue(
            TokenSession(access_token="tok", client_id="cid").is_authenticated
        )

    def test_to_dict_and_from_dict(self) -> None:
        session = TokenSession(
            access_token="atk",
            client_id="cid",
            refresh_token="rtk",
        )
        serialized = session.to_dict()
        self.assertEqual(
            serialized,
            {
                "access_token": "atk",
                "client_id": "cid",
                "refresh_token": "rtk",
            },
        )
        self.assertEqual(TokenSession.from_dict(serialized), session)

    def test_from_dict_supports_env_style_keys_and_strips(self) -> None:
        session = TokenSession.from_dict(
            {
                "SIMPLYGO_ACCESS_TOKEN": "  atk  ",
                "SIMPLYGO_CLIENT_ID": " cid ",
                "SIMPLYGO_REFRESH_TOKEN": None,
            }
        )
        self.assertEqual(session.access_token, "atk")
        self.assertEqual(session.client_id, "cid")
        self.assertEqual(session.refresh_token, "")

    def test_from_dict_invalid_input_raises_config_error(self) -> None:
        with self.assertRaises(SimplyGoConfigError):
            TokenSession.from_dict(["not", "a", "mapping"])  # type: ignore[arg-type]
        with self.assertRaises(SimplyGoConfigError):
            TokenSession.from_dict({"access_token": 123})


class TestSimplyGoConfigFromEnv(unittest.TestCase):
    def test_defaults_and_deterministic_device_id(self) -> None:
        cfg = SimplyGoConfig.from_env({})
        self.assertEqual(cfg.base_url, DEFAULT_BASE_URL)
        self.assertIsNone(cfg.mobile_or_email)
        self.assertIsNone(cfg.password)
        self.assertIsNone(cfg.pin_code)
        self.assertIsNone(cfg.access_token)
        self.assertIsNone(cfg.client_id)
        self.assertIsNone(cfg.refresh_token)
        self.assertEqual(cfg.device_name, DEFAULT_DEVICE_NAME)
        self.assertEqual(cfg.device_model, DEFAULT_DEVICE_MODEL)
        self.assertEqual(cfg.os_version, DEFAULT_OS_VERSION)
        self.assertEqual(cfg.app_type, DEFAULT_APP_TYPE)
        self.assertEqual(cfg.app_version, DEFAULT_APP_VERSION)
        self.assertEqual(cfg.timeout, DEFAULT_TIMEOUT)
        self.assertIsNone(cfg.token_store_path)
        self.assertEqual(cfg.device_id, default_device_id())
        self.assertEqual(default_device_id(), default_device_id())

    def test_username_fallback_and_primary_precedence(self) -> None:
        cfg_fallback = SimplyGoConfig.from_env({"SIMPLYGO_USERNAME": "91234567"})
        self.assertEqual(cfg_fallback.mobile_or_email, "91234567")

        cfg_primary = SimplyGoConfig.from_env(
            {
                "SIMPLYGO_MOBILE_OR_EMAIL": "user@example.com",
                "SIMPLYGO_USERNAME": "91234567",
            }
        )
        self.assertEqual(cfg_primary.mobile_or_email, "user@example.com")

    def test_whitespace_only_env_vars_treated_as_unset(self) -> None:
        cfg = SimplyGoConfig.from_env(
            {
                "SIMPLYGO_BASE_URL": "   ",
                "SIMPLYGO_MOBILE_OR_EMAIL": "\t\n ",
                "SIMPLYGO_USERNAME": "98765432",
                "SIMPLYGO_PASSWORD": "   ",
                "SIMPLYGO_DEVICE_ID": "  ",
                "SIMPLYGO_TIMEOUT": "  ",
                "SIMPLYGO_TOKEN_STORE_PATH": "   ",
            }
        )
        self.assertEqual(cfg.base_url, DEFAULT_BASE_URL)
        self.assertEqual(cfg.mobile_or_email, "98765432")
        self.assertIsNone(cfg.password)
        self.assertEqual(cfg.device_id, default_device_id())
        self.assertEqual(cfg.timeout, DEFAULT_TIMEOUT)
        self.assertIsNone(cfg.token_store_path)

    def test_invalid_timeout_raises_config_error(self) -> None:
        for bad_timeout in ("abc", "0", "-5", "nan", "inf", "-inf"):
            with self.subTest(timeout=bad_timeout):
                with self.assertRaises(SimplyGoConfigError):
                    SimplyGoConfig.from_env({"SIMPLYGO_TIMEOUT": bad_timeout})

        with self.assertRaises(SimplyGoConfigError):
            SimplyGoConfig(timeout=True)  # type: ignore[arg-type]


class TestSimplyGoConfigFromFile(unittest.TestCase):
    def test_missing_file_raises_file_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = Path(tmpdir) / "does_not_exist.json"
            with self.assertRaises(FileNotFoundError):
                SimplyGoConfig.from_file(missing)

    def test_json_snake_case_and_uppercase_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "creds.json"
            path.write_text(
                json.dumps(
                    {
                        "mobile_or_email": "alice@example.com",
                        "SIMPLYGO_PASSWORD": "secret",
                        "SIMPLYGO_TIMEOUT": "15.5",
                        "token_store_path": str(Path(tmpdir) / "tokens.json"),
                        "device_id": "dev-123",
                    }
                ),
                encoding="utf-8",
            )
            cfg = SimplyGoConfig.from_file(path)
            self.assertEqual(cfg.mobile_or_email, "alice@example.com")
            self.assertEqual(cfg.password, "secret")
            self.assertEqual(cfg.timeout, 15.5)
            self.assertEqual(cfg.token_store_path, Path(tmpdir) / "tokens.json")
            self.assertEqual(cfg.device_id, "dev-123")

    def test_dotenv_with_comments_blank_lines_and_quotes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / ".env"
            path.write_text(
                "\n"
                "# SimplyGo credentials\n"
                'SIMPLYGO_MOBILE_OR_EMAIL="91112222"\n'
                "export SIMPLYGO_PASSWORD='my secret'\n"
                "SIMPLYGO_PIN_CODE=654321\n"
                "SIMPLYGO_TIMEOUT=20\n",
                encoding="utf-8",
            )
            cfg = SimplyGoConfig.from_file(path)
            self.assertEqual(cfg.mobile_or_email, "91112222")
            self.assertEqual(cfg.password, "my secret")
            self.assertEqual(cfg.pin_code, "654321")
            self.assertEqual(cfg.timeout, 20.0)

    def test_invalid_json_and_non_object_root_raise_config_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_json = Path(tmpdir) / "bad.json"
            bad_json.write_text("{not valid json", encoding="utf-8")
            with self.assertRaises(SimplyGoConfigError):
                SimplyGoConfig.from_file(bad_json)

            list_json = Path(tmpdir) / "list.json"
            list_json.write_text("[1, 2, 3]", encoding="utf-8")
            with self.assertRaises(SimplyGoConfigError):
                SimplyGoConfig.from_file(list_json)

            bad_timeout = Path(tmpdir) / "timeout.json"
            bad_timeout.write_text(json.dumps({"timeout": -1}), encoding="utf-8")
            with self.assertRaises(SimplyGoConfigError):
                SimplyGoConfig.from_file(bad_timeout)


class TestSessionPersistenceAndLoadPrecedence(unittest.TestCase):
    def test_save_load_clear_session_and_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "nested" / "session.json"
            session = TokenSession(
                access_token="atk-1",
                client_id="cid-1",
                refresh_token="rtk-1",
            )
            save_session(store_path, session)
            self.assertTrue(store_path.is_file())
            mode = stat.S_IMODE(os.stat(store_path).st_mode)
            self.assertEqual(mode, 0o600)

            loaded = load_session(store_path)
            self.assertEqual(loaded, session)

            clear_session(store_path)
            self.assertFalse(store_path.exists())
            clear_session(store_path)  # idempotent when absent

    def test_load_session_rejects_malformed_or_non_object_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_path = Path(tmpdir) / "bad_session.json"
            bad_path.write_text("{broken", encoding="utf-8")
            with self.assertRaises(SimplyGoConfigError):
                load_session(bad_path)

            list_path = Path(tmpdir) / "list_session.json"
            list_path.write_text('["a"]', encoding="utf-8")
            with self.assertRaises(SimplyGoConfigError):
                load_session(list_path)

    def test_three_layer_load_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            store_path = tmp / "tokens.json"
            save_session(
                store_path,
                TokenSession(
                    access_token="store-access",
                    client_id="store-client",
                    refresh_token="store-refresh",
                ),
            )

            cfg_path = tmp / "config.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "mobile_or_email": "file-user",
                        "password": "file-password",
                        "access_token": "file-access",
                        "client_id": "",
                        "token_store_path": str(store_path),
                        "timeout": 12,
                    }
                ),
                encoding="utf-8",
            )

            # Layer 1 (file) -> Layer 2 (token_store fills empty client_id & refresh_token,
            # keeps non-empty file access_token) -> Layer 3 (env overrides)
            cfg = SimplyGoConfig.load(
                config_file=cfg_path,
                environ={
                    "SIMPLYGO_PASSWORD": "env-password",
                    "SIMPLYGO_REFRESH_TOKEN": "env-refresh",
                    "SIMPLYGO_CLIENT_ID": "   ",  # whitespace ignored -> stays store-client
                },
            )
            self.assertEqual(cfg.mobile_or_email, "file-user")
            self.assertEqual(cfg.password, "env-password")
            self.assertEqual(cfg.access_token, "file-access")
            self.assertEqual(cfg.client_id, "store-client")
            self.assertEqual(cfg.refresh_token, "env-refresh")
            self.assertEqual(cfg.timeout, 12.0)

    def test_load_uses_simplygo_config_file_env_and_missing_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = Path(tmpdir) / "missing.json"
            with self.assertRaises(FileNotFoundError):
                SimplyGoConfig.load(environ={"SIMPLYGO_CONFIG_FILE": str(missing)})

    def test_load_does_not_pick_up_default_files_when_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            with mock.patch("simplygo.config.Path.cwd", return_value=tmp), mock.patch(
                "simplygo.config.Path.home", return_value=tmp
            ):
                cfg = SimplyGoConfig.load(environ={"SIMPLYGO_USERNAME": "90001111"})
            self.assertEqual(cfg.mobile_or_email, "90001111")
            self.assertIsNone(cfg.access_token)


if __name__ == "__main__":
    unittest.main()
