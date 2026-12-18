"""Synchronous Python client for the SimplyGo backend API."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

from .config import (
    SimplyGoConfig,
    TokenSession,
    clear_session,
    load_session,
    save_session,
)
from .exceptions import (
    SimplyGoAuthError,
    SimplyGoHttpError,
    SimplyGoTransportError,
    SimplyGoTwoFactorRequiredError,
)
from .models import (
    AppStatus,
    Card,
    CardDetail,
    CardsOverview,
    CardStatus,
    CardType,
    EWallet,
    EWalletTransactionPage,
    Notification,
    TransactionPage,
    UserProfile,
)
from .transport import HttpResponse, HttpTransport, UrllibTransport

DateLike = date | datetime | str | None

_EXCLUDED_REFRESH_PATHS = frozenset(
    {
        "v1/user/refresh_token",
        "v2/users/login",
        "v1/mobile-otp",
        "v1/email-otp",
    }
)
_APP_STATUS_PATH_RE = re.compile(r"^v1/app/[^/]+/[^/]+/status$")


def _is_refresh_excluded(path: str) -> bool:
    clean = path.lstrip("/").split("?", 1)[0]
    if clean in _EXCLUDED_REFRESH_PATHS:
        return True
    return bool(_APP_STATUS_PATH_RE.match(clean))


def _strip_none(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _strip_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_strip_none(item) for item in value]
    return value


def _parse_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        s = value.strip()
        if not s:
            raise ValueError("Date string must not be empty")
        if re.fullmatch(r"\d{8}", s):
            return datetime.strptime(s, "%Y%m%d").date()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return date.fromisoformat(s)
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
        except ValueError:
            pass
        try:
            return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").date()
        except ValueError as exc:
            raise ValueError(f"Invalid date string {value!r}; expected yyyyMMdd or ISO date") from exc
    raise TypeError(f"Expected date, datetime, or str, got {type(value).__name__}")


def _format_yyyymmdd(value: date | datetime | str) -> str:
    return _parse_date(value).strftime("%Y%m%d")


def _format_opt_yyyymmdd(value: DateLike) -> str | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return _format_yyyymmdd(value)


def _format_tokenized_date(value: DateLike) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().strftime("%Y%m%d")
    if isinstance(value, date):
        return value.strftime("%Y%m%d")
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        if re.fullmatch(r"\d{8}", s):
            tail_year = int(s[4:8])
            head_year = int(s[0:4])
            if 1900 <= tail_year <= 2100:
                return datetime.strptime(s, "%d%m%Y").strftime("%Y%m%d")
            if 1900 <= head_year <= 2100:
                return datetime.strptime(s, "%Y%m%d").strftime("%Y%m%d")
            raise ValueError(f"Invalid tokenized_date string {value!r}")
        return _format_yyyymmdd(s)
    raise TypeError(f"Expected date, datetime, or str, got {type(value).__name__}")


def _resolve_date_range(start_date: DateLike, end_date: DateLike) -> tuple[str, str]:
    resolved_end = date.today() if end_date is None else _parse_date(end_date)
    resolved_start = (
        resolved_end - timedelta(days=30)
        if start_date is None
        else _parse_date(start_date)
    )
    return resolved_start.strftime("%Y%m%d"), resolved_end.strftime("%Y%m%d")


def _resolve_card_type(card_type: CardType | str) -> CardType:
    if isinstance(card_type, CardType):
        return card_type
    normalized = str(card_type).strip().upper()
    try:
        return CardType(normalized)
    except ValueError as exc:
        raise ValueError(f"Unsupported card_type {card_type!r}; expected ABT, CBT, or EMV") from exc


def _extract_error_fields(parsed: Any) -> tuple[str | None, str | None, Any]:
    if not isinstance(parsed, Mapping):
        return None, None, None
    raw_code = parsed["code"] if "code" in parsed else parsed.get("status_code")
    error_code = str(raw_code) if raw_code is not None else None
    raw_message = parsed["message"] if "message" in parsed else parsed.get("status_text")
    error_message = str(raw_message) if raw_message is not None else None
    error_data = parsed.get("data")
    return error_code, error_message, error_data


class SimplyGoClient:
    """Synchronous API client for the SimplyGo backend (https://simplygobff.ezlink.com.sg)."""

    def __init__(
        self,
        config: SimplyGoConfig | None = None,
        *,
        transport: HttpTransport | None = None,
    ) -> None:
        self.config: SimplyGoConfig = SimplyGoConfig() if config is None else config
        self.transport: HttpTransport = UrllibTransport() if transport is None else transport
        self.session: TokenSession = TokenSession(
            access_token=self.config.access_token or "",
            client_id=self.config.client_id or "",
            refresh_token=self.config.refresh_token or "",
        )
        if self.config.token_store_path is not None and self.config.token_store_path.exists():
            stored = load_session(self.config.token_store_path)
            if not self.session.access_token and stored.access_token:
                self.session.access_token = stored.access_token
            if not self.session.client_id and stored.client_id:
                self.session.client_id = stored.client_id
            if not self.session.refresh_token and stored.refresh_token:
                self.session.refresh_token = stored.refresh_token

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        *,
        transport: HttpTransport | None = None,
    ) -> SimplyGoClient:
        """Create a SimplyGoClient configured from environment variables."""
        return cls(SimplyGoConfig.from_env(environ), transport=transport)

    @classmethod
    def from_file(
        cls,
        path: str | Path,
        *,
        transport: HttpTransport | None = None,
    ) -> SimplyGoClient:
        """Create a SimplyGoClient configured from a local JSON or dotenv file."""
        return cls(SimplyGoConfig.from_file(path), transport=transport)

    @classmethod
    def load(
        cls,
        config_file: str | Path | None = None,
        environ: Mapping[str, str] | None = None,
        *,
        transport: HttpTransport | None = None,
    ) -> SimplyGoClient:
        """Create a SimplyGoClient using config_file -> token_store_path -> env precedence."""
        return cls(SimplyGoConfig.load(config_file=config_file, environ=environ), transport=transport)

    def build_headers(
        self,
        extra_headers: Mapping[str, str] | None = None,
    ) -> dict[str, str]:
        """Build required SimplyGo BFF HTTP headers for all requests."""
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json,image/*",
            "X-AUTH-TOKEN": self.session.access_token or "",
            "X-CLIENT-ID": self.session.client_id or "",
            "X-APP-TYPE": self.config.app_type,
            "X-APP-VERSION": self.config.app_version,
            "X-DEVICE-MODEL": self.config.device_model,
            "X-OS-VERSION": self.config.os_version,
        }
        if extra_headers:
            headers.update(extra_headers)
        return headers

    def _build_url(self, path: str, params: Mapping[str, Any] | None = None) -> str:
        base = self.config.base_url.rstrip("/")
        clean_path = path.lstrip("/")
        url = f"{base}/{clean_path}" if clean_path else base
        if params:
            encoded_pairs: list[tuple[str, str]] = []
            for key, val in params.items():
                if val is None:
                    continue
                if isinstance(val, bool):
                    encoded_pairs.append((key, "true" if val else "false"))
                else:
                    encoded_pairs.append((key, str(val)))
            if encoded_pairs:
                url = f"{url}?{urlencode(encoded_pairs)}"
        return url

    def _persist_session(self) -> None:
        if self.config.token_store_path is not None:
            save_session(self.config.token_store_path, self.session)

    def _request_raw(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: Any = None,
        extra_headers: Mapping[str, str] | None = None,
        allow_refresh: bool = True,
    ) -> tuple[HttpResponse, str, str, Any]:
        url = self._build_url(path, params=params)
        payload_bytes: bytes | None = None
        if json_body is not None:
            cleaned = _strip_none(json_body)
            payload_bytes = json.dumps(cleaned).encode("utf-8")

        sent_headers = self.build_headers(extra_headers)
        response = self.transport.request(
            method.upper(),
            url,
            sent_headers,
            body=payload_bytes,
            timeout=self.config.timeout,
        )

        if (
            response.status_code == 401
            and allow_refresh
            and not _is_refresh_excluded(path)
            and bool(self.session.refresh_token and self.session.client_id)
            and sent_headers.get("X-AUTH-TOKEN", "") == self.session.access_token
        ):
            self.refresh_access_token()
            retry_headers = self.build_headers(extra_headers)
            response = self.transport.request(
                method.upper(),
                url,
                retry_headers,
                body=payload_bytes,
                timeout=self.config.timeout,
            )

        raw_text = response.body.decode("utf-8", errors="replace") if response.body else ""
        parsed: Any = None
        json_error: json.JSONDecodeError | None = None
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            json_error = exc

        if not (200 <= response.status_code < 300):
            error_code, error_message, error_data = _extract_error_fields(parsed)
            exc_cls = SimplyGoAuthError if response.status_code == 401 else SimplyGoHttpError
            raise exc_cls(
                status_code=response.status_code,
                url=url,
                error_code=error_code,
                error_message=error_message,
                error_data=error_data,
                raw_body=raw_text,
            )

        if json_error is not None:
            raise SimplyGoTransportError(
                f"Invalid JSON in HTTP {response.status_code} response from {url}: {json_error}"
            ) from json_error

        return response, url, raw_text, parsed

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: Any = None,
        extra_headers: Mapping[str, str] | None = None,
        unwrap_envelope: bool = True,
        allow_refresh: bool = True,
    ) -> Any:
        _, url, _, parsed = self._request_raw(
            method,
            path,
            params=params,
            json_body=json_body,
            extra_headers=extra_headers,
            allow_refresh=allow_refresh,
        )
        if not unwrap_envelope:
            return parsed
        if not isinstance(parsed, Mapping):
            raise SimplyGoTransportError(
                f"Expected JSON object envelope from {url}, got {type(parsed).__name__}"
            )
        return parsed.get("data")

    # ------------------------------------------------------------------
    # Authentication & Session
    # ------------------------------------------------------------------

    def login(
        self,
        mobile_or_email: str | None = None,
        password: str | None = None,
        *,
        pin_code: str | None = None,
    ) -> UserProfile:
        """Authenticate with mobile/email, password, and optional 2FA OTP pin_code."""
        resolved_user = (
            mobile_or_email if mobile_or_email is not None else self.config.mobile_or_email
        )
        if not resolved_user or not str(resolved_user).strip():
            raise SimplyGoAuthError("mobile_or_email is required for login")

        resolved_password = password if password is not None else self.config.password
        if not resolved_password:
            raise SimplyGoAuthError("password is required for login")

        resolved_pin = pin_code if pin_code is not None else self.config.pin_code
        if isinstance(resolved_pin, str):
            resolved_pin = resolved_pin.strip() or None

        payload = {
            "mobile_or_email": str(resolved_user).strip(),
            "password": resolved_password,
            "device_id": self.config.device_id,
            "device_name": self.config.device_name,
            "pin_code": resolved_pin,
        }

        try:
            data = self._request(
                "POST",
                "v2/users/login",
                json_body=payload,
                allow_refresh=False,
            )
        except SimplyGoHttpError as exc:
            if exc.error_code in {"E412", "E451"}:
                self.session = TokenSession()
                temp_client_id = (
                    exc.error_data if isinstance(exc.error_data, str) and exc.error_data else None
                )
                raise SimplyGoTwoFactorRequiredError(
                    challenge_code=exc.error_code,
                    temp_client_id=temp_client_id,
                    status_code=exc.status_code,
                    url=exc.url,
                    error_code=exc.error_code,
                    error_message=exc.error_message,
                    error_data=exc.error_data,
                    raw_body=exc.raw_body,
                ) from exc
            raise

        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Login response missing user profile data object")

        user = UserProfile.from_dict(data)
        has_tokens = bool(user.access_token and user.client_id)
        needs_tfa = (
            not user.is_ezl3_user
            or (user.tfa and resolved_pin is None)
            or (user.tfa and not has_tokens)
        )
        if needs_tfa:
            self.session = TokenSession()
            raise SimplyGoTwoFactorRequiredError(
                challenge_code="TFA",
                temp_client_id=user.client_id or None,
                user=user,
                status_code=200,
                url=self._build_url("v2/users/login"),
            )

        if not has_tokens:
            self.session = TokenSession()
            raise SimplyGoAuthError("Login succeeded without access_token or client_id")

        self.session = TokenSession(
            access_token=user.access_token,
            client_id=user.client_id,
            refresh_token=user.refresh_token,
        )
        self._persist_session()
        return user

    def send_mobile_otp(self, mobile: str) -> None:
        """Request a mobile SMS OTP challenge code."""
        self._request(
            "POST",
            "v1/mobile-otp",
            json_body={"mobile": mobile},
            allow_refresh=False,
        )

    def send_email_otp(self, email: str, *, check_availability: bool = False) -> None:
        """Request an email OTP challenge code."""
        self._request(
            "POST",
            "v1/email-otp",
            json_body={"email": email, "check_availability": check_availability},
            allow_refresh=False,
        )

    def refresh_access_token(self) -> TokenSession:
        """Refresh the current access token using client_id and refresh_token."""
        if not self.session.client_id or not self.session.refresh_token:
            raise SimplyGoAuthError(
                "Cannot refresh access token without client_id and refresh_token"
            )

        url = self._build_url("v1/user/refresh_token")
        payload_bytes = json.dumps(
            {
                "access_token": self.session.access_token or "",
                "client_id": self.session.client_id,
                "refresh_token": self.session.refresh_token,
            }
        ).encode("utf-8")

        response = self.transport.request(
            "POST",
            url,
            self.build_headers(),
            body=payload_bytes,
            timeout=self.config.timeout,
        )
        raw_text = response.body.decode("utf-8", errors="replace") if response.body else ""
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise SimplyGoAuthError(
                f"Invalid JSON in token refresh response: {exc}",
                status_code=response.status_code,
                url=url,
                raw_body=raw_text,
            ) from exc

        error_code, error_message, error_data = _extract_error_fields(parsed)
        if not (200 <= response.status_code < 300):
            raise SimplyGoAuthError(
                status_code=response.status_code,
                url=url,
                error_code=error_code,
                error_message=error_message,
                error_data=error_data,
                raw_body=raw_text,
            )

        if not isinstance(parsed, Mapping):
            raise SimplyGoAuthError(
                "Refresh response was not a JSON object",
                status_code=response.status_code,
                url=url,
                raw_body=raw_text,
            )

        data = parsed.get("data")
        new_token = data.get("access_token") if isinstance(data, Mapping) else None
        if not isinstance(new_token, str) or not new_token.strip():
            raise SimplyGoAuthError(
                "Refresh response missing non-empty data.access_token",
                status_code=response.status_code,
                url=url,
                error_code=error_code,
                error_message=error_message,
                error_data=error_data,
                raw_body=raw_text,
            )

        self.session.access_token = new_token.strip()
        self._persist_session()
        return self.session

    def ensure_authenticated(self) -> TokenSession:
        """Ensure an authenticated TokenSession via tokens, refresh, or login."""
        if self.session.is_authenticated:
            return self.session
        if self.session.refresh_token and self.session.client_id:
            return self.refresh_access_token()
        if self.config.mobile_or_email and self.config.password:
            self.login(pin_code=self.config.pin_code)
            return self.session
        raise SimplyGoAuthError(
            "No authenticated session, refresh credentials, or login credentials available"
        )

    def verify_session_validity(self) -> Any:
        """Check current session validity (GET session_validity)."""
        return self._request("GET", "session_validity", unwrap_envelope=False)

    def logout(self) -> None:
        """Log out current session on backend, clear in-memory session and token store."""
        self._request("POST", "v1/user/logout")
        self.session = TokenSession()
        if self.config.token_store_path is not None:
            clear_session(self.config.token_store_path)

    # ------------------------------------------------------------------
    # App & User Profile
    # ------------------------------------------------------------------

    def get_app_status(
        self,
        app_type: str = "android",
        version_no: str | None = None,
    ) -> AppStatus:
        """Fetch SimplyGo app status and minimum/latest version metadata."""
        resolved_version = version_no if version_no is not None else self.config.app_version
        path = f"v1/app/{quote(app_type, safe='')}/{quote(resolved_version, safe='')}/status"
        data = self._request("GET", path)
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for app status data")
        return AppStatus.from_dict(data)

    def get_profile(self) -> UserProfile:
        """Fetch the authenticated user's profile."""
        data = self._request("GET", "v1/users/profile")
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for user profile data")
        return UserProfile.from_dict(data)

    # ------------------------------------------------------------------
    # Cards & Balances
    # ------------------------------------------------------------------

    def get_cards_v2(self) -> CardsOverview:
        """Fetch user cards overview via GET v2/cards (CardEntityResponseV2)."""
        response, url, raw_text, parsed = self._request_raw("GET", "v2/cards")
        if not isinstance(parsed, Mapping):
            raise SimplyGoTransportError(
                f"Expected JSON object from {url}, got {type(parsed).__name__}"
            )
        overview = CardsOverview.from_dict(parsed)
        if overview.error or (overview.code is not None and str(overview.code) not in {"200", ""}):
            raise SimplyGoHttpError(
                status_code=response.status_code,
                url=url,
                error_code=overview.code,
                error_message=overview.message,
                error_data=overview.error if overview.error else parsed.get("data"),
                raw_body=raw_text,
            )
        return overview

    def get_cards(self) -> list[Card]:
        """Fetch user cards list via GET v1/cards."""
        data = self._request("GET", "v1/cards")
        if data is None:
            return []
        if not isinstance(data, list):
            raise SimplyGoTransportError(
                f"Expected list of cards from v1/cards, got {type(data).__name__}"
            )
        return [Card.from_dict(item) for item in data]

    def get_card_detail(
        self,
        can: str,
        *,
        card_type: CardType | str = CardType.ABT,
        force_fetching: bool = True,
    ) -> CardDetail:
        """Fetch detailed card info and legacy transactions via GET v1/card/detail."""
        resolved_type = _resolve_card_type(card_type)
        data = self._request(
            "GET",
            "v1/card/detail",
            params={
                "can": can,
                "card_type": resolved_type.value,
                "force_fetching": force_fetching,
            },
        )
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for card detail data")
        return CardDetail.from_dict(data)

    def get_card_status(self, can: str, *, version: int = 2) -> CardStatus:
        """Fetch card status via GET v2/card/{can}/status or v1/card/{can}/status."""
        if version not in (1, 2):
            raise ValueError(f"Unsupported card status API version: {version!r}; expected 1 or 2")
        path = f"v{version}/card/{quote(can, safe='')}/status"
        data = self._request("GET", path)
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for card status data")
        return CardStatus.from_dict(data)

    def get_atu_info(self, can: str) -> dict[str, Any]:
        """Fetch Auto Top-Up (ATU) configuration for a card via GET v1/card/atu."""
        data = self._request("GET", "v1/card/atu", params={"can": can})
        if data is None:
            return {}
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for ATU info data")
        return dict(data)

    def get_abt_atu_status(self, can: str) -> dict[str, Any]:
        """Fetch ABT Auto Top-Up status via GET v1/card/abt/atu_status."""
        data = self._request("GET", "v1/card/abt/atu_status", params={"can": can})
        if data is None:
            return {}
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for ABT ATU status data")
        return dict(data)

    # ------------------------------------------------------------------
    # Card Transactions (V5)
    # ------------------------------------------------------------------

    def get_abt_transactions(
        self,
        can: str,
        *,
        start_date: DateLike = None,
        end_date: DateLike = None,
        card_created_date: DateLike = None,
        last_txn_date: DateLike = None,
        tokenized_date: DateLike = None,
        fetch_all: bool | None = None,
    ) -> TransactionPage:
        """Fetch a page of ABT card transactions (POST v5/abt/{canId}/transactions)."""
        start_str, end_str = _resolve_date_range(start_date, end_date)
        payload = {
            "start_date": start_str,
            "end_date": end_str,
            "card_created_date": _format_opt_yyyymmdd(card_created_date),
            "last_txn_date": _format_opt_yyyymmdd(last_txn_date),
            "tokenized_date": _format_tokenized_date(tokenized_date),
            "fetch_all": fetch_all,
        }
        data = self._request(
            "POST",
            f"v5/abt/{quote(can, safe='')}/transactions",
            json_body=payload,
        )
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for ABT transactions data")
        return TransactionPage.from_dict(data)

    def get_cbt_transactions(
        self,
        can: str,
        *,
        start_date: DateLike = None,
        end_date: DateLike = None,
    ) -> TransactionPage:
        """Fetch a page of CBT card transactions (POST v5/cbt/{canId}/transactions)."""
        start_str, end_str = _resolve_date_range(start_date, end_date)
        data = self._request(
            "POST",
            f"v5/cbt/{quote(can, safe='')}/transactions",
            json_body={"start_date": start_str, "end_date": end_str},
        )
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for CBT transactions data")
        return TransactionPage.from_dict(data)

    def get_emv_transactions(
        self,
        lta_token: str,
        *,
        start_date: DateLike = None,
        end_date: DateLike = None,
    ) -> TransactionPage:
        """Fetch a page of EMV/bank-card transactions (POST v5/emv/{ltaToken}/transactions)."""
        start_str, end_str = _resolve_date_range(start_date, end_date)
        data = self._request(
            "POST",
            f"v5/emv/{quote(lta_token, safe='')}/transactions",
            json_body={"start_date": start_str, "end_date": end_str},
        )
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for EMV transactions data")
        return TransactionPage.from_dict(data)

    def get_card_transactions(
        self,
        card: Card,
        *,
        start_date: DateLike = None,
        end_date: DateLike = None,
        fetch_all: bool | None = None,
    ) -> TransactionPage:
        """Fetch V5 transactions for a Card, dispatching by card.resolved_card_type."""
        kind = card.resolved_card_type
        if kind == CardType.CBT:
            return self.get_cbt_transactions(
                card.can,
                start_date=start_date,
                end_date=end_date,
            )
        if kind == CardType.EMV:
            return self.get_emv_transactions(
                card.can,
                start_date=start_date,
                end_date=end_date,
            )
        return self.get_abt_transactions(
            card.can,
            start_date=start_date,
            end_date=end_date,
            card_created_date=card.created_at,
            last_txn_date=card.last_txn_at,
            tokenized_date=card.tokenized_date,
            fetch_all=fetch_all,
        )

    def iter_card_transactions(
        self,
        card_or_can: Card | str,
        *,
        card_type: CardType | str | None = None,
        start_date: DateLike = None,
        end_date: DateLike = None,
        card_created_date: DateLike = None,
        last_txn_date: DateLike = None,
        tokenized_date: DateLike = None,
        fetch_all: bool | None = None,
        max_pages: int = 10,
    ) -> Iterator[TransactionPage]:
        """Iterate paginated V5 transaction pages using next_query_detail cursors."""
        if max_pages <= 0:
            return

        if isinstance(card_or_can, Card):
            can = card_or_can.can
            resolved_type = (
                _resolve_card_type(card_type)
                if card_type is not None
                else card_or_can.resolved_card_type
            )
            cur_created = (
                card_created_date if card_created_date is not None else card_or_can.created_at
            )
            cur_last_txn = (
                last_txn_date if last_txn_date is not None else card_or_can.last_txn_at
            )
            cur_tokenized = (
                tokenized_date if tokenized_date is not None else card_or_can.tokenized_date
            )
        else:
            can = card_or_can
            resolved_type = (
                _resolve_card_type(card_type) if card_type is not None else CardType.ABT
            )
            cur_created = card_created_date
            cur_last_txn = last_txn_date
            cur_tokenized = tokenized_date

        cur_start: DateLike = start_date
        cur_end: DateLike = end_date
        cur_fetch_all = fetch_all
        seen_cursors: set[tuple[str, str]] = set()

        for _ in range(max_pages):
            resolved_pair = _resolve_date_range(cur_start, cur_end)
            seen_cursors.add(resolved_pair)

            if resolved_type == CardType.CBT:
                page = self.get_cbt_transactions(
                    can,
                    start_date=resolved_pair[0],
                    end_date=resolved_pair[1],
                )
            elif resolved_type == CardType.EMV:
                page = self.get_emv_transactions(
                    can,
                    start_date=resolved_pair[0],
                    end_date=resolved_pair[1],
                )
            else:
                page = self.get_abt_transactions(
                    can,
                    start_date=resolved_pair[0],
                    end_date=resolved_pair[1],
                    card_created_date=cur_created,
                    last_txn_date=cur_last_txn,
                    tokenized_date=cur_tokenized,
                    fetch_all=cur_fetch_all,
                )

            yield page

            nq = page.next_query_detail
            if nq is None:
                break
            next_start_raw = (nq.start_date or "").strip()
            next_end_raw = (nq.end_date or "").strip()
            if not next_start_raw or not next_end_raw:
                break

            next_cursor = (_format_yyyymmdd(next_start_raw), _format_yyyymmdd(next_end_raw))
            if next_cursor in seen_cursors:
                break

            cur_start = next_cursor[0]
            cur_end = next_cursor[1]
            if nq.card_created_date is not None:
                cur_created = nq.card_created_date
            if nq.last_txn_date is not None:
                cur_last_txn = nq.last_txn_date
            if nq.tokenized_date is not None:
                cur_tokenized = nq.tokenized_date
            if nq.fetch_all is not None:
                cur_fetch_all = nq.fetch_all

    # ------------------------------------------------------------------
    # E-Wallets
    # ------------------------------------------------------------------

    def get_ewallets(self) -> list[EWallet]:
        """Fetch all SimplyGo e-wallets (GET v1/ewallets)."""
        data = self._request("GET", "v1/ewallets")
        if data is None:
            return []
        if not isinstance(data, list):
            raise SimplyGoTransportError(
                f"Expected list of e-wallets from v1/ewallets, got {type(data).__name__}"
            )
        return [EWallet.from_dict(item) for item in data]

    def get_ewallet(self, ewallet_id: str) -> EWallet:
        """Fetch a single e-wallet by ID (GET v1/ewallet/{ewallet_id})."""
        data = self._request("GET", f"v1/ewallet/{quote(ewallet_id, safe='')}")
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for e-wallet data")
        return EWallet.from_dict(data)

    def get_ewallet_transactions(
        self,
        ewallet_id: str,
        *,
        start_date: DateLike = None,
        end_date: DateLike = None,
        filter: str | None = None,
        page_no: int = 1,
        page_size: int = 20,
        from_date: DateLike = None,
        to_date: DateLike = None,
    ) -> EWalletTransactionPage:
        """Fetch paginated e-wallet transactions (POST v1/ewallet/{ewallet_id}/transactions)."""
        payload = {
            "start_date": _format_opt_yyyymmdd(start_date),
            "end_date": _format_opt_yyyymmdd(end_date),
            "filter": filter,
            "pagination": {
                "page_no": page_no,
                "page_size": page_size,
                "from_date": _format_opt_yyyymmdd(from_date),
                "to_date": _format_opt_yyyymmdd(to_date),
            },
        }
        data = self._request(
            "POST",
            f"v1/ewallet/{quote(ewallet_id, safe='')}/transactions",
            json_body=payload,
        )
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for e-wallet transactions data")
        return EWalletTransactionPage.from_dict(data)

    # ------------------------------------------------------------------
    # Notifications
    # ------------------------------------------------------------------

    def get_unread_notification_count(self, client_id: str | None = None) -> int:
        """Fetch unread notification count for client_id."""
        resolved_client_id = client_id if client_id is not None else self.session.client_id
        if not resolved_client_id:
            raise SimplyGoAuthError("client_id is required to fetch unread notification count")
        data = self._request(
            "GET",
            f"v1/notification-center/users/{quote(resolved_client_id, safe='')}/unread-count",
        )
        if data is None:
            return 0
        if not isinstance(data, Mapping):
            raise SimplyGoTransportError("Expected JSON object for unread notification count")
        raw_count = data.get("unread_count", 0)
        return int(raw_count) if raw_count is not None else 0

    def get_latest_notifications(self, client_id: str | None = None) -> list[Notification]:
        """Fetch latest notifications for client_id."""
        resolved_client_id = client_id if client_id is not None else self.session.client_id
        if not resolved_client_id:
            raise SimplyGoAuthError("client_id is required to fetch latest notifications")
        data = self._request(
            "GET",
            f"v1/notification-center/users/{quote(resolved_client_id, safe='')}/latest-notifications",
        )
        if data is None:
            return []
        if not isinstance(data, list):
            raise SimplyGoTransportError(
                f"Expected list of notifications, got {type(data).__name__}"
            )
        return [Notification.from_dict(item) for item in data]


__all__ = ["SimplyGoClient"]
