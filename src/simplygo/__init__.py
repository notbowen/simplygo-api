"""Unofficial zero-dependency Python client library for the SimplyGo backend API."""

from __future__ import annotations

from .client import SimplyGoClient
from .config import (
    SimplyGoConfig,
    TokenSession,
    clear_session,
    default_device_id,
    load_session,
    save_session,
)
from .exceptions import (
    SimplyGoAuthError,
    SimplyGoConfigError,
    SimplyGoError,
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
    CardTransaction,
    CardType,
    EWallet,
    EWalletTransaction,
    EWalletTransactionPage,
    LegacyTransaction,
    Notification,
    TransactionDayGroup,
    TransactionNextQuery,
    TransactionPage,
    TransactionTrip,
    UserProfile,
)
from .transport import HttpResponse, HttpTransport, UrllibTransport

__all__ = [
    "SimplyGoClient",
    "SimplyGoConfig",
    "TokenSession",
    "default_device_id",
    "load_session",
    "save_session",
    "clear_session",
    "HttpResponse",
    "HttpTransport",
    "UrllibTransport",
    "SimplyGoError",
    "SimplyGoConfigError",
    "SimplyGoTransportError",
    "SimplyGoHttpError",
    "SimplyGoAuthError",
    "SimplyGoTwoFactorRequiredError",
    "CardType",
    "AppStatus",
    "UserProfile",
    "Card",
    "CardsOverview",
    "CardStatus",
    "LegacyTransaction",
    "CardDetail",
    "TransactionTrip",
    "CardTransaction",
    "TransactionDayGroup",
    "TransactionNextQuery",
    "TransactionPage",
    "EWallet",
    "EWalletTransaction",
    "EWalletTransactionPage",
    "Notification",
]
