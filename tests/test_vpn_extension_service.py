import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

from bot.services.vpn_extension_service import (
    InvalidExtensionRequest,
    VPNTrafficLimitReached,
    VPNExtensionService,
)
from bot.services.xui import XUIServiceError


class FakeUserRepository:
    def __init__(self):
        self.request = None
        self.reissue_request = None
        self.registration = {
            "id": 10,
            "telegram_id": 123,
            "xui_client_id": "client-1",
            "xui_inbound_id": 1,
        }
        self.owner = {
            "telegram_id": 123,
            "first_name": "Test",
            "last_name": "User",
            "username": "tester",
            "language": "en",
        }

    def get_extension_request(self, request_id):
        return self.request

    def save_extension_target(self, request_id, base_expiry_ms, target_expiry_ms):
        if self.request is None:
            return None
        self.request["base_expiry_ms"] = base_expiry_ms
        self.request["target_expiry_ms"] = target_expiry_ms
        return self.request

    def clear_extension_target(self, request_id):
        if self.request is None:
            return None
        self.request.pop("base_expiry_ms", None)
        self.request.pop("target_expiry_ms", None)
        return self.request

    def get_vpn_registration(self, registration_id):
        return self.registration

    def get(self, telegram_id):
        return self.owner

    def extend_vpn_registration(self, registration_id, expires_at):
        return self.registration

    def handle_extension_request(self, request_id, handled_by, handled_at, status):
        if self.request["status"] not in ("pending", "processing"):
            return None
        self.request["status"] = status
        return self.request

    def clear_vpn_registration(self, registration_id):
        return self.registration

    def claim_extension_request(self, request_id):
        if self.request is None or self.request["status"] != "pending":
            return None
        self.request["status"] = "processing"
        return self.request

    def release_extension_request(self, request_id):
        if self.request is None or self.request["status"] != "processing":
            return None
        self.request["status"] = "pending"
        return self.request

    def latest_vpn_registration(self, telegram_id):
        return {
            **self.registration,
            "qr_image_path": "/tmp/vpn-qr.png",
            "qr_payload": "vmess://test",
        }

    def update_vpn_qr_payload(self, registration_id, payload):
        return self.registration

    def sync_vpn_registration_expiry(self, registration_id, expires_at):
        return self.registration

    def latest_extension_request(self, telegram_id):
        return None

    def latest_reissue_request(self, telegram_id):
        return self.reissue_request


class VPNExtensionServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)
        self.repo = FakeUserRepository()
        self.repo.request = {
            "id": 20,
            "telegram_id": 123,
            "vpn_registration_id": 10,
            "xui_client_id": "client-1",
            "status": "pending",
        }
        self.xui = AsyncMock()

    async def test_approve_calculates_from_live_expiry_and_persists(self):
        live_expiry_ms = int(
            (self.now + timedelta(hours=48)).timestamp() * 1000
        )
        self.xui.get_client_state = AsyncMock(
            side_effect=[
                {"expiryTime": live_expiry_ms},
                {"expiryTime": int(
                    (self.now + timedelta(hours=72)).timestamp() * 1000
                )},
            ]
        )
        self.xui.extend_client = AsyncMock()
        service = VPNExtensionService(
            self.repo,
            self.xui,
            allowed_hours=(24, 168),
            clock=lambda: self.now,
        )

        approval = await service.approve(20, 24, 999)

        self.xui.extend_client.assert_awaited_once()
        self.assertEqual(approval.expires_at, self.now + timedelta(hours=72))
        self.assertEqual(self.repo.request["status"], "approved")

    async def test_approve_uses_saved_target_without_second_extension(self):
        target_ms = int(
            (self.now + timedelta(hours=72)).timestamp() * 1000
        )
        self.repo.request["target_expiry_ms"] = target_ms
        self.xui.get_client_state = AsyncMock(
            return_value={
                "expiryTime": target_ms,
                "enable": True,
            }
        )
        self.xui.extend_client = AsyncMock()
        service = VPNExtensionService(
            self.repo,
            self.xui,
            allowed_hours=(24, 168),
            clock=lambda: self.now,
        )

        approval = await service.approve(20, 24, 999)

        self.xui.extend_client.assert_not_awaited()
        self.assertEqual(approval.expires_at, self.now + timedelta(hours=72))

    async def test_approve_rejects_traffic_limit_before_extension(self):
        live_expiry_ms = int(
            (self.now + timedelta(hours=48)).timestamp() * 1000
        )
        self.xui.get_client_state = AsyncMock(
            return_value={
                "expiryTime": live_expiry_ms,
                "enable": False,
                "totalGB": 100,
                "up": 60,
                "down": 40,
            }
        )
        self.xui.extend_client = AsyncMock()
        service = VPNExtensionService(
            self.repo,
            self.xui,
            allowed_hours=(24, 168),
            clock=lambda: self.now,
        )

        with self.assertRaises(VPNTrafficLimitReached):
            await service.approve(20, 24, 999)

        self.xui.extend_client.assert_not_awaited()
        self.assertEqual(self.repo.request["status"], "pending")

    async def test_saved_target_is_recalculated_for_different_admin_choice(self):
        live_expiry_ms = int(
            (self.now + timedelta(hours=48)).timestamp() * 1000
        )
        target_24_ms = int(
            (self.now + timedelta(hours=72)).timestamp() * 1000
        )
        self.repo.request["base_expiry_ms"] = live_expiry_ms
        self.repo.request["target_expiry_ms"] = target_24_ms
        self.xui.get_client_state = AsyncMock(
            side_effect=[
                {"expiryTime": live_expiry_ms, "enable": True},
                {"expiryTime": int(
                    (self.now + timedelta(hours=216)).timestamp() * 1000
                ), "enable": True},
            ]
        )
        self.xui.extend_client = AsyncMock()
        service = VPNExtensionService(
            self.repo,
            self.xui,
            allowed_hours=(24, 168),
            clock=lambda: self.now,
        )

        approval = await service.approve(20, 168, 999)

        args = self.xui.extend_client.await_args.kwargs
        self.assertEqual(
            args["expiry_time_ms"],
            int((self.now + timedelta(hours=216)).timestamp() * 1000),
        )
        self.assertEqual(approval.expires_at, self.now + timedelta(hours=216))

    async def test_approve_rejects_disabled_client_after_extension(self):
        live_expiry_ms = int(
            (self.now + timedelta(hours=48)).timestamp() * 1000
        )
        requested_expiry_ms = int(
            (self.now + timedelta(hours=72)).timestamp() * 1000
        )
        self.xui.get_client_state = AsyncMock(
            side_effect=[
                {"expiryTime": live_expiry_ms, "enable": True},
                {"expiryTime": requested_expiry_ms, "enable": False},
            ]
        )
        self.xui.extend_client = AsyncMock()
        service = VPNExtensionService(
            self.repo,
            self.xui,
            allowed_hours=(24, 168),
            clock=lambda: self.now,
        )

        with self.assertRaises(XUIServiceError):
            await service.approve(20, 24, 999)
        self.assertEqual(self.repo.request["status"], "pending")

    async def test_approve_rejects_hours_outside_allowlist(self):
        service = VPNExtensionService(
            self.repo,
            self.xui,
            allowed_hours=(24, 168),
            clock=lambda: self.now,
        )

        with self.assertRaises(InvalidExtensionRequest):
            await service.approve(20, 2, 999)

    async def test_missing_live_client_does_not_clear_registration(self):
        self.xui.invalidate_clients_cache = AsyncMock()
        self.xui.get_client_state = AsyncMock(return_value=None)
        service = VPNExtensionService(
            self.repo,
            self.xui,
            allowed_hours=(24, 168),
            clock=lambda: self.now,
        )

        status = await service.get_user_vpn_status(123)

        self.assertEqual(status.kind, "recreate")
        self.assertEqual(
            self.repo.registration["xui_client_id"],
            "client-1",
        )
        self.xui.invalidate_clients_cache.assert_awaited_once()

    async def test_get_user_vpn_status_uses_injected_xui_and_returns_active(self):
        live_expiry_ms = int(
            (self.now + timedelta(hours=48)).timestamp() * 1000
        )
        self.xui.get_client_state = AsyncMock(
            return_value={
                "enable": True,
                "expiryTime": live_expiry_ms,
                "email": "client-1",
            }
        )
        self.xui.get_client_links = AsyncMock(return_value=["vmess://test"])
        service = VPNExtensionService(
            self.repo,
            self.xui,
            allowed_hours=(24, 168),
            clock=lambda: self.now,
        )

        status = await service.get_user_vpn_status(123)

        self.assertEqual(status.kind, "active")
        self.assertEqual(status.reply_action, "reissue")
        self.assertEqual(status.live_payload, "vmess://test")

    async def test_stale_pending_reissue_allows_reissue_for_new_registration(self):
        live_expiry_ms = int(
            (self.now + timedelta(hours=48)).timestamp() * 1000
        )
        self.xui.get_client_state = AsyncMock(
            return_value={
                "id": "client-2",
                "enable": True,
                "expiryTime": live_expiry_ms,
                "email": "client-2",
            }
        )
        self.xui.get_client_links = AsyncMock(return_value=["vmess://test"])
        self.repo.registration["id"] = 11
        self.repo.registration["xui_client_id"] = "client-2"
        self.repo.reissue_request = {
            "id": 20,
            "status": "pending",
            "vpn_registration_id": 10,
            "xui_client_id": "client-1",
        }
        service = VPNExtensionService(
            self.repo,
            self.xui,
            allowed_hours=(24, 168),
            clock=lambda: self.now,
        )

        status = await service.get_user_vpn_status(123)

        self.assertEqual(status.kind, "active")
        self.assertEqual(status.reply_action, "reissue")

    async def test_approve_rejects_second_processing(self):
        live_expiry_ms = int(
            (self.now + timedelta(hours=48)).timestamp() * 1000
        )
        self.xui.get_client_state = AsyncMock(
            side_effect=[
                {"expiryTime": live_expiry_ms},
                {"expiryTime": int(
                    (self.now + timedelta(hours=72)).timestamp() * 1000
                )},
            ]
        )
        self.xui.extend_client = AsyncMock()
        service = VPNExtensionService(
            self.repo,
            self.xui,
            allowed_hours=(24,),
            clock=lambda: self.now,
        )
        await service.approve(20, 24, 999)
        self.repo.request["status"] = "approved"

        with self.assertRaises(InvalidExtensionRequest):
            await service.approve(20, 24, 999)


if __name__ == "__main__":
    unittest.main()
