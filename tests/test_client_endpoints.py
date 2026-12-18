"""Tests for SimplyGoClient endpoint methods, V5 pagination, E-Wallet, and library constraints."""

from __future__ import annotations

import json
import unittest
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from simplygo.client import SimplyGoClient
from simplygo.config import SimplyGoConfig
from simplygo.exceptions import SimplyGoHttpError
from simplygo.models import (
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
from simplygo.transport import HttpResponse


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

    def query_params(self) -> dict[str, list[str]]:
        return parse_qs(urlparse(self.url).query)


class StubTransport:
    def __init__(self) -> None:
        self._queue: list[HttpResponse] = []
        self.requests: list[RecordedRequest] = []

    def add_json(self, status_code: int, payload: Any) -> None:
        self._queue.append(
            HttpResponse(
                status_code=status_code,
                headers={"Content-Type": "application/json"},
                body=json.dumps(payload).encode("utf-8"),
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
        self.requests.append(
            RecordedRequest(
                method=method,
                url=url,
                headers=dict(headers),
                body=body,
                timeout=timeout,
            )
        )
        if not self._queue:
            raise AssertionError(f"Unexpected HTTP request: {method} {url}")
        return self._queue.pop(0)


def _envelope(data: Any = None, code: str = "200", message: str = "Success") -> dict[str, Any]:
    return {"code": code, "message": message, "data": data}


def _make_client(transport: StubTransport) -> SimplyGoClient:
    cfg = SimplyGoConfig(
        access_token="atk-test",
        client_id="cid-test",
        refresh_token="rtk-test",
    )
    return SimplyGoClient(cfg, transport=transport)


class TestAppAndUserEndpoints(unittest.TestCase):
    def test_get_app_status_uses_lowercase_android_path_and_uppercase_header(self) -> None:
        transport = StubTransport()
        transport.add_json(
            200,
            _envelope(
                {
                    "ezl_tl_merged": True,
                    "force_update": False,
                    "normal_update": True,
                    "latest_version": "9.34.0",
                    "update_desc": "Bug fixes",
                }
            ),
        )
        client = _make_client(transport)
        status = client.get_app_status()

        self.assertIsInstance(status, AppStatus)
        self.assertTrue(status.ezl_tl_merged)
        self.assertFalse(status.force_update)
        self.assertTrue(status.normal_update)
        self.assertEqual(status.latest_version, "9.34.0")

        req = transport.requests[0]
        self.assertEqual(req.method, "GET")
        self.assertEqual(
            req.url,
            "https://simplygobff.ezlink.com.sg/v1/app/android/9.33.2/status",
        )
        self.assertEqual(req.headers["X-APP-TYPE"], "ANDROID")

    def test_get_profile(self) -> None:
        transport = StubTransport()
        transport.add_json(
            200,
            _envelope(
                {
                    "client_id": "cid-test",
                    "access_token": "atk-test",
                    "refresh_token": "rtk-test",
                    "email": "bob@example.com",
                    "mobile_number": "91234567",
                    "first_name": "Bob",
                    "last_name": "Lim",
                }
            ),
        )
        client = _make_client(transport)
        profile = client.get_profile()

        self.assertIsInstance(profile, UserProfile)
        self.assertEqual(profile.email, "bob@example.com")
        self.assertEqual(profile.first_name, "Bob")
        self.assertEqual(
            transport.requests[0].url,
            "https://simplygobff.ezlink.com.sg/v1/users/profile",
        )


class TestCardEndpoints(unittest.TestCase):
    def test_get_cards_v2_success(self) -> None:
        transport = StubTransport()
        transport.add_json(
            200,
            {
                "code": "200",
                "message": "OK",
                "error": [],
                "data": {
                    "all_cards": [
                        {
                            "can": "1111222233334444",
                            "card_name": "Main ABT",
                            "type": "ABT",
                            "balance": "15.50",
                            "tokenized_date": "25032024",
                        }
                    ],
                    "success": [{"can": "1111222233334444", "type": "ABT"}],
                    "failed": [],
                },
            },
        )
        client = _make_client(transport)
        overview = client.get_cards_v2()

        self.assertIsInstance(overview, CardsOverview)
        self.assertEqual(len(overview.all_cards), 1)
        self.assertEqual(overview.all_cards[0].can, "1111222233334444")
        self.assertEqual(overview.all_cards[0].resolved_card_type, CardType.ABT)
        self.assertEqual(len(overview.success), 1)
        self.assertEqual(len(overview.failed), 0)

    def test_get_cards_v2_error_or_non_200_code_raises_http_error(self) -> None:
        for payload in (
            {
                "code": "200",
                "message": "Partial failure",
                "error": [{"code": "ERR", "message": "Card service down"}],
                "data": {"all_cards": [], "success": [], "failed": []},
            },
            {
                "code": "500",
                "message": "Internal error",
                "error": [],
                "data": None,
            },
        ):
            with self.subTest(payload=payload):
                transport = StubTransport()
                transport.add_json(200, payload)
                client = _make_client(transport)
                with self.assertRaises(SimplyGoHttpError):
                    client.get_cards_v2()

    def test_get_cards_detail_status_and_atu(self) -> None:
        transport = StubTransport()
        # 1. get_cards
        transport.add_json(
            200,
            _envelope([{"can": "1111", "type": "CBT"}, {"can": "2222", "type": "EMV"}]),
        )
        # 2. get_card_detail
        transport.add_json(
            200,
            _envelope(
                {
                    "amount": "24.80",
                    "atu_status": {"arn": "ARN-9", "atu_status": "ACTIVE"},
                    "card_info": {"can": "1111", "type": "CBT"},
                    "card_transactions": [
                        {
                            "ptc": "10",
                            "txn_amt": -1.45,
                            "merchant_name": "BUS 190",
                            "display_txn_amt": "-$1.45",
                        }
                    ],
                }
            ),
        )
        # 3. get_card_status
        transport.add_json(
            200,
            _envelope(
                {
                    "expired": False,
                    "requires_pg_consent": False,
                    "status_category": "ACTIVE",
                    "status_message": "Active",
                    "type": "ABT",
                }
            ),
        )
        # 4. get_atu_info
        transport.add_json(200, _envelope({"atu_amount": 3000, "sof_card": {"id": "sof-1"}}))
        # 5. get_abt_atu_status
        transport.add_json(200, _envelope({"arn": "ARN-1", "atu_status": "ENABLED"}))

        client = _make_client(transport)

        cards = client.get_cards()
        self.assertEqual(len(cards), 2)
        self.assertIsInstance(cards[0], Card)
        self.assertEqual(cards[0].resolved_card_type, CardType.CBT)
        self.assertEqual(cards[1].resolved_card_type, CardType.EMV)

        detail = client.get_card_detail("1111", card_type=CardType.CBT, force_fetching=True)
        self.assertIsInstance(detail, CardDetail)
        self.assertEqual(detail.amount, "24.80")
        self.assertEqual(detail.atu_arn, "ARN-9")
        self.assertEqual(detail.atu_status, "ACTIVE")
        self.assertEqual(len(detail.card_transactions), 1)
        detail_qs = transport.requests[1].query_params()
        self.assertEqual(detail_qs["can"], ["1111"])
        self.assertEqual(detail_qs["card_type"], ["CBT"])
        self.assertEqual(detail_qs["force_fetching"], ["true"])

        status = client.get_card_status("1111")
        self.assertIsInstance(status, CardStatus)
        self.assertFalse(status.expired)
        self.assertEqual(status.status_category, "ACTIVE")
        self.assertIn("/card/1111/status", transport.requests[2].url)

        atu_info = client.get_atu_info("1111")
        self.assertEqual(atu_info["atu_amount"], 3000)
        self.assertEqual(transport.requests[3].query_params()["can"], ["1111"])

        abt_atu = client.get_abt_atu_status("1111")
        self.assertEqual(abt_atu["atu_status"], "ENABLED")
        self.assertEqual(transport.requests[4].query_params()["can"], ["1111"])


class TestV5TransactionsAndPagination(unittest.TestCase):
    def test_get_abt_transactions_converts_tokenized_date_and_omits_none(self) -> None:
        transport = StubTransport()
        transport.add_json(
            200,
            _envelope(
                {
                    "next_query_detail": None,
                    "transactions_by_date": [
                        {
                            "date": "2024-04-01",
                            "transactions": [
                                {
                                    "can": "1111222233334444",
                                    "display_txn_amount": "$1.20",
                                    "merchant_name": "MRT",
                                    "trips": [{"bus_service_no": "12"}],
                                }
                            ],
                        }
                    ],
                }
            ),
        )
        client = _make_client(transport)
        page = client.get_abt_transactions(
            "1111222233334444",
            start_date=date(2024, 3, 1),
            end_date=date(2024, 4, 1),
            tokenized_date="25032024",
            fetch_all=True,
        )

        self.assertIsInstance(page, TransactionPage)
        self.assertEqual(len(page.transactions), 1)
        self.assertEqual(page.transactions[0].display_txn_amount, "$1.20")
        self.assertEqual(page.transactions[0].display_txn_amt, "$1.20")
        self.assertEqual(page.transactions[0].trips[0].bus_service_no, "12")

        req = transport.requests[0]
        self.assertEqual(
            req.url,
            "https://simplygobff.ezlink.com.sg/v5/abt/1111222233334444/transactions",
        )
        body = req.json_body()
        self.assertEqual(body["start_date"], "20240301")
        self.assertEqual(body["end_date"], "20240401")
        self.assertEqual(body["tokenized_date"], "20240325")
        self.assertTrue(body["fetch_all"])
        self.assertNotIn("card_created_date", body)
        self.assertNotIn("last_txn_date", body)

    def test_default_date_window_and_invalid_date_raises_value_error(self) -> None:
        transport = StubTransport()
        transport.add_json(200, _envelope({"transactions_by_date": []}))
        client = _make_client(transport)

        today = date.today()
        expected_start = (today - timedelta(days=30)).strftime("%Y%m%d")
        expected_end = today.strftime("%Y%m%d")

        client.get_cbt_transactions("9999")
        body = transport.requests[0].json_body()
        self.assertEqual(body["start_date"], expected_start)
        self.assertEqual(body["end_date"], expected_end)

        with self.assertRaises(ValueError):
            client.get_cbt_transactions("9999", start_date="not-a-date")

    def test_cbt_emv_and_dispatch_by_card_type(self) -> None:
        transport = StubTransport()
        transport.add_json(
            200,
            _envelope(
                {
                    "transactions_by_date": [
                        {
                            "date": "2024-04-02",
                            "transactions": [{"display_txn_amt": "$2.00"}],
                        }
                    ]
                }
            ),
        )
        transport.add_json(200, _envelope({"transactions_by_date": []}))
        transport.add_json(200, _envelope({"transactions_by_date": []}))

        client = _make_client(transport)

        cbt_page = client.get_cbt_transactions(
            "cbt-can", start_date="20240401", end_date="20240402"
        )
        self.assertEqual(cbt_page.transactions[0].display_txn_amt, "$2.00")
        self.assertTrue(transport.requests[0].url.endswith("/v5/cbt/cbt-can/transactions"))

        emv_card = Card(can="emv-can", type="EMV")
        client.get_card_transactions(
            emv_card, start_date="20240401", end_date="20240402"
        )
        self.assertTrue(transport.requests[1].url.endswith("/v5/emv/emv-can/transactions"))

        abt_card = Card(can="abt-can", type="ABT", tokenized_date="01022024")
        client.get_card_transactions(
            abt_card, start_date="20240401", end_date="20240402"
        )
        self.assertTrue(transport.requests[2].url.endswith("/v5/abt/abt-can/transactions"))
        self.assertEqual(transport.requests[2].json_body()["tokenized_date"], "20240201")

    def test_iter_card_transactions_stops_on_none_empty_repeated_and_max_pages(self) -> None:
        # Case A: 2 pages then next_query_detail=None
        t_none = StubTransport()
        t_none.add_json(
            200,
            _envelope(
                {
                    "next_query_detail": {"start_date": "20240201", "end_date": "20240228"},
                    "transactions_by_date": [
                        {"date": "2024-03-01", "transactions": [{"no": 1}]}
                    ],
                }
            ),
        )
        t_none.add_json(
            200,
            _envelope(
                {
                    "next_query_detail": None,
                    "transactions_by_date": [
                        {"date": "2024-02-15", "transactions": [{"no": 2}]}
                    ],
                }
            ),
        )
        pages = list(
            _make_client(t_none).iter_card_transactions(
                Card(can="can-1", type="CBT"),
                start_date="20240301",
                end_date="20240331",
            )
        )
        self.assertEqual(len(pages), 2)
        self.assertEqual(t_none.requests[1].json_body()["start_date"], "20240201")

        # Case B: empty cursor
        t_empty = StubTransport()
        t_empty.add_json(
            200,
            _envelope(
                {
                    "next_query_detail": {"start_date": "", "end_date": ""},
                    "transactions_by_date": [],
                }
            ),
        )
        pages_empty = list(
            _make_client(t_empty).iter_card_transactions(
                "can-1", card_type=CardType.CBT, start_date="20240301", end_date="20240331"
            )
        )
        self.assertEqual(len(pages_empty), 1)

        # Case C: repeated cursor terminates instead of looping
        t_repeat = StubTransport()
        t_repeat.add_json(
            200,
            _envelope(
                {
                    "next_query_detail": {"start_date": "20240201", "end_date": "20240228"},
                    "transactions_by_date": [],
                }
            ),
        )
        t_repeat.add_json(
            200,
            _envelope(
                {
                    "next_query_detail": {"start_date": "20240201", "end_date": "20240228"},
                    "transactions_by_date": [],
                }
            ),
        )
        pages_repeat = list(
            _make_client(t_repeat).iter_card_transactions(
                "can-1",
                card_type=CardType.EMV,
                start_date="20240301",
                end_date="20240331",
                max_pages=10,
            )
        )
        self.assertEqual(len(pages_repeat), 2)

        # Case D: max_pages cap
        t_max = StubTransport()
        for idx in range(3):
            t_max.add_json(
                200,
                _envelope(
                    {
                        "next_query_detail": {
                            "start_date": f"20240{idx + 1}01",
                            "end_date": f"20240{idx + 1}28",
                        },
                        "transactions_by_date": [],
                    }
                ),
            )
        pages_max = list(
            _make_client(t_max).iter_card_transactions(
                "can-1",
                card_type=CardType.CBT,
                start_date="20240501",
                end_date="20240531",
                max_pages=2,
            )
        )
        self.assertEqual(len(pages_max), 2)


class TestEWalletsNotificationsAndPackageConstraints(unittest.TestCase):
    def test_ewallet_endpoints_and_nested_pagination_omits_none(self) -> None:
        transport = StubTransport()
        transport.add_json(
            200,
            _envelope(
                [
                    {
                        "ewallet_id": "ew-1",
                        "name": "SimplyGo Wallet",
                        "actual_balance_in_dollar": "50.00",
                    }
                ]
            ),
        )
        transport.add_json(
            200,
            _envelope(
                {
                    "ewallet_id": "ew-1",
                    "name": "SimplyGo Wallet",
                    "available_balance_in_dollar": "45.00",
                }
            ),
        )
        transport.add_json(
            200,
            _envelope(
                {
                    "wallet_data": {
                        "page_no": 1,
                        "wallet": {"ewallet_id": "ew-1"},
                        "transactions": [
                            {"merchant_name": "FairPrice", "display_txn_amt": "-$5.00"}
                        ],
                    },
                    "query": {
                        "start_date": "20240301",
                        "end_date": "20240331",
                        "pagination": {"page_no": 1, "page_size": 20},
                    },
                }
            ),
        )

        client = _make_client(transport)

        wallets = client.get_ewallets()
        self.assertEqual(len(wallets), 1)
        self.assertIsInstance(wallets[0], EWallet)
        self.assertEqual(wallets[0].ewallet_id, "ew-1")

        wallet = client.get_ewallet("ew-1")
        self.assertIsInstance(wallet, EWallet)
        self.assertEqual(wallet.available_balance_in_dollar, "45.00")

        ew_page = client.get_ewallet_transactions(
            "ew-1",
            start_date="20240301",
            end_date="20240331",
            page_no=1,
            page_size=20,
        )
        self.assertIsInstance(ew_page, EWalletTransactionPage)
        self.assertEqual(len(ew_page.transactions), 1)
        self.assertEqual(ew_page.transactions[0].merchant_name, "FairPrice")

        tx_req = transport.requests[2]
        self.assertEqual(
            tx_req.url,
            "https://simplygobff.ezlink.com.sg/v1/ewallet/ew-1/transactions",
        )
        body = tx_req.json_body()
        self.assertEqual(body["pagination"], {"page_no": 1, "page_size": 20})
        self.assertNotIn("from_date", body["pagination"])
        self.assertNotIn("to_date", body["pagination"])
        self.assertNotIn("filter", body)

    def test_notification_endpoints(self) -> None:
        transport = StubTransport()
        transport.add_json(200, _envelope({"unread_count": 3}))
        transport.add_json(
            200,
            _envelope(
                [
                    {
                        "id": 42,
                        "title": "Top-up successful",
                        "content": "$10 added",
                        "date": "2024-04-01 10:00:00",
                        "has_read": False,
                    }
                ]
            ),
        )

        client = _make_client(transport)
        unread = client.get_unread_notification_count()
        self.assertEqual(unread, 3)
        self.assertEqual(
            transport.requests[0].url,
            "https://simplygobff.ezlink.com.sg/v1/notification-center/users/cid-test/unread-count",
        )

        notifications = client.get_latest_notifications()
        self.assertEqual(len(notifications), 1)
        self.assertIsInstance(notifications[0], Notification)
        self.assertEqual(notifications[0].id, 42)
        self.assertEqual(notifications[0].title, "Top-up successful")
        self.assertEqual(
            transport.requests[1].url,
            "https://simplygobff.ezlink.com.sg/v1/notification-center/users/cid-test/latest-notifications",
        )

    def test_library_only_constraint_no_cli_entrypoints(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        pkg_dir = repo_root / "src" / "simplygo"
        self.assertFalse((pkg_dir / "cli.py").exists())
        self.assertFalse((pkg_dir / "__main__.py").exists())

        pyproject = (repo_root / "pyproject.toml").read_text(encoding="utf-8")
        self.assertNotIn("[project.scripts]", pyproject)
        self.assertNotIn("[project.gui-scripts]", pyproject)


if __name__ == "__main__":
    unittest.main()
