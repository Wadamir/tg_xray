import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from bot.user.commands import _ensure_registered, handle_register
from bot.services.xui import XUIServiceError


class EnsureRegisteredTests(unittest.TestCase):
    def test_target_id_uses_no_sender_profile_for_different_user(self):
        repository = MagicMock()
        repository.ensure_user_exists.return_value = {"telegram_id": 999}
        sender = SimpleNamespace(
            id=123,
            first_name="Admin",
            last_name="One",
            username="admin",
            language_code="ru",
        )
        message = SimpleNamespace(from_user=sender)

        result = _ensure_registered(
            message,
            repository,
            telegram_id=999,
        )

        self.assertEqual(result["telegram_id"], 999)
        call = repository.ensure_user_exists.call_args.kwargs
        self.assertEqual(call["telegram_id"], 999)
        self.assertIsNone(call["first_name"])
        self.assertIsNone(call["last_name"])
        self.assertIsNone(call["username"])
        self.assertIsNone(call["language_code"])


class HandleRegisterTests(unittest.IsolatedAsyncioTestCase):
    async def test_cleanup_failure_still_returns_created_key(self):
        repository = MagicMock()
        repository.get.return_value = {
            "telegram_id": 123,
            "first_name": "Test",
            "last_name": "User",
            "username": "tester",
            "registered_at": "2026-12-08 12:00:00 UTC",
            "language": "ru",
        }
        repository.latest_vpn_registration.return_value = None
        repository.save_vpn_registration.return_value = {
            "issued_at": "2026-12-08 12:00:00 UTC",
            "expires_at": "2026-12-15 12:00:00 UTC",
            "qr_payload": "vless://created-key",
        }
        xui = MagicMock()
        xui.create_registration = AsyncMock(
            return_value={
                "xui_client_id": "client-1",
                "xui_inbound_id": 1,
                "qr_payload": "vless://created-key",
                "qr_image_path": "",
                "expires_at": "2026-12-15 12:00:00 UTC",
            }
        )
        xui.delete_clients_for_telegram = AsyncMock(
            side_effect=XUIServiceError("cleanup failed")
        )
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=123),
            answer=AsyncMock(),
        )

        with patch("bot.user.commands.settings.vpn_response_format", "link"):
            await handle_register(message, repository, xui)

        message.answer.assert_awaited_once()
        sent_text = message.answer.await_args.args[0]
        self.assertIn("vless://created-key", sent_text)
        repository.save_vpn_registration.assert_called_once()

    async def test_link_mode_without_payload_answers_expired_fallback(self):
        repository = MagicMock()
        repository.get.return_value = {
            "telegram_id": 123,
            "first_name": "Test",
            "last_name": "User",
            "username": "tester",
            "registered_at": "2026-12-08 12:00:00 UTC",
            "language": "ru",
        }
        repository.latest_vpn_registration.return_value = None
        repository.save_vpn_registration.return_value = {
            "issued_at": "2026-12-08 12:00:00 UTC",
            "expires_at": "2026-12-15 12:00:00 UTC",
            "qr_payload": "",
        }
        xui = MagicMock()
        xui.create_registration = AsyncMock(
            return_value={
                "xui_client_id": "client-1",
                "xui_inbound_id": 1,
                "qr_payload": "",
                "qr_image_path": "",
                "expires_at": "2026-12-15 12:00:00 UTC",
            }
        )
        xui.delete_clients_for_telegram = AsyncMock()
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=123),
            answer=AsyncMock(),
        )

        with patch("bot.user.commands.settings.vpn_response_format", "link"):
            await handle_register(message, repository, xui)

        message.answer.assert_awaited_once()
        sent_text = message.answer.await_args.args[0]
        self.assertIn("истек", sent_text)
