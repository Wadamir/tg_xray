import tempfile
import unittest
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from bot.db.db import Database
from bot.handlers.admin_callbacks import (
    _revoke_old_reissue_client,
    handle_vpn_extension_admin,
)
from bot.repositories.user_repository import UserRepository
from bot.services.xui import XUIServiceError


class ReissueRequestStateTests(unittest.TestCase):
    def test_replace_registration_and_approve_reissue_is_atomic(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Database(str(Path(directory) / "bot.sqlite3"))
            database.initialize()
            repository = UserRepository(database)

            repository.ensure_user_exists(
                telegram_id=123,
                first_name="Test",
                last_name="User",
                username="test",
                language_code="ru",
                registered_at="2026-12-05 15:00:00 UTC",
            )
            old = repository.save_vpn_registration(
                telegram_id=123,
                xui_inbound_id=1,
                xui_client_id="old-client",
                qr_payload="vmess://old",
                qr_image_path="/tmp/old.png",
                issued_at="2026-12-05 15:00:00 UTC",
                expires_at="2026-12-12 15:00:00 UTC",
            )
            request = repository.create_reissue_request(
                telegram_id=123,
                vpn_registration_id=old["id"],
                xui_client_id="old-client",
                requested_at="2026-12-05 15:30:00 UTC",
            )
            self.assertIsNotNone(request)
            assert request is not None
            self.assertIsNotNone(repository.claim_reissue_request(request["id"]))

            replacement = (
                repository.replace_vpn_registration_and_approve_reissue(
                    reissue_request_id=request["id"],
                    handled_by=777,
                    handled_at="2026-12-05 15:31:00 UTC",
                    old_registration_id=old["id"],
                    telegram_id=123,
                    xui_inbound_id=1,
                    xui_client_id="new-client",
                    qr_payload="vmess://new",
                    qr_image_path="/tmp/new.png",
                    issued_at="2026-12-05 15:31:00 UTC",
                    expires_at="2026-12-12 15:00:00 UTC",
                )
            )

            old_after = repository.get_vpn_registration(old["id"])
            latest = repository.latest_vpn_registration(123)
            completed = repository.get_reissue_request(request["id"])
            self.assertEqual(old_after["deleted_from_xui"], 1)
            self.assertEqual(latest["id"], replacement["id"])
            self.assertEqual(completed["status"], "approved")
            self.assertEqual(completed["handled_by"], 777)

    def test_replace_registration_is_atomic_for_reissue(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Database(str(Path(directory) / "bot.sqlite3"))
            database.initialize()
            repository = UserRepository(database)

            repository.ensure_user_exists(
                telegram_id=123,
                first_name="Test",
                last_name="User",
                username="test",
                language_code="ru",
                registered_at="2026-12-05 15:00:00 UTC",
            )
            old = repository.save_vpn_registration(
                telegram_id=123,
                xui_inbound_id=1,
                xui_client_id="old-client",
                qr_payload="vmess://old",
                qr_image_path="/tmp/old.png",
                issued_at="2026-12-05 15:00:00 UTC",
                expires_at="2026-12-12 15:00:00 UTC",
            )

            replacement = repository.replace_vpn_registration(
                old_registration_id=old["id"],
                telegram_id=123,
                xui_inbound_id=1,
                xui_client_id="new-client",
                qr_payload="vmess://new",
                qr_image_path="/tmp/new.png",
                issued_at="2026-12-06 09:00:00 UTC",
                expires_at="2026-12-13 09:00:00 UTC",
            )

            old_after = repository.get_vpn_registration(old["id"])
            latest = repository.latest_vpn_registration(123)
            self.assertEqual(old_after["deleted_from_xui"], 1)
            self.assertEqual(replacement["xui_client_id"], "new-client")
            self.assertEqual(latest["id"], replacement["id"])

    def test_replace_registration_failure_keeps_old_registration(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Database(str(Path(directory) / "bot.sqlite3"))
            database.initialize()
            repository = UserRepository(database)

            repository.ensure_user_exists(
                telegram_id=123,
                first_name="Test",
                last_name="User",
                username="test",
                language_code="ru",
                registered_at="2026-12-05 15:00:00 UTC",
            )
            old = repository.save_vpn_registration(
                telegram_id=123,
                xui_inbound_id=1,
                xui_client_id="old-client",
                qr_payload="vmess://old",
                qr_image_path="/tmp/old.png",
                issued_at="2026-12-05 15:00:00 UTC",
                expires_at="2026-12-12 15:00:00 UTC",
            )

            with self.assertRaises(sqlite3.IntegrityError):
                repository.replace_vpn_registration(
                    old_registration_id=old["id"],
                    telegram_id=123,
                    xui_inbound_id=1,
                    xui_client_id="new-client",
                    qr_payload=None,
                    qr_image_path="/tmp/new.png",
                    issued_at="2026-12-06 09:00:00 UTC",
                    expires_at="2026-12-13 09:00:00 UTC",
                )

            old_after = repository.get_vpn_registration(old["id"])
            latest = repository.latest_vpn_registration(123)
            self.assertEqual(old_after["deleted_from_xui"], 0)
            self.assertEqual(latest["id"], old["id"])

    def test_claim_is_atomic_and_approved_requires_processing(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Database(str(Path(directory) / "bot.sqlite3"))
            database.initialize()
            repository = UserRepository(database)

            repository.ensure_user_exists(
                telegram_id=123,
                first_name="Test",
                last_name="User",
                username="test",
                language_code="ru",
                registered_at="2026-12-05 15:00:00 UTC",
            )
            registration = repository.save_vpn_registration(
                telegram_id=123,
                xui_inbound_id=1,
                xui_client_id="old-client",
                qr_payload="vmess://old",
                qr_image_path="/tmp/old.png",
                issued_at="2026-12-05 15:00:00 UTC",
                expires_at="2026-12-12 15:00:00 UTC",
            )
            request = repository.create_reissue_request(
                telegram_id=123,
                vpn_registration_id=registration["id"],
                xui_client_id="old-client",
                requested_at="2026-12-05 15:30:00 UTC",
            )

            self.assertIsNotNone(request)
            request_id = request["id"]
            self.assertIsNotNone(repository.claim_reissue_request(request_id))
            self.assertIsNone(repository.claim_reissue_request(request_id))
            self.assertIsNotNone(repository.release_reissue_request(request_id))
            self.assertIsNotNone(repository.claim_reissue_request(request_id))
            self.assertIsNotNone(
                repository.handle_reissue_request(
                    request_id,
                    777,
                    "2026-12-05 15:31:00 UTC",
                    "approved",
                )
            )
            completed = repository.get_reissue_request(request_id)
            self.assertEqual(completed["status"], "approved")


class CallbackAnswerTests(unittest.IsolatedAsyncioTestCase):
    async def test_reissue_deletes_old_client_successfully(self):
        xui = SimpleNamespace(
            delete_client=AsyncMock(),
        )

        deleted = await _revoke_old_reissue_client(
            xui,
            "old@example",
            123,
        )

        xui.delete_client.assert_awaited_once_with("old@example")
        self.assertTrue(deleted)

    async def test_reissue_delete_failure_does_not_disable_old_client(self):
        xui = SimpleNamespace(
            delete_client=AsyncMock(
                side_effect=XUIServiceError("delete failed")
            ),
        )

        deleted = await _revoke_old_reissue_client(
            xui,
            "old@example",
            123,
        )

        xui.delete_client.assert_awaited_once_with("old@example")
        self.assertFalse(deleted)

    async def test_extension_parse_error_answers_callback_once(self):
        callback = SimpleNamespace(
            from_user=SimpleNamespace(id=777),
            message=object(),
            data="vpn_extend_invalid:123",
            answer=AsyncMock(),
        )

        await handle_vpn_extension_admin(
            callback,
            MagicMock(),
            MagicMock(),
        )

        callback.answer.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
