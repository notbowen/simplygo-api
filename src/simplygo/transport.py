"""HTTP transport abstraction and stdlib urllib implementation."""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from .exceptions import SimplyGoTransportError


@dataclass
class HttpResponse:
    """Normalized HTTP response returned by an HttpTransport."""

    status_code: int
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""


@runtime_checkable
class HttpTransport(Protocol):
    """Protocol for synchronous HTTP transport backends."""

    def request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None = None,
        timeout: float = 30.0,
    ) -> HttpResponse:
        """Execute an HTTP request and return an HttpResponse."""


class UrllibTransport:
    """Zero-dependency HTTP transport backed by Python stdlib urllib.request."""

    def request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None = None,
        timeout: float = 30.0,
    ) -> HttpResponse:
        req = urllib.request.Request(
            url=url,
            data=body,
            headers=dict(headers),
            method=method.upper(),
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status_code = resp.getcode()
                if status_code is None:
                    status_code = getattr(resp, "status", 200)
                resp_headers = dict(resp.headers.items()) if resp.headers else {}
                resp_body = resp.read() or b""
                return HttpResponse(
                    status_code=int(status_code),
                    headers=resp_headers,
                    body=resp_body,
                )
        except urllib.error.HTTPError as exc:
            try:
                err_headers = dict(exc.headers.items()) if exc.headers else {}
                err_body = exc.read() or b""
                return HttpResponse(
                    status_code=int(exc.code),
                    headers=err_headers,
                    body=err_body,
                )
            except (TimeoutError, OSError) as read_exc:
                raise SimplyGoTransportError(
                    f"Failed reading HTTP {exc.code} error body from {method.upper()} {url}: {read_exc}"
                ) from read_exc
            finally:
                close_fn = getattr(exc, "close", None)
                if callable(close_fn):
                    close_fn()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise SimplyGoTransportError(
                f"HTTP transport error for {method.upper()} {url}: {exc}"
            ) from exc


__all__ = [
    "HttpResponse",
    "HttpTransport",
    "UrllibTransport",
]
