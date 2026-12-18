"""Typed data models for SimplyGo API responses."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


def _as_dict(data: Mapping[str, Any] | None) -> dict[str, Any]:
    if data is None:
        return {}
    if not isinstance(data, Mapping):
        raise TypeError(f"Expected mapping, got {type(data).__name__}")
    return dict(data)


def _as_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _as_str_default(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def _as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes"}:
            return True
        if lowered in {"false", "0", "no", ""}:
            return False
    return bool(value)


def _as_opt_bool(value: Any) -> bool | None:
    if value is None:
        return None
    return _as_bool(value)


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            return int(stripped)
        except ValueError:
            return None
    return None


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            return float(stripped)
        except ValueError:
            return None
    return None


def _as_mapping_list(value: Any) -> list[Mapping[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, Mapping)]


class CardType(str, Enum):
    """Supported SimplyGo transit card backend types."""

    ABT = "ABT"
    CBT = "CBT"
    EMV = "EMV"


@dataclass(frozen=True)
class AppStatus:
    """Response payload for GET v1/app/{app_type}/{version_no}/status."""

    ezl_tl_merged: bool = False
    force_update: bool = False
    normal_update: bool = False
    latest_version: str = ""
    update_desc: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> AppStatus:
        raw = _as_dict(data)
        return cls(
            ezl_tl_merged=_as_bool(raw.get("ezl_tl_merged")),
            force_update=_as_bool(raw.get("force_update")),
            normal_update=_as_bool(raw.get("normal_update")),
            latest_version=_as_str_default(raw.get("latest_version")),
            update_desc=_as_str_default(raw.get("update_desc")),
            raw=raw,
        )


@dataclass(frozen=True)
class UserProfile:
    """User entity returned by login and GET v1/users/profile."""

    client_id: str = ""
    access_token: str = ""
    refresh_token: str = ""
    email: str | None = None
    mobile_number: str | None = None
    nric_fin: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    birthday: str | None = None
    address: str | None = None
    postal_code: str | None = None
    tfa: bool = False
    is_ezl3_user: bool = False
    kyc_myinfo: bool = False
    card_protection: bool = False
    marketing_flag: bool = False
    abt_transaction_notification_flag: bool = False
    mobile_overwritten: bool = False
    fwd_email: bool = False
    fwd_sms: bool = False
    fwd_phone: bool = False
    device_id: str | None = None
    device_name: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> UserProfile:
        raw = _as_dict(data)
        return cls(
            client_id=_as_str_default(raw.get("client_id")),
            access_token=_as_str_default(raw.get("access_token")),
            refresh_token=_as_str_default(raw.get("refresh_token")),
            email=_as_str(raw.get("email")),
            mobile_number=_as_str(raw.get("mobile_number")),
            nric_fin=_as_str(raw.get("nric_fin")),
            first_name=_as_str(raw.get("first_name")),
            last_name=_as_str(raw.get("last_name")),
            birthday=_as_str(raw.get("birthday")),
            address=_as_str(raw.get("address")),
            postal_code=_as_str(raw.get("postal_code")),
            tfa=_as_bool(raw.get("tfa")),
            is_ezl3_user=_as_bool(raw.get("is_ezl3_user")),
            kyc_myinfo=_as_bool(raw.get("kyc_myinfo")),
            card_protection=_as_bool(raw.get("card_protection")),
            marketing_flag=_as_bool(raw.get("marketing_flag")),
            abt_transaction_notification_flag=_as_bool(
                raw.get("abt_transaction_notification_flag")
            ),
            mobile_overwritten=_as_bool(raw.get("mobile_overwritten")),
            fwd_email=_as_bool(raw.get("fwd_email")),
            fwd_sms=_as_bool(raw.get("fwd_sms")),
            fwd_phone=_as_bool(raw.get("fwd_phone")),
            device_id=_as_str(raw.get("device_id")),
            device_name=_as_str(raw.get("device_name")),
            raw=raw,
        )


@dataclass(frozen=True)
class Card:
    """Transit card entity (CardEntity) from v1/cards, v2/cards, and v1/card/detail."""

    can: str = ""
    card_name: str | None = None
    card_type: str | None = None
    card_type_id: int | None = None
    pg_card_type_id: int | None = None
    type: str | None = None
    balance: str | None = None
    available_balance: str | None = None
    balance_status: str | None = None
    card_status: str | None = None
    card_status_desc: str | None = None
    status_category: str | None = None
    status_message: str | None = None
    auto_top_up: bool = False
    atu_status: str | None = None
    topup_amount: int | None = None
    belongs_to_user: bool = False
    expired: bool = False
    expiry_date: str | None = None
    added_date: str | None = None
    created_at: str | None = None
    last_txn_at: str | None = None
    tokenized_date: str | None = None
    is_tokenized: bool = False
    is_temporary: bool = False
    is_nfc_sim_can: bool = False
    is_pbw_transit: bool | None = None
    masked_pan: str | None = None
    related_bank_card: str | None = None
    requires_pg_consent: bool = False
    tappable: bool = False
    estimated_fare: str | None = None
    error_code: str | None = None
    case_subtype: str | None = None
    report_date: str | None = None
    sync_status: int | None = None
    sync_start_at: str | None = None
    unfinished_paylah_msg_id: str | None = None
    profile_type: dict[str, Any] | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def resolved_card_type(self) -> CardType:
        """Resolve CardType mirroring CardEntityExtensionKt.r."""
        kind = (self.type or "").strip().upper()
        if kind == CardType.CBT.value:
            return CardType.CBT
        if kind == CardType.EMV.value:
            return CardType.EMV
        return CardType.ABT

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Card:
        raw = _as_dict(data)
        profile_raw = raw.get("profile_type")
        profile_type = dict(profile_raw) if isinstance(profile_raw, Mapping) else None
        sync_start_raw = raw.get("sync_start_at")
        if isinstance(sync_start_raw, Mapping):
            sync_start_at = _as_str(sync_start_raw.get("value"))
        else:
            sync_start_at = _as_str(sync_start_raw)

        return cls(
            can=_as_str_default(raw.get("can")),
            card_name=_as_str(raw.get("card_name")),
            card_type=_as_str(raw.get("card_type")),
            card_type_id=_as_int(raw.get("card_type_id")),
            pg_card_type_id=_as_int(raw.get("pg_card_type_id")),
            type=_as_str(raw.get("type")),
            balance=_as_str(raw.get("balance")),
            available_balance=_as_str(raw.get("available_balance")),
            balance_status=_as_str(raw.get("balance_status")),
            card_status=_as_str(raw.get("card_status")),
            card_status_desc=_as_str(raw.get("card_status_desc")),
            status_category=_as_str(raw.get("status_category")),
            status_message=_as_str(raw.get("status_message")),
            auto_top_up=_as_bool(raw.get("auto_top_up")),
            atu_status=_as_str(raw.get("atu_status")),
            topup_amount=_as_int(raw.get("topup_amount")),
            belongs_to_user=_as_bool(raw.get("belongs_to_user")),
            expired=_as_bool(raw.get("expired")),
            expiry_date=_as_str(raw.get("expiry_date")),
            added_date=_as_str(raw.get("added_date")),
            created_at=_as_str(raw.get("created_at")),
            last_txn_at=_as_str(raw.get("last_txn_at")),
            tokenized_date=_as_str(raw.get("tokenized_date")),
            is_tokenized=_as_bool(raw.get("is_tokenized")),
            is_temporary=_as_bool(raw.get("is_temporary")),
            is_nfc_sim_can=_as_bool(raw.get("is_nfc_sim_can")),
            is_pbw_transit=_as_opt_bool(raw.get("is_pbw_transit")),
            masked_pan=_as_str(raw.get("masked_pan")),
            related_bank_card=_as_str(raw.get("related_bank_card")),
            requires_pg_consent=_as_bool(raw.get("requires_pg_consent")),
            tappable=_as_bool(raw.get("tappable")),
            estimated_fare=_as_str(raw.get("estimated_fare")),
            error_code=_as_str(raw.get("error_code")),
            case_subtype=_as_str(raw.get("case_subtype")),
            report_date=_as_str(raw.get("report_date")),
            sync_status=_as_int(raw.get("sync_status")),
            sync_start_at=sync_start_at,
            unfinished_paylah_msg_id=_as_str(raw.get("unfinished_paylah_msg_id")),
            profile_type=profile_type,
            raw=raw,
        )


@dataclass(frozen=True)
class CardsOverview:
    """Response payload for GET v2/cards (CardEntityResponseV2)."""

    all_cards: list[Card] = field(default_factory=list)
    success: list[Card] = field(default_factory=list)
    failed: list[Card] = field(default_factory=list)
    code: str | None = None
    message: str | None = None
    error: list[Any] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CardsOverview:
        raw = _as_dict(data)
        payload = raw.get("data")
        card_data = payload if isinstance(payload, Mapping) else raw
        error_raw = raw.get("error")
        error = list(error_raw) if isinstance(error_raw, list) else ([] if error_raw is None else [error_raw])
        return cls(
            all_cards=[Card.from_dict(c) for c in _as_mapping_list(card_data.get("all_cards"))],
            success=[Card.from_dict(c) for c in _as_mapping_list(card_data.get("success"))],
            failed=[Card.from_dict(c) for c in _as_mapping_list(card_data.get("failed"))],
            code=_as_str(raw.get("code")),
            message=_as_str(raw.get("message")),
            error=error,
            raw=raw,
        )


@dataclass(frozen=True)
class CardStatus:
    """Card status payload from GET v2/card/{can}/status and v1/card/{can}/status."""

    expired: bool = False
    requires_pg_consent: bool | None = None
    status_category: str | None = None
    status_message: str | None = None
    type: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CardStatus:
        raw = _as_dict(data)
        return cls(
            expired=_as_bool(raw.get("expired")),
            requires_pg_consent=_as_opt_bool(raw.get("requires_pg_consent")),
            status_category=_as_str(raw.get("status_category")),
            status_message=_as_str(raw.get("status_message")),
            type=_as_str(raw.get("type")),
            raw=raw,
        )


@dataclass(frozen=True)
class LegacyTransaction:
    """Legacy transaction item (TransactionEntity) inside CardDetail."""

    ptc: str | None = None
    acquirer_id: str | None = None
    agent_id: str | None = None
    txn_amt: float | None = None
    autoload_amt: float | None = None
    autoload_disable_sent: str | None = None
    txn_datetime: str | None = None
    display_txn_amt: str | None = None
    display_txn_datetime: str | None = None
    merchant_name: str | None = None
    message_type: str | None = None
    rem_value: float | None = None
    txn_category: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LegacyTransaction:
        raw = _as_dict(data)
        return cls(
            ptc=_as_str(raw.get("ptc")),
            acquirer_id=_as_str(raw.get("acquirer_id")),
            agent_id=_as_str(raw.get("agent_id")),
            txn_amt=_as_float(raw.get("txn_amt")),
            autoload_amt=_as_float(raw.get("autoload_amt")),
            autoload_disable_sent=_as_str(raw.get("autoload_disable_sent")),
            txn_datetime=_as_str(raw.get("txn_datetime")),
            display_txn_amt=_as_str(raw.get("display_txn_amt")),
            display_txn_datetime=_as_str(raw.get("display_txn_datetime")),
            merchant_name=_as_str(raw.get("merchant_name")),
            message_type=_as_str(raw.get("message_type")),
            rem_value=_as_float(raw.get("rem_value")),
            txn_category=_as_str(raw.get("txn_category")),
            raw=raw,
        )


@dataclass(frozen=True)
class CardDetail:
    """Detailed card response (CardDetailEntity) from GET v1/card/detail."""

    amount: str | None = None
    atu_status: str | None = None
    atu_arn: str | None = None
    card_info: Card | None = None
    card_transactions: list[LegacyTransaction] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CardDetail:
        raw = _as_dict(data)
        atu_raw = raw.get("atu_status")
        if isinstance(atu_raw, Mapping):
            atu_status = _as_str(atu_raw.get("atu_status"))
            atu_arn = _as_str(atu_raw.get("arn"))
        else:
            atu_status = _as_str(atu_raw)
            atu_arn = None

        card_info_raw = raw.get("card_info")
        card_info = Card.from_dict(card_info_raw) if isinstance(card_info_raw, Mapping) else None

        return cls(
            amount=_as_str(raw.get("amount")),
            atu_status=atu_status,
            atu_arn=atu_arn,
            card_info=card_info,
            card_transactions=[
                LegacyTransaction.from_dict(item)
                for item in _as_mapping_list(raw.get("card_transactions"))
            ],
            raw=raw,
        )


@dataclass(frozen=True)
class TransactionTrip:
    """Trip leg inside a v5 card transaction (TransactionTripV5)."""

    bus_direction: str | None = None
    bus_service_no: str | None = None
    claimable_transaction: bool | None = None
    discount: float | None = None
    entry_location_id: int | None = None
    entry_location_name: str | None = None
    entry_transaction_date: str | None = None
    exit_location_id: int | None = None
    exit_location_name: str | None = None
    exit_transaction_date: str | None = None
    fare: str | None = None
    is_claimable_transaction: bool | None = None
    mcc_description: str | None = None
    no: int | None = None
    ori_alighting_bus_stop_code: str | None = None
    ori_boarding_bus_stop_code: str | None = None
    pass_usage: str | None = None
    status: str | None = None
    surcharge: float | None = None
    surcharge_reason: str | None = None
    taba_bus_service_no: str | None = None
    token_id: str | None = None
    transaction_type: str | None = None
    trip_auto_complete: int | None = None
    uid: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TransactionTrip:
        raw = _as_dict(data)
        return cls(
            bus_direction=_as_str(raw.get("bus_direction")),
            bus_service_no=_as_str(raw.get("bus_service_no")),
            claimable_transaction=_as_opt_bool(raw.get("claimable_transaction")),
            discount=_as_float(raw.get("discount")),
            entry_location_id=_as_int(raw.get("entry_location_id")),
            entry_location_name=_as_str(raw.get("entry_location_name")),
            entry_transaction_date=_as_str(raw.get("entry_transaction_date")),
            exit_location_id=_as_int(raw.get("exit_location_id")),
            exit_location_name=_as_str(raw.get("exit_location_name")),
            exit_transaction_date=_as_str(raw.get("exit_transaction_date")),
            fare=_as_str(raw.get("fare")),
            is_claimable_transaction=_as_opt_bool(raw.get("is_claimable_transaction")),
            mcc_description=_as_str(raw.get("mcc_description")),
            no=_as_int(raw.get("no")),
            ori_alighting_bus_stop_code=_as_str(raw.get("ori_alighting_bus_stop_code")),
            ori_boarding_bus_stop_code=_as_str(raw.get("ori_boarding_bus_stop_code")),
            pass_usage=_as_str(raw.get("pass_usage")),
            status=_as_str(raw.get("status")),
            surcharge=_as_float(raw.get("surcharge")),
            surcharge_reason=_as_str(raw.get("surcharge_reason")),
            taba_bus_service_no=_as_str(raw.get("taba_bus_service_no")),
            token_id=_as_str(raw.get("token_id")),
            transaction_type=_as_str(raw.get("transaction_type")),
            trip_auto_complete=_as_int(raw.get("trip_auto_complete")),
            uid=_as_str(raw.get("uid")),
            raw=raw,
        )


@dataclass(frozen=True)
class CardTransaction:
    """Unified v5 card transaction (ABT / CBT / EMV)."""

    admin_fee_display_desc: str | None = None
    bank_authorized_date: str | None = None
    bank_tax_ref_no: str | None = None
    can: str | None = None
    card_admin_fee: str | None = None
    category_description: str | None = None
    claimable_transaction: bool | None = None
    discount: float | None = None
    display_txn_amount: str | None = None
    display_txn_datetime: str | None = None
    entry_location_id: int | None = None
    entry_location_name: str | None = None
    entry_transaction_date: str | None = None
    exit_location_id: int | None = None
    exit_location_name: str | None = None
    exit_transaction_date: str | None = None
    fare: str | None = None
    host_tid: str | None = None
    is_claimable_transaction: bool | None = None
    is_physical_card: bool | None = None
    lta_posted_amount: str | None = None
    mcc_description: str | None = None
    merchant_name: str | None = None
    method_of_card_admin_fee_application: int | None = None
    no: int | None = None
    pass_usage_journey: str | None = None
    physical_card: bool | None = None
    posted_date: str | None = None
    raw_amount: float | None = None
    retrieval_ref: str | None = None
    stan: str | None = None
    status: str | None = None
    surcharge: float | None = None
    th_fund_issuer_authorized_date: str | None = None
    token_id: str | None = None
    trips: list[TransactionTrip] = field(default_factory=list)
    txn_category: str | None = None
    txn_display_time: str | None = None
    txn_type: str | None = None
    type: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def display_txn_amt(self) -> str | None:
        """Alias for display_txn_amount (CBT/EMV field name)."""
        return self.display_txn_amount

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CardTransaction:
        raw = _as_dict(data)
        display_amount = _as_str(raw.get("display_txn_amount"))
        if display_amount is None:
            display_amount = _as_str(raw.get("display_txn_amt"))

        return cls(
            admin_fee_display_desc=_as_str(raw.get("admin_fee_display_desc")),
            bank_authorized_date=_as_str(raw.get("bank_authorized_date")),
            bank_tax_ref_no=_as_str(raw.get("bank_tax_ref_no")),
            can=_as_str(raw.get("can")),
            card_admin_fee=_as_str(raw.get("card_admin_fee")),
            category_description=_as_str(raw.get("category_description")),
            claimable_transaction=_as_opt_bool(raw.get("claimable_transaction")),
            discount=_as_float(raw.get("discount")),
            display_txn_amount=display_amount,
            display_txn_datetime=_as_str(raw.get("display_txn_datetime")),
            entry_location_id=_as_int(raw.get("entry_location_id")),
            entry_location_name=_as_str(raw.get("entry_location_name")),
            entry_transaction_date=_as_str(raw.get("entry_transaction_date")),
            exit_location_id=_as_int(raw.get("exit_location_id")),
            exit_location_name=_as_str(raw.get("exit_location_name")),
            exit_transaction_date=_as_str(raw.get("exit_transaction_date")),
            fare=_as_str(raw.get("fare")),
            host_tid=_as_str(raw.get("host_tid")),
            is_claimable_transaction=_as_opt_bool(raw.get("is_claimable_transaction")),
            is_physical_card=_as_opt_bool(raw.get("is_physical_card")),
            lta_posted_amount=_as_str(raw.get("lta_posted_amount")),
            mcc_description=_as_str(raw.get("mcc_description")),
            merchant_name=_as_str(raw.get("merchant_name")),
            method_of_card_admin_fee_application=_as_int(
                raw.get("method_of_card_admin_fee_application")
            ),
            no=_as_int(raw.get("no")),
            pass_usage_journey=_as_str(raw.get("pass_usage_journey")),
            physical_card=_as_opt_bool(raw.get("physical_card")),
            posted_date=_as_str(raw.get("posted_date")),
            raw_amount=_as_float(raw.get("raw_amount")),
            retrieval_ref=_as_str(raw.get("retrieval_ref")),
            stan=_as_str(raw.get("stan")),
            status=_as_str(raw.get("status")),
            surcharge=_as_float(raw.get("surcharge")),
            th_fund_issuer_authorized_date=_as_str(raw.get("th_fund_issuer_authorized_date")),
            token_id=_as_str(raw.get("token_id")),
            trips=[
                TransactionTrip.from_dict(trip)
                for trip in _as_mapping_list(raw.get("trips"))
            ],
            txn_category=_as_str(raw.get("txn_category")),
            txn_display_time=_as_str(raw.get("txn_display_time")),
            txn_type=_as_str(raw.get("txn_type")),
            type=_as_str(raw.get("type")),
            raw=raw,
        )


@dataclass(frozen=True)
class TransactionDayGroup:
    """Date-grouped transaction bucket inside v5 transaction responses."""

    date: str | None = None
    transactions: list[CardTransaction] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TransactionDayGroup:
        raw = _as_dict(data)
        return cls(
            date=_as_str(raw.get("date")),
            transactions=[
                CardTransaction.from_dict(item)
                for item in _as_mapping_list(raw.get("transactions"))
            ],
            raw=raw,
        )


@dataclass(frozen=True)
class TransactionNextQuery:
    """Pagination cursor (next_query_detail) in v5 transaction responses."""

    start_date: str | None = None
    end_date: str | None = None
    card_created_date: str | None = None
    last_txn_date: str | None = None
    tokenized_date: str | None = None
    fetch_all: bool | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TransactionNextQuery:
        raw = _as_dict(data)
        return cls(
            start_date=_as_str(raw.get("start_date")),
            end_date=_as_str(raw.get("end_date")),
            card_created_date=_as_str(raw.get("card_created_date")),
            last_txn_date=_as_str(raw.get("last_txn_date")),
            tokenized_date=_as_str(raw.get("tokenized_date")),
            fetch_all=_as_opt_bool(raw.get("fetch_all")),
            raw=raw,
        )


@dataclass(frozen=True)
class TransactionPage:
    """Paginated v5 card transaction response (ABT / CBT / EMV)."""

    next_query_detail: TransactionNextQuery | None = None
    transactions_by_date: list[TransactionDayGroup] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def transactions(self) -> list[CardTransaction]:
        """Flatten transactions_by_date into a single ordered list."""
        return [
            txn
            for group in self.transactions_by_date
            for txn in group.transactions
        ]

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TransactionPage:
        raw = _as_dict(data)
        next_raw = raw.get("next_query_detail")
        next_query = (
            TransactionNextQuery.from_dict(next_raw)
            if isinstance(next_raw, Mapping)
            else None
        )
        return cls(
            next_query_detail=next_query,
            transactions_by_date=[
                TransactionDayGroup.from_dict(group)
                for group in _as_mapping_list(raw.get("transactions_by_date"))
            ],
            raw=raw,
        )


@dataclass(frozen=True)
class EWallet:
    """E-Wallet entity (EWalletEntity) from v1/ewallets and v1/ewallet/{ewallet_id}."""

    ewallet_id: str = ""
    can: str | None = None
    dcan: str | None = None
    name: str | None = None
    status: str | None = None
    pba_status: str | None = None
    actual_balance: int | None = None
    actual_balance_in_dollar: str | None = None
    available_balance: int | None = None
    available_balance_in_dollar: str | None = None
    expiry_date: str | None = None
    safety_toggle: bool = False
    safety_toggle_at: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> EWallet:
        raw = _as_dict(data)
        return cls(
            ewallet_id=_as_str_default(raw.get("ewallet_id")),
            can=_as_str(raw.get("can")),
            dcan=_as_str(raw.get("dcan")),
            name=_as_str(raw.get("name")),
            status=_as_str(raw.get("status")),
            pba_status=_as_str(raw.get("pba_status")),
            actual_balance=_as_int(raw.get("actual_balance")),
            actual_balance_in_dollar=_as_str(raw.get("actual_balance_in_dollar")),
            available_balance=_as_int(raw.get("available_balance")),
            available_balance_in_dollar=_as_str(raw.get("available_balance_in_dollar")),
            expiry_date=_as_str(raw.get("expiry_date")),
            safety_toggle=_as_bool(raw.get("safety_toggle")),
            safety_toggle_at=_as_str(raw.get("safety_toggle_at")),
            raw=raw,
        )


@dataclass(frozen=True)
class EWalletTransaction:
    """E-Wallet transaction entry (EWalletTransaction)."""

    acquirer_id: str | None = None
    amount: str | None = None
    display_date: str | None = None
    display_time: str | None = None
    display_txn_amt: str | None = None
    display_txn_date_time: str | None = None
    foreign_amount: str | None = None
    foreign_currency_code: str | None = None
    fx_quote_price: str | None = None
    host_tid: str | None = None
    today: bool = False
    master_card_data: dict[str, Any] | None = None
    mcc_description: str | None = None
    merchant_name: str | None = None
    payment_provider: str | None = None
    stan: str | None = None
    status: str | None = None
    temp_txn_date_time: str | None = None
    third_party_ref: str | None = None
    retrieval_ref: str | None = None
    debit_credit: str | None = None
    txn_date_time: str | None = None
    txn_type: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> EWalletTransaction:
        raw = _as_dict(data)
        mc_raw = raw.get("master_card_data")
        master_card_data = dict(mc_raw) if isinstance(mc_raw, Mapping) else None

        display_date = _as_str(raw.get("display_date"))
        if display_date is None:
            display_date = _as_str(raw.get("displayDate"))

        display_time = _as_str(raw.get("display_time"))
        if display_time is None:
            display_time = _as_str(raw.get("displayTime"))

        temp_txn_dt = _as_str(raw.get("temp_txn_date_time"))
        if temp_txn_dt is None:
            temp_txn_dt = _as_str(raw.get("tempTxnDateTime"))

        return cls(
            acquirer_id=_as_str(raw.get("acquirer_id")),
            amount=_as_str(raw.get("amount")),
            display_date=display_date,
            display_time=display_time,
            display_txn_amt=_as_str(raw.get("display_txn_amt")),
            display_txn_date_time=_as_str(raw.get("display_txn_date_time")),
            foreign_amount=_as_str(raw.get("foreign_amount")),
            foreign_currency_code=_as_str(raw.get("foreign_currency_code")),
            fx_quote_price=_as_str(raw.get("fx_quote_price")),
            host_tid=_as_str(raw.get("host_tid")),
            today=_as_bool(raw.get("today")),
            master_card_data=master_card_data,
            mcc_description=_as_str(raw.get("mcc_description")),
            merchant_name=_as_str(raw.get("merchant_name")),
            payment_provider=_as_str(raw.get("payment_provider")),
            stan=_as_str(raw.get("stan")),
            status=_as_str(raw.get("status")),
            temp_txn_date_time=temp_txn_dt,
            third_party_ref=_as_str(raw.get("third_party_ref")),
            retrieval_ref=_as_str(raw.get("retrieval_ref")),
            debit_credit=_as_str(raw.get("debit_credit")),
            txn_date_time=_as_str(raw.get("txn_date_time")),
            txn_type=_as_str(raw.get("txn_type")),
            raw=raw,
        )


@dataclass(frozen=True)
class EWalletTransactionPage:
    """Paginated E-Wallet transactions response (EWalletTransactionsResponse)."""

    page_no: str | int | None = None
    wallet: EWallet | None = None
    transactions: list[EWalletTransaction] = field(default_factory=list)
    current_from_date: str | None = None
    current_to_date: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    pagination: dict[str, Any] | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> EWalletTransactionPage:
        raw = _as_dict(data)
        wallet_data_raw = raw.get("wallet_data")
        wallet_data = wallet_data_raw if isinstance(wallet_data_raw, Mapping) else {}
        query_raw = raw.get("query")
        query = query_raw if isinstance(query_raw, Mapping) else {}

        wallet_raw = wallet_data.get("wallet")
        wallet = EWallet.from_dict(wallet_raw) if isinstance(wallet_raw, Mapping) else None

        pagination_raw = query.get("pagination")
        pagination = dict(pagination_raw) if isinstance(pagination_raw, Mapping) else None

        page_no_raw = wallet_data.get("page_no")
        if isinstance(page_no_raw, int) and not isinstance(page_no_raw, bool):
            page_no: str | int | None = page_no_raw
        else:
            page_no = _as_str(page_no_raw)

        return cls(
            page_no=page_no,
            wallet=wallet,
            transactions=[
                EWalletTransaction.from_dict(item)
                for item in _as_mapping_list(wallet_data.get("transactions"))
            ],
            current_from_date=_as_str(query.get("current_from_date")),
            current_to_date=_as_str(query.get("current_to_date")),
            start_date=_as_str(query.get("start_date")),
            end_date=_as_str(query.get("end_date")),
            pagination=pagination,
            raw=raw,
        )


@dataclass(frozen=True)
class Notification:
    """Notification center message (NotificationMsg)."""

    id: int | None = None
    title: str = ""
    content: str = ""
    date: str = ""
    has_read: bool = False
    bonus_push_notification_id: str | None = None
    generic_push_notification_id: str | None = None
    marketing_push_notification_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Notification:
        raw = _as_dict(data)
        return cls(
            id=_as_int(raw.get("id")),
            title=_as_str_default(raw.get("title")),
            content=_as_str_default(raw.get("content")),
            date=_as_str_default(raw.get("date")),
            has_read=_as_bool(raw.get("has_read")),
            bonus_push_notification_id=_as_str(raw.get("bonus_push_notification_id")),
            generic_push_notification_id=_as_str(raw.get("generic_push_notification_id")),
            marketing_push_notification_id=_as_str(raw.get("marketing_push_notification_id")),
            raw=raw,
        )


__all__ = [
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
