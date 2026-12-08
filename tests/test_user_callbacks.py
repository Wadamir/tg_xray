import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from aiogram.types import BufferedInputFile

from bot.handlers.user_callbacks import handle_vpn_format_switch
from bot.services.xui import render_qr_payload


class VPNFormatSwitchTests(unittest.IsolatedAsyncioTestCase):
    async def test_expired_status_answers_with_expired_menu(self):
        callback = SimpleNamespace(
            from_user=SimpleNamespace(id=123),
            message=SimpleNamespace(answer=AsyncMock()),
            data="vpn_format_link",
            answer=AsyncMock(),
        )
        repository = MagicMock()
        repository.get.return_value = {"language": "ru"}
        service = MagicMock()
        service.get_user_vpn_status = AsyncMock(
            return_value=SimpleNamespace(
                kind="expired",
                registration={"qr_payload": "vmess://expired"},
                live_payload="vmess://expired",
                expires_at=None,
                remaining_seconds=0,
                reply_action="extension",
                decline_available_at=None,
                pending_requested_at=None,
                pending_status=None,
            )
        )

        await handle_vpn_format_switch(
            callback,
            repository,
            service,
            MagicMock(),
        )

        callback.message.answer.assert_awaited_once()
        callback.answer.assert_awaited_once()
        sent_text = callback.message.answer.await_args.args[0]
        self.assertIn("истек", sent_text)

    async def test_recreate_status_answers_recreate_prompt(self):
        callback = SimpleNamespace(
            from_user=SimpleNamespace(id=123),
            message=SimpleNamespace(answer=AsyncMock()),
            data="vpn_format_qr",
            answer=AsyncMock(),
        )
        repository = MagicMock()
        repository.get.return_value = {"language": "en"}
        service = MagicMock()
        service.get_user_vpn_status = AsyncMock(
            return_value=SimpleNamespace(
                kind="recreate",
                registration=None,
                live_payload=None,
            )
        )

        await handle_vpn_format_switch(
            callback,
            repository,
            service,
            MagicMock(),
        )

        callback.message.answer.assert_awaited_once()
        callback.answer.assert_awaited_once()

    async def test_active_qr_uses_in_memory_payload(self):
        callback = SimpleNamespace(
            from_user=SimpleNamespace(id=123),
            message=SimpleNamespace(answer_photo=AsyncMock()),
            data="vpn_format_qr",
            answer=AsyncMock(),
        )
        repository = MagicMock()
        repository.get.return_value = {"language": "en"}
        expires_at = MagicMock()
        expires_at.strftime.return_value = "2026-12-09 12:00:00 UTC"
        service = MagicMock()
        service.get_user_vpn_status = AsyncMock(
            return_value=SimpleNamespace(
                kind="active",
                registration={"qr_payload": "vmess://active"},
                live_payload="vmess://active",
                expires_at=expires_at,
                remaining_seconds=86400,
                reply_action=None,
                decline_available_at=None,
                pending_requested_at=None,
                pending_status=None,
            )
        )

        await handle_vpn_format_switch(
            callback,
            repository,
            service,
            MagicMock(),
        )

        callback.message.answer_photo.assert_awaited_once()
        photo = callback.message.answer_photo.await_args.kwargs["photo"]
        self.assertIsInstance(photo, BufferedInputFile)
        callback.answer.assert_awaited_once()


class QRRenderTests(unittest.TestCase):
    def test_render_qr_payload_returns_png_bytes(self):
        image = render_qr_payload("vmess://test")

        self.assertTrue(image.startswith(b"\x89PNG\r\n\x1a\n"))
