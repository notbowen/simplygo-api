"""Exception hierarchy for the SimplyGo API client."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .models import UserProfile


class SimplyGoError(Exception):
    """Base exception for all SimplyGo client errors."""


class SimplyGoConfigError(SimplyGoError, ValueError):
    """Raised when configuration, credentials, or token store files are invalid."""


class SimplyGoTransportError(SimplyGoError):
    """Raised on network, DNS, TLS, timeout, or invalid JSON transport failures."""


class SimplyGoHttpError(SimplyGoError):
    """Raised when the SimplyGo API returns an HTTP or envelope-level error."""

    def __init__(
        self,
        message: str = "",
        *,
        status_code: int = 0,
        url: str = "",
        error_code: str | None = None,
        error_message: str | None = None,
        error_data: Any = None,
        raw_body: str = "",
    ) -> None:
        self.status_code = status_code
        self.url = url
        self.error_code = error_code
        self.error_message = error_message
        self.error_data = error_data
        self.raw_body = raw_body

        if not message:
            parts: list[str] = []
            if status_code:
                parts.append(f"HTTP {status_code}")
            if error_code:
                parts.append(f"[{error_code}]")
            if error_message:
                parts.append(error_message)
            elif url:
                parts.append(f"request to {url} failed")
            else:
                parts.append("SimplyGo API request failed")
            message = " ".join(parts)

        super().__init__(message)


class SimplyGoAuthError(SimplyGoHttpError):
    """Raised on authentication failures, HTTP 401, refresh failure, or missing credentials."""


class SimplyGoTwoFactorRequiredError(SimplyGoHttpError):
    """Raised when login requires an OTP / two-factor verification code."""

    def __init__(
        self,
        message: str = "",
        *,
        challenge_code: str | None = None,
        temp_client_id: str | None = None,
        user: UserProfile | Any | None = None,
        status_code: int = 0,
        url: str = "",
        error_code: str | None = None,
        error_message: str | None = None,
        error_data: Any = None,
        raw_body: str = "",
    ) -> None:
        self.challenge_code = challenge_code
        self.temp_client_id = temp_client_id
        self.user = user
        if not message:
            code_label = challenge_code or error_code or "TFA"
            message = f"Two-factor / OTP verification required ({code_label})"
        super().__init__(
            message,
            status_code=status_code,
            url=url,
            error_code=error_code,
            error_message=error_message,
            error_data=error_data,
            raw_body=raw_body,
        )


__all__ = [
    "SimplyGoError",
    "SimplyGoConfigError",
    "SimplyGoTransportError",
    "SimplyGoHttpError",
    "SimplyGoAuthError",
    "SimplyGoTwoFactorRequiredError",
]
