"""Runnable live API verification check for the SimplyGo client.

Reads credentials or tokens via SimplyGoConfig.load() (environment variables,
token store, or local config file). Skips cleanly when neither tokens nor
login credentials are configured.
"""

from __future__ import annotations

import unittest

from simplygo import (
    CardDetail,
    CardsOverview,
    SimplyGoClient,
    SimplyGoConfig,
    TransactionPage,
    UserProfile,
)


def _has_live_auth(config: SimplyGoConfig) -> bool:
    has_access = bool(config.access_token and config.client_id)
    has_refresh = bool(config.refresh_token and config.client_id)
    has_login = bool(config.mobile_or_email and config.password)
    return has_access or has_refresh or has_login


class TestLiveSimplyGoApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = SimplyGoConfig.load()
        if not _has_live_auth(cls.config):
            raise unittest.SkipTest(
                "Live SimplyGo credentials/tokens not configured "
                "(set SIMPLYGO_ACCESS_TOKEN+SIMPLYGO_CLIENT_ID, "
                "SIMPLYGO_REFRESH_TOKEN+SIMPLYGO_CLIENT_ID, or "
                "SIMPLYGO_MOBILE_OR_EMAIL+SIMPLYGO_PASSWORD)."
            )
        cls.client = SimplyGoClient(cls.config)
        cls.client.ensure_authenticated()

    def test_live_profile_cards_and_card_activity(self) -> None:
        profile = self.client.get_profile()
        self.assertIsInstance(profile, UserProfile)
        self.assertTrue(bool(profile.client_id))

        overview = self.client.get_cards_v2()
        self.assertIsInstance(overview, CardsOverview)

        if overview.all_cards:
            first_card = overview.all_cards[0]
            detail = self.client.get_card_detail(
                first_card.can,
                card_type=first_card.resolved_card_type,
                force_fetching=False,
            )
            self.assertIsInstance(detail, CardDetail)

            tx_page = self.client.get_card_transactions(first_card)
            self.assertIsInstance(tx_page, TransactionPage)


if __name__ == "__main__":
    unittest.main()
