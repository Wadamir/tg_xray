import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

from bot.repositories.user_repository import UserRepository
from bot.services.xui import XUIService


logger = logging.getLogger(__name__)


def _is_limit_reached(client: dict) -> tuple[bool, int, int, str]:
    used = int(client.get("up", 0) or 0) + int(client.get("down", 0) or 0)
    raw_limit = client.get("totalGB", client.get("total", 0))
    try:
        raw_limit = int(raw_limit or 0)
    except (TypeError, ValueError):
        raw_limit = 0
    limit_bytes = max(raw_limit, 0)

    expiry_time = int(client.get("expiryTime", 0) or 0)
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    if expiry_time > 0 and now_ms >= expiry_time:
        return True, used, limit_bytes, "expired"
    if limit_bytes > 0 and used >= limit_bytes:
        return True, used, limit_bytes, "traffic_limit"
    return False, used, limit_bytes, ""


def _find_matching_client(
    clients: list[dict],
    registration: dict,
) -> dict | None:
    xui_client_id = str(registration.get("xui_client_id") or "").strip()
    if not xui_client_id:
        return None

    def walk(value):
        if isinstance(value, dict):
            yield value
            settings_value = value.get("settings")
            if isinstance(settings_value, str):
                try:
                    settings_value = json.loads(settings_value)
                except json.JSONDecodeError:
                    settings_value = None
            if settings_value is not None:
                yield from walk(settings_value)
            for nested in value.values():
                if isinstance(nested, (dict, list)):
                    yield from walk(nested)
        elif isinstance(value, list):
            for nested in value:
                yield from walk(nested)

    for client in walk(clients):
        candidates = (
            client.get("id"),
            client.get("password"),
            client.get("subId"),
            client.get("sub_id"),
        )
        if any(
            str(candidate or "").strip() == xui_client_id
            for candidate in candidates
        ):
            return client
    return None


async def run_client_limit_worker(
    repository: UserRepository,
    xui: XUIService,
    interval_seconds: int = 300,
) -> None:
    missing_counts: dict[int, int] = {}
    while True:
        deleted_any = False
        try:
            registrations = await asyncio.to_thread(
                repository.active_vpn_registrations
            )
            clients = await xui.list_client_usage()
            if not clients:
                await asyncio.sleep(interval_seconds)
                continue

            for registration in registrations:
                matching = _find_matching_client(clients, registration)
                if not matching:
                    try:
                        issued_at = datetime.strptime(
                            registration.get("issued_at", ""),
                            "%Y-%m-%d %H:%M:%S UTC",
                        ).replace(tzinfo=timezone.utc)
                        registration_age = datetime.now(timezone.utc) - issued_at
                    except (TypeError, ValueError):
                        registration_age = timedelta.max
                    grace = timedelta(seconds=max(interval_seconds * 2, 1))
                    if registration_age < grace:
                        continue

                    registration_id = registration["id"]
                    missing_counts[registration_id] = (
                        missing_counts.get(registration_id, 0) + 1
                    )
                    if missing_counts[registration_id] >= 2:
                        await asyncio.to_thread(
                            repository.mark_registration_suspended,
                            registration_id,
                        )
                        missing_counts.pop(registration_id, None)
                    continue
                missing_counts.pop(registration["id"], None)
                client_email = str(matching.get("email") or "").strip()
                if not client_email:
                    continue

                reached, used, limit, reason = _is_limit_reached(matching)
                if not reached:
                    continue
                if not bool(matching.get("enable", True)):
                    await asyncio.to_thread(
                        repository.mark_registration_suspended,
                        registration["id"],
                    )
                    continue

                await xui.set_client_enabled(
                    matching,
                    enabled=False,
                )
                deleted_any = True
                detected_at = datetime.now(timezone.utc).strftime(
                    "%Y-%m-%d %H:%M:%S UTC"
                )
                await asyncio.to_thread(
                    repository.save_limit_event,
                    telegram_id=registration["telegram_id"],
                    xui_client_id=registration["xui_client_id"],
                    xui_inbound_id=registration["xui_inbound_id"],
                    used_bytes=used,
                    limit_bytes=limit,
                    reason=reason,
                    detected_at=detected_at,
                )
                await asyncio.to_thread(
                    repository.mark_registration_suspended,
                    registration["id"],
                )
                logger.info(
                    "VPN client suspended after limit: telegram_id=%s "
                    "email=%s reason=%s [success]",
                    registration["telegram_id"],
                    client_email,
                    reason,
                )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Client limit check failed: %s", exc)
        finally:
            if deleted_any:
                await xui.invalidate_clients_cache()

        await asyncio.sleep(interval_seconds)
