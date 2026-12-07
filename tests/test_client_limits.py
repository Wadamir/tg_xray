import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from bot.workers.client_limits import (
    _find_matching_client,
    _is_limit_reached,
    run_client_limit_worker,
)


class ClientLimitMatchingTests(unittest.TestCase):
    def test_reads_totalgb_as_bytes_even_when_value_is_small(self):
        reached, _, limit, reason = _is_limit_reached({
            "up": 10,
            "down": 10,
            "totalGB": 20,
        })

        self.assertTrue(reached)
        self.assertEqual(limit, 20)
        self.assertEqual(reason, "traffic_limit")

    def test_reads_totalgb_as_bytes_when_value_is_large(self):
        limit_in_bytes = 20 * 1024 * 1024 * 1024
        reached, _, limit, reason = _is_limit_reached({
            "up": limit_in_bytes,
            "down": 0,
            "totalGB": limit_in_bytes,
        })

        self.assertTrue(reached)
        self.assertEqual(limit, limit_in_bytes)
        self.assertEqual(reason, "traffic_limit")

    def test_matches_by_xui_client_uuid_not_email(self):
        clients = [
            {
                "id": "uuid-client-1",
                "email": "tg_123_2026-12-04",
            }
        ]
        registration = {
            "xui_client_id": "uuid-client-1",
        }

        matching = _find_matching_client(clients, registration)

        self.assertEqual(matching["email"], "tg_123_2026-12-04")

    def test_does_not_match_email_against_uuid(self):
        clients = [
            {
                "id": "uuid-client-1",
                "email": "tg_123_2026-12-04",
            }
        ]
        registration = {
            "xui_client_id": "tg_123_2026-12-04",
        }

        matching = _find_matching_client(clients, registration)

        self.assertIsNone(matching)

    def test_matches_trojan_password_and_nested_settings(self):
        clients = [{
            "settings": '{"clients":[{"password":"trojan-client-1","email":"tg_123"}]}',
        }]
        registration = {
            "xui_client_id": "trojan-client-1",
        }

        matching = _find_matching_client(clients, registration)

        self.assertEqual(matching["email"], "tg_123")


class ClientLimitWorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_worker_suspends_missing_registration(self):
        repository = MagicMock()
        repository.active_vpn_registrations.return_value = [{
            "id": 10,
            "telegram_id": 123,
            "xui_inbound_id": 1,
            "xui_client_id": "missing-client",
        }]

        xui = MagicMock()
        xui.list_client_usage = AsyncMock(return_value=[])
        xui.invalidate_clients_cache = AsyncMock()

        async def stop_sleep(_):
            raise asyncio.CancelledError

        with unittest.mock.patch(
            "bot.workers.client_limits.asyncio.sleep",
            side_effect=stop_sleep,
        ):
            with self.assertRaises(asyncio.CancelledError):
                await run_client_limit_worker(
                    repository,
                    xui,
                    interval_seconds=300,
                )

        repository.mark_registration_suspended.assert_not_called()

    async def test_worker_requires_two_missing_responses(self):
        repository = MagicMock()
        repository.active_vpn_registrations.return_value = [{
            "id": 12,
            "telegram_id": 123,
            "xui_inbound_id": 1,
            "xui_client_id": "missing-client",
            "issued_at": "2020-01-01 00:00:00 UTC",
        }]

        xui = MagicMock()
        xui.list_client_usage = AsyncMock(return_value=[{
            "id": "another-client",
            "email": "tg_123_another",
        }])
        xui.invalidate_clients_cache = AsyncMock()

        sleep_calls = 0

        async def stop_after_two_cycles(_):
            nonlocal sleep_calls
            sleep_calls += 1
            if sleep_calls >= 2:
                raise asyncio.CancelledError

        with unittest.mock.patch(
            "bot.workers.client_limits.asyncio.sleep",
            side_effect=stop_after_two_cycles,
        ):
            with self.assertRaises(asyncio.CancelledError):
                await run_client_limit_worker(
                    repository,
                    xui,
                    interval_seconds=300,
                )

        repository.mark_registration_suspended.assert_called_once_with(12)

    async def test_worker_suspends_already_disabled_registration(self):
        repository = MagicMock()
        repository.active_vpn_registrations.return_value = [{
            "id": 11,
            "telegram_id": 123,
            "xui_inbound_id": 1,
            "xui_client_id": "disabled-client",
        }]

        xui = MagicMock()
        xui.list_client_usage = AsyncMock(return_value=[{
            "id": "disabled-client",
            "email": "tg_123_disabled",
            "enable": False,
            "up": 20,
            "down": 0,
            "totalGB": 20,
        }])
        xui.invalidate_clients_cache = AsyncMock()

        async def stop_sleep(_):
            raise asyncio.CancelledError

        with unittest.mock.patch(
            "bot.workers.client_limits.asyncio.sleep",
            side_effect=stop_sleep,
        ):
            with self.assertRaises(asyncio.CancelledError):
                await run_client_limit_worker(
                    repository,
                    xui,
                    interval_seconds=300,
                )

        repository.mark_registration_suspended.assert_called_once_with(11)

    async def test_worker_suspends_instead_of_deleting_registration(self):
        repository = MagicMock()
        repository.active_vpn_registrations.return_value = [{
            "id": 10,
            "telegram_id": 123,
            "xui_inbound_id": 1,
            "xui_client_id": "uuid-client-1",
        }]
        repository.save_limit_event = MagicMock()

        xui = MagicMock()
        xui.list_client_usage = AsyncMock(return_value=[{
            "id": "uuid-client-1",
            "email": "tg_123_2026-12-05_11111111",
            "enable": True,
            "up": 20,
            "down": 0,
            "totalGB": 20,
        }])
        xui.set_client_enabled = AsyncMock()
        xui.delete_client = AsyncMock()
        xui.invalidate_clients_cache = AsyncMock()

        async def stop_sleep(_):
            raise asyncio.CancelledError

        with unittest.mock.patch(
            "bot.workers.client_limits.asyncio.sleep",
            side_effect=stop_sleep,
        ):
            with self.assertRaises(asyncio.CancelledError):
                await run_client_limit_worker(repository, xui, interval_seconds=300)

        xui.set_client_enabled.assert_awaited_once()
        self.assertFalse(
            xui.set_client_enabled.await_args.args[1]
            if len(xui.set_client_enabled.await_args.args) > 1
            else xui.set_client_enabled.await_args.kwargs["enabled"]
        )
        xui.delete_client.assert_not_awaited()
        repository.mark_registration_deleted.assert_not_called()


if __name__ == "__main__":
    unittest.main()
