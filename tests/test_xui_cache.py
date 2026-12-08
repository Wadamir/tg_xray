import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from bot.services.xui import XUIService


class XUIClientCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_client_state_falls_back_to_unique_tg_id(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
            clients_cache_ttl_seconds=20,
        )
        xui._fetch_client_usage = AsyncMock(return_value=[{
            "id": "current-client",
            "tgId": 123,
            "email": "tg_123_current",
            "expiryTime": 2000000000000,
            "enable": True,
        }])

        client = await xui.get_client_state("stale-client-id", 123)

        self.assertIsNotNone(client)
        assert client is not None
        self.assertEqual(client["id"], "current-client")

    async def test_get_client_state_rejects_multiple_tg_id_matches(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
            clients_cache_ttl_seconds=20,
        )
        xui._fetch_client_usage = AsyncMock(return_value=[
            {"id": "client-1", "tgId": 123},
            {"id": "client-2", "tgId": 123},
        ])

        client = await xui.get_client_state("missing-client", 123)

        self.assertIsNone(client)

    async def test_get_client_state_fallback_ignores_manual_client_email(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
            clients_cache_ttl_seconds=20,
        )
        xui._fetch_client_usage = AsyncMock(return_value=[{
            "id": "manual-client",
            "tgId": 123,
            "email": "vip-manual",
            "expiryTime": 2000000000000,
            "enable": True,
        }])

        client = await xui.get_client_state("missing-client", 123)

        self.assertIsNone(client)

    async def test_get_client_state_strict_rejects_replacement_fallback(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
            clients_cache_ttl_seconds=20,
        )
        xui._fetch_client_usage = AsyncMock(return_value=[{
            "id": "replacement-client",
            "tgId": 123,
            "email": "tg_123_replacement",
        }])

        client = await xui.get_client_state(
            "old-client",
            123,
            allow_fallback=False,
        )

        self.assertIsNone(client)

    async def test_wait_for_client_state_retries_until_visible(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
        )
        xui.invalidate_clients_cache = AsyncMock()
        xui.get_client_state = AsyncMock(
            side_effect=[None, {"id": "new-client"}]
        )

        visible = await xui.wait_for_client_state(
            "new-client",
            123,
            present=True,
            attempts=3,
            delay_seconds=0,
        )

        self.assertTrue(visible)
        self.assertEqual(xui.get_client_state.await_count, 2)

    async def test_delete_clients_for_telegram_keeps_no_duplicates(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
        )
        xui.list_client_usage = AsyncMock(return_value=[
            {"tgId": 123, "email": "tg_123_old", "id": "old-1"},
            {"tgId": "123", "email": "tg_123_keep", "id": "keep-1"},
            {"tgId": 123, "email": "vip-manual", "id": "manual-1"},
            {"tgId": 456, "email": "tg_456_other", "id": "other-1"},
        ])
        xui.delete_client = AsyncMock()
        xui.invalidate_clients_cache = AsyncMock()

        deleted = await xui.delete_clients_for_telegram(
            123,
            keep_client_id="keep-1",
        )

        self.assertEqual(deleted, 1)
        xui.delete_client.assert_awaited_once_with(
            "tg_123_old",
            invalidate_cache=False,
        )

    async def test_add_client_preserves_traffic_usage_and_limit(self):
        class FakeResponse:
            status = 200

            async def text(self):
                return '{"success": true}'

        class FakePostContext:
            async def __aenter__(self):
                return FakeResponse()

            async def __aexit__(self, exc_type, exc, tb):
                return False

        session = MagicMock()
        session.post.return_value = FakePostContext()
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
        )

        await xui._add_client(
            session,
            {"id": 1, "protocol": "vless"},
            "new-client",
            "tg_123_new",
            123,
            2000000000000,
            "test",
            total_gb=100,
            used_up=60,
            used_down=40,
        )

        client_payload = session.post.call_args.kwargs["json"]["client"]
        self.assertEqual(client_payload["totalGB"], 100)
        self.assertEqual(client_payload["up"], 60)
        self.assertEqual(client_payload["down"], 40)

    async def test_session_is_reused_and_closed(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
        )

        first = await xui._get_session()
        second = await xui._get_session()

        self.assertIs(first, second)
        await xui.close()
        self.assertTrue(first.closed)

    async def test_repeated_usage_calls_use_cache(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
            clients_cache_ttl_seconds=20,
        )
        xui._fetch_client_usage = AsyncMock(
            return_value=[{"id": "uuid-1", "email": "tg_1"}]
        )

        first = await xui.list_client_usage()
        second = await xui.list_client_usage()

        self.assertEqual(first, [{"id": "uuid-1", "email": "tg_1"}])
        self.assertEqual(second, first)
        xui._fetch_client_usage.assert_awaited_once()

    async def test_parallel_usage_calls_share_one_fetch(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
            clients_cache_ttl_seconds=20,
        )

        async def fetch():
            await asyncio.sleep(0.01)
            return [{"id": "uuid-1"}]

        xui._fetch_client_usage = AsyncMock(side_effect=fetch)

        results = await asyncio.gather(
            xui.list_client_usage(),
            xui.list_client_usage(),
            xui.list_client_usage(),
        )

        self.assertTrue(all(result == [{"id": "uuid-1"}] for result in results))
        xui._fetch_client_usage.assert_awaited_once()

    async def test_invalidation_forces_refresh(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
            clients_cache_ttl_seconds=20,
        )
        xui._fetch_client_usage = AsyncMock(
            side_effect=[
                [{"id": "uuid-1"}],
                [{"id": "uuid-2"}],
            ]
        )

        await xui.list_client_usage()
        await xui._invalidate_clients_cache()
        refreshed = await xui.list_client_usage()

        self.assertEqual(refreshed, [{"id": "uuid-2"}])
        self.assertEqual(xui._fetch_client_usage.await_count, 2)

    def test_client_email_is_unique_and_uses_issue_date(self):
        with patch("bot.services.xui.uuid.uuid4") as uuid4:
            uuid4.side_effect = [
                MagicMock(hex="111111111111"),
                MagicMock(hex="222222222222"),
            ]
            first = XUIService.build_client_email(
                123,
                "2026-12-05 15:41:27 UTC",
            )
            second = XUIService.build_client_email(
                123,
                "2026-12-05 15:41:27 UTC",
            )

        self.assertEqual(first, "tg_123_2026-12-05_11111111")
        self.assertEqual(second, "tg_123_2026-12-05_22222222")
        self.assertNotEqual(first, second)

    async def test_get_client_state_fallback_recovers_unique_telegram_id(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
        )
        xui.list_client_usage = AsyncMock(
            return_value=[{
                "id": "other-client",
                "tgId": "123",
                "email": "tg_123_2026-12-05_11111111",
            }]
        )

        result = await xui.get_client_state("missing-client", 123)

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["id"], "other-client")

    async def test_base_path_discovery_is_only_requested_once(self):
        xui = XUIService(
            panel_url="https://127.0.0.1:8443/panel/",
            api_token="test",
        )
        session = MagicMock()
        session.get = AsyncMock()
        xui._base_path_discovered = True
        xui.panel_url = "https://127.0.0.1:8443/panel/"

        await xui._discover_base_path(session)
        await xui._discover_base_path(session)

        session.get.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
