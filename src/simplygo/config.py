"""Configuration, credential loading, and token session persistence."""

from __future__ import annotations

import getpass
import json
import math
import os
import socket
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .exceptions import SimplyGoConfigError

DEFAULT_BASE_URL = "https://simplygobff.ezlink.com.sg"
DEFAULT_DEVICE_NAME = "Google Pixel 7"
DEFAULT_DEVICE_MODEL = "Google Pixel 7"
DEFAULT_OS_VERSION = "Android 14 ( API 34)"
DEFAULT_APP_TYPE = "ANDROID"
DEFAULT_APP_VERSION = "9.33.2"
DEFAULT_TIMEOUT = 30.0


def default_device_id() -> str:
    """Return a deterministic UUIDv5 device identifier for this host/user."""
    try:
        hostname = socket.gethostname() or "localhost"
    except OSError:
        hostname = "localhost"
    try:
        username = getpass.getuser() or "user"
    except Exception:
        username = os.environ.get("USER") or os.environ.get("LOGNAME") or "user"
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{hostname}:{username}"))


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise SimplyGoConfigError(f"Expected string value, got {type(value).__name__}")
    stripped = value.strip()
    return stripped if stripped else None


def _clean_env(environ: Mapping[str, str], key: str) -> str | None:
    raw = environ.get(key)
    if raw is None:
        return None
    stripped = raw.strip()
    return stripped if stripped else None


def _validate_timeout(value: Any) -> float:
    if isinstance(value, bool):
        raise SimplyGoConfigError("timeout must be a positive finite number, not bool")
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise SimplyGoConfigError("timeout must not be empty")
        try:
            parsed = float(stripped)
        except ValueError as exc:
            raise SimplyGoConfigError(f"Invalid timeout value: {value!r}") from exc
    elif isinstance(value, (int, float)):
        parsed = float(value)
    else:
        raise SimplyGoConfigError(f"Invalid timeout type: {type(value).__name__}")

    if not math.isfinite(parsed) or parsed <= 0:
        raise SimplyGoConfigError(f"timeout must be finite and > 0, got {parsed!r}")
    return parsed


def _normalize_path(value: str | Path | None) -> Path | None:
    if value is None:
        return None
    if isinstance(value, Path):
        return value.expanduser()
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        return Path(stripped).expanduser()
    raise SimplyGoConfigError(f"Invalid path type: {type(value).__name__}")


@dataclass
class TokenSession:
    """In-memory and persisted authentication tokens for a SimplyGo session."""

    access_token: str = ""
    client_id: str = ""
    refresh_token: str = ""

    @property
    def is_authenticated(self) -> bool:
        """Return True when both access_token and client_id are present."""
        return bool(self.access_token and self.client_id)

    def to_dict(self) -> dict[str, str]:
        """Serialize session tokens to a JSON-compatible dictionary."""
        return {
            "access_token": self.access_token,
            "client_id": self.client_id,
            "refresh_token": self.refresh_token,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TokenSession:
        """Build a TokenSession from a mapping, validating field types."""
        if not isinstance(data, Mapping):
            raise SimplyGoConfigError("Session payload must be a JSON object")

        def _extract_token(primary: str, alt: str) -> str:
            val = data[primary] if primary in data else data.get(alt)
            if val is None:
                return ""
            if not isinstance(val, str):
                raise SimplyGoConfigError(
                    f"Session field {primary!r} must be a string, got {type(val).__name__}"
                )
            return val.strip()

        return cls(
            access_token=_extract_token("access_token", "SIMPLYGO_ACCESS_TOKEN"),
            client_id=_extract_token("client_id", "SIMPLYGO_CLIENT_ID"),
            refresh_token=_extract_token("refresh_token", "SIMPLYGO_REFRESH_TOKEN"),
        )


def load_session(path: str | Path) -> TokenSession:
    """Load a TokenSession from a UTF-8 JSON file."""
    target = Path(path).expanduser()
    text = target.read_text(encoding="utf-8")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SimplyGoConfigError(f"Malformed JSON in token store {target}: {exc}") from exc
    if not isinstance(payload, dict):
        raise SimplyGoConfigError(f"Token store {target} must contain a JSON object")
    return TokenSession.from_dict(payload)


def save_session(path: str | Path, session: TokenSession) -> None:
    """Persist a TokenSession as UTF-8 JSON with restrictive 0600 permissions."""
    target = Path(path).expanduser()
    if target.parent:
        target.parent.mkdir(parents=True, exist_ok=True)
    content = (json.dumps(session.to_dict(), indent=2) + "\n").encode("utf-8")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, content)
    finally:
        os.close(fd)
    os.chmod(target, 0o600)


def clear_session(path: str | Path) -> None:
    """Remove a persisted token session file if it exists."""
    Path(path).expanduser().unlink(missing_ok=True)


def _parse_dotenv(text: str, source: Path) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            raise SimplyGoConfigError(
                f"Malformed line {line_no} in config file {source}: expected KEY=VALUE"
            )
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            raise SimplyGoConfigError(
                f"Empty key on line {line_no} in config file {source}"
            )
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        parsed[key] = value
    return parsed


def _parse_config_file_mapping(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    stripped = text.lstrip()
    if path.suffix.lower() == ".json" or stripped.startswith(("{", "[")):
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SimplyGoConfigError(
                f"Malformed JSON in config file {path}: {exc}"
            ) from exc
        if not isinstance(payload, dict):
            raise SimplyGoConfigError(
                f"Config file {path} must contain a JSON object at root"
            )
        return payload
    return _parse_dotenv(text, path)


@dataclass
class SimplyGoConfig:
    """Configuration for SimplyGoClient."""

    base_url: str = DEFAULT_BASE_URL
    mobile_or_email: str | None = None
    password: str | None = None
    pin_code: str | None = None
    access_token: str | None = None
    client_id: str | None = None
    refresh_token: str | None = None
    device_id: str = field(default_factory=default_device_id)
    device_name: str = DEFAULT_DEVICE_NAME
    device_model: str = DEFAULT_DEVICE_MODEL
    os_version: str = DEFAULT_OS_VERSION
    app_type: str = DEFAULT_APP_TYPE
    app_version: str = DEFAULT_APP_VERSION
    timeout: float = DEFAULT_TIMEOUT
    token_store_path: Path | None = None

    def __post_init__(self) -> None:
        self.base_url = _clean_str(self.base_url) or DEFAULT_BASE_URL
        self.mobile_or_email = _clean_str(self.mobile_or_email)
        self.password = _clean_str(self.password)
        self.pin_code = _clean_str(self.pin_code)
        self.access_token = _clean_str(self.access_token)
        self.client_id = _clean_str(self.client_id)
        self.refresh_token = _clean_str(self.refresh_token)
        self.device_id = _clean_str(self.device_id) or default_device_id()
        self.device_name = _clean_str(self.device_name) or DEFAULT_DEVICE_NAME
        self.device_model = _clean_str(self.device_model) or DEFAULT_DEVICE_MODEL
        self.os_version = _clean_str(self.os_version) or DEFAULT_OS_VERSION
        self.app_type = _clean_str(self.app_type) or DEFAULT_APP_TYPE
        self.app_version = _clean_str(self.app_version) or DEFAULT_APP_VERSION
        self.timeout = _validate_timeout(self.timeout)
        self.token_store_path = _normalize_path(self.token_store_path)

    @classmethod
    def _from_mapping(cls, data: Mapping[str, Any]) -> SimplyGoConfig:
        def _get_field(snake_key: str, env_key: str) -> Any:
            if snake_key in data and data[snake_key] is not None:
                val = data[snake_key]
                if isinstance(val, str) and not val.strip():
                    val = None
                if val is not None:
                    return val
            if env_key in data and data[env_key] is not None:
                val = data[env_key]
                if isinstance(val, str) and not val.strip():
                    return None
                return val
            return None

        mobile_or_email = _get_field("mobile_or_email", "SIMPLYGO_MOBILE_OR_EMAIL")
        if mobile_or_email is None:
            mobile_or_email = _get_field("username", "SIMPLYGO_USERNAME")

        timeout_raw = _get_field("timeout", "SIMPLYGO_TIMEOUT")
        timeout = DEFAULT_TIMEOUT if timeout_raw is None else _validate_timeout(timeout_raw)

        return cls(
            base_url=_clean_str(_get_field("base_url", "SIMPLYGO_BASE_URL")) or DEFAULT_BASE_URL,
            mobile_or_email=_clean_str(mobile_or_email),
            password=_clean_str(_get_field("password", "SIMPLYGO_PASSWORD")),
            pin_code=_clean_str(_get_field("pin_code", "SIMPLYGO_PIN_CODE")),
            access_token=_clean_str(_get_field("access_token", "SIMPLYGO_ACCESS_TOKEN")),
            client_id=_clean_str(_get_field("client_id", "SIMPLYGO_CLIENT_ID")),
            refresh_token=_clean_str(_get_field("refresh_token", "SIMPLYGO_REFRESH_TOKEN")),
            device_id=_clean_str(_get_field("device_id", "SIMPLYGO_DEVICE_ID")) or default_device_id(),
            device_name=_clean_str(_get_field("device_name", "SIMPLYGO_DEVICE_NAME")) or DEFAULT_DEVICE_NAME,
            device_model=_clean_str(_get_field("device_model", "SIMPLYGO_DEVICE_MODEL")) or DEFAULT_DEVICE_MODEL,
            os_version=_clean_str(_get_field("os_version", "SIMPLYGO_OS_VERSION")) or DEFAULT_OS_VERSION,
            app_type=_clean_str(_get_field("app_type", "SIMPLYGO_APP_TYPE")) or DEFAULT_APP_TYPE,
            app_version=_clean_str(_get_field("app_version", "SIMPLYGO_APP_VERSION")) or DEFAULT_APP_VERSION,
            timeout=timeout,
            token_store_path=_normalize_path(_get_field("token_store_path", "SIMPLYGO_TOKEN_STORE_PATH")),
        )

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> SimplyGoConfig:
        """Load configuration solely from environment variables."""
        env = os.environ if environ is None else environ
        mobile_or_email = _clean_env(env, "SIMPLYGO_MOBILE_OR_EMAIL")
        if mobile_or_email is None:
            mobile_or_email = _clean_env(env, "SIMPLYGO_USERNAME")

        timeout_raw = _clean_env(env, "SIMPLYGO_TIMEOUT")
        timeout = DEFAULT_TIMEOUT if timeout_raw is None else _validate_timeout(timeout_raw)

        token_store_raw = _clean_env(env, "SIMPLYGO_TOKEN_STORE_PATH")

        return cls(
            base_url=_clean_env(env, "SIMPLYGO_BASE_URL") or DEFAULT_BASE_URL,
            mobile_or_email=mobile_or_email,
            password=_clean_env(env, "SIMPLYGO_PASSWORD"),
            pin_code=_clean_env(env, "SIMPLYGO_PIN_CODE"),
            access_token=_clean_env(env, "SIMPLYGO_ACCESS_TOKEN"),
            client_id=_clean_env(env, "SIMPLYGO_CLIENT_ID"),
            refresh_token=_clean_env(env, "SIMPLYGO_REFRESH_TOKEN"),
            device_id=_clean_env(env, "SIMPLYGO_DEVICE_ID") or default_device_id(),
            device_name=_clean_env(env, "SIMPLYGO_DEVICE_NAME") or DEFAULT_DEVICE_NAME,
            device_model=_clean_env(env, "SIMPLYGO_DEVICE_MODEL") or DEFAULT_DEVICE_MODEL,
            os_version=_clean_env(env, "SIMPLYGO_OS_VERSION") or DEFAULT_OS_VERSION,
            timeout=timeout,
            token_store_path=_normalize_path(token_store_raw),
        )

    @classmethod
    def from_file(cls, path: str | Path) -> SimplyGoConfig:
        """Load configuration from a local JSON or dotenv-style KEY=VALUE file."""
        file_path = Path(path).expanduser()
        mapping = _parse_config_file_mapping(file_path)
        return cls._from_mapping(mapping)

    @classmethod
    def load(
        cls,
        config_file: str | Path | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> SimplyGoConfig:
        """Load configuration with precedence: config_file -> token_store_path -> env vars."""
        env = os.environ if environ is None else environ

        # Layer 1: config_file
        env_config_file = _clean_env(env, "SIMPLYGO_CONFIG_FILE")
        if config_file is not None:
            cfg = cls.from_file(config_file)
        elif env_config_file is not None:
            cfg = cls.from_file(env_config_file)
        else:
            default_candidates = (
                Path.cwd() / "simplygo_credentials.json",
                Path.home() / ".config" / "simplygo" / "credentials.json",
            )
            cfg = cls()
            for candidate in default_candidates:
                if candidate.is_file():
                    cfg = cls.from_file(candidate)
                    break

        # Layer 2: token_store_path (env var overrides file's token_store_path)
        env_token_store = _clean_env(env, "SIMPLYGO_TOKEN_STORE_PATH")
        token_store_path = (
            _normalize_path(env_token_store)
            if env_token_store is not None
            else cfg.token_store_path
        )

        access_token = cfg.access_token
        client_id = cfg.client_id
        refresh_token = cfg.refresh_token

        if token_store_path is not None and token_store_path.exists():
            session = load_session(token_store_path)
            if not access_token and session.access_token:
                access_token = session.access_token
            if not client_id and session.client_id:
                client_id = session.client_id
            if not refresh_token and session.refresh_token:
                refresh_token = session.refresh_token

        # Layer 3: environment-variable overrides
        env_mobile_or_email = _clean_env(env, "SIMPLYGO_MOBILE_OR_EMAIL")
        if env_mobile_or_email is None:
            env_mobile_or_email = _clean_env(env, "SIMPLYGO_USERNAME")

        env_timeout_raw = _clean_env(env, "SIMPLYGO_TIMEOUT")
        timeout = cfg.timeout if env_timeout_raw is None else _validate_timeout(env_timeout_raw)

        return cls(
            base_url=_clean_env(env, "SIMPLYGO_BASE_URL") or cfg.base_url,
            mobile_or_email=env_mobile_or_email if env_mobile_or_email is not None else cfg.mobile_or_email,
            password=_clean_env(env, "SIMPLYGO_PASSWORD") or cfg.password,
            pin_code=_clean_env(env, "SIMPLYGO_PIN_CODE") or cfg.pin_code,
            access_token=_clean_env(env, "SIMPLYGO_ACCESS_TOKEN") or access_token,
            client_id=_clean_env(env, "SIMPLYGO_CLIENT_ID") or client_id,
            refresh_token=_clean_env(env, "SIMPLYGO_REFRESH_TOKEN") or refresh_token,
            device_id=_clean_env(env, "SIMPLYGO_DEVICE_ID") or cfg.device_id,
            device_name=_clean_env(env, "SIMPLYGO_DEVICE_NAME") or cfg.device_name,
            device_model=_clean_env(env, "SIMPLYGO_DEVICE_MODEL") or cfg.device_model,
            os_version=_clean_env(env, "SIMPLYGO_OS_VERSION") or cfg.os_version,
            app_type=cfg.app_type,
            app_version=cfg.app_version,
            timeout=timeout,
            token_store_path=token_store_path,
        )


__all__ = [
    "TokenSession",
    "SimplyGoConfig",
    "default_device_id",
    "load_session",
    "save_session",
    "clear_session",
]
