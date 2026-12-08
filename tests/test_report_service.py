import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock

from bot.services.report_service import ReportService


class FakeUserRepository:
    def donation_stats(self, now):
        return {
            "total_count": 2,
            "total_stars": 30,
            "today_count": 1,
            "today_stars": 10,
            "all_donors": [
                {
                    "telegram_id": 123,
                    "first_name": "Test",
                    "last_name": "User",
                    "username": "tester",
                    "donation_count": 2,
                    "stars": 30,
                }
            ],
            "today_donors": [],
            "recent_donations": [
                {
                    "telegram_id": 123,
                    "first_name": "Test",
                    "last_name": "User",
                    "username": "tester",
                    "stars": 10,
                    "created_at": "2026-12-04 18:00:00 UTC",
                }
            ],
        }

    def user_stats(self, now):
        return {
            "total_users": 10,
            "new_users_today": 2,
            "active_users_today": 3,
            "today_users": [],
            "total_qr": 8,
            "qr_today": 2,
        }

    def pending_extension_requests(self):
        return [
            {
                "id": 20,
                "telegram_id": 123,
                "requested_at": "2026-12-04 18:00:00 UTC",
                "xui_client_id": "client-1",
                "request_type": "extension",
                "first_name": "Test",
                "last_name": "User",
                "username": "tester",
            }
        ]

    def expiring_qr_stats(self, now, hours):
        return {
            "total_qr": 8,
            "qr_today": 2,
            "expiring": [],
        }


class ReportServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 4, 18, 30, tzinfo=timezone.utc)
        self.repo = FakeUserRepository()
        self.xui = AsyncMock()

    def test_donation_report_contains_totals(self):
        service = ReportService(
            self.repo,
            self.xui,
            clock=lambda: self.now,
        )

        report = service.get_donation_report("en")

        self.assertIn("30", report)
        self.assertIn("Test User", report)
        self.assertIn("Recent donations:", report)

    async def test_pending_report_requests_xui_state(self):
        expiry_ms = int(
            (self.now.replace(hour=20)).timestamp() * 1000
        )
        self.xui.get_client_state = AsyncMock(
            return_value={"expiryTime": expiry_ms}
        )
        service = ReportService(
            self.repo,
            self.xui,
            clock=lambda: self.now,
        )

        report, buttons = await service.get_pending_requests_report("en")

        self.assertIn("#20", report)
        self.assertIn("sent:", report)
        self.assertIn("remaining:", report)
        self.assertEqual(buttons, [("extension", 20)])


if __name__ == "__main__":
    unittest.main()
