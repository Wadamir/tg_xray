import asyncio
import aiohttp
import re
from datetime import datetime, timezone
from html import escape

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.admin.system import collect_system_metrics
from bot.admin.access import is_admin_message, is_privileged
from bot.config.settings import settings
from bot.i18n import text
from bot.repositories.user_repository import UserRepository
from bot.services.xui import XUIService, XUIServiceError
router = Router()
router.message.filter(is_admin_message)


def _sender_id(message: Message) -> int | None:
    sender = message.from_user
    return sender.id if sender is not None else None


def _admin(
    message: Message,
    user_repository: UserRepository,
    required_role: str,
) -> bool:
    if not is_privileged(message):
        return False
    sender_id = _sender_id(message)
    if sender_id is None:
        return False
    user = user_repository.get(sender_id)
    if not user:
        return False
    return user.get("active_role") == required_role


def _display_name(row: dict) -> str:
    name = " ".join(
        part
        for part in (row.get("first_name"), row.get("last_name"))
        if part
    )
    if name:
        return name
    if row.get("username"):
        return f"@{row['username']}"
    return str(row["telegram_id"])


def _bytes_to_gb(value: int) -> float:
    return round(max(int(value or 0), 0) / (1024 * 1024 * 1024), 2)


def _bytes_to_mb(value: int) -> str:
    mb = max(int(value or 0), 0) / (1024 * 1024)
    return f"{mb:.1f}"


def _client_traffic(client: dict) -> tuple[int, int]:
    traffic = client.get("traffic")
    if isinstance(traffic, dict):
        up = int(traffic.get("up", 0) or 0)
        down = int(traffic.get("down", 0) or 0)
        if up or down:
            return up, down
    return (
        int(client.get("up", 0) or 0),
        int(client.get("down", 0) or 0),
    )


def _telegram_display(user_repository: UserRepository, telegram_id: int | str | None) -> str:
    if telegram_id in (None, "", 0, "0"):
        return "—"
    try:
        user = user_repository.get(int(telegram_id))
    except (TypeError, ValueError):
        return "—"
    if not user:
        return str(telegram_id)
    name = " ".join(
        part
        for part in (user.get("first_name"), user.get("last_name"))
        if part
    )
    if name:
        return name
    if user.get("username"):
        return f"@{user['username']}"
    return str(telegram_id)


def _client_issued_date(client: dict) -> str | None:
    values = (
        client.get("email"),
        client.get("subId"),
        client.get("sub_id"),
    )
    for value in values:
        if not isinstance(value, str):
            continue
        match = re.search(r"(20\d{2}-\d{2}-\d{2})(?:$|[^0-9])", value)
        if match:
            return match.group(1)
    return None


@router.message(Command("system"))
async def handle_admin_system(
    message: Message,
    user_repository: UserRepository,
    required_role: str = "admin",
) -> None:
    if not _admin(message, user_repository, required_role):
        await message.answer(text("en", "admin_access_denied"))
        return

    sender_id = _sender_id(message)
    if sender_id is None:
        await message.answer(text("en", "admin_access_denied"))
        return
    user = user_repository.get(sender_id)
    language = user["language"] if user else "en"
    metrics = await asyncio.to_thread(collect_system_metrics)
    memory = metrics["memory"]
    disk = metrics["disk"]
    if required_role == "moderator":
        await message.answer(
            text(
                language,
                "admin_system_compact",
                cpu_percent=metrics["cpu_percent"],
                uptime=metrics["uptime"],
                memory_percent=memory["percent"],
                bot_rss_mb=metrics["bot_rss_mb"],
                disk_percent=disk["percent"],
                disk_path=metrics["disk_path"],
            )
        )
        return

    cpu_1_min = metrics["cpu_1_min"]
    cpu_1_hour = metrics["cpu_1_hour"]
    cpu_24_hours = metrics["cpu_24_hours"]
    total_load = max(cpu_1_min, cpu_1_hour, cpu_24_hours)
    cpu_count = max(metrics["cpu_count"], 1)
    if total_load < cpu_count * 0.7:
        load_indicator = "🟢"
    elif total_load < cpu_count:
        load_indicator = "🟡"
    else:
        load_indicator = "🔴"
    await message.answer(
        text(
            language,
            "admin_system",
            load_indicator=load_indicator,
            cpu_percent=metrics["cpu_percent"],
            cpu_count=metrics["cpu_count"],
            cpu_1_min=cpu_1_min,
            cpu_1_hour=cpu_1_hour,
            cpu_24_hours=cpu_24_hours,
            uptime=metrics["uptime"],
            memory_used=memory["used_mb"],
            memory_total=memory["total_mb"],
            memory_percent=memory["percent"],
            disk_used=disk["used_gb"],
            disk_total=disk["total_gb"],
            disk_free=disk["free_gb"],
            disk_percent=disk["percent"],
        )
    )


@router.message(Command("users"))
async def handle_admin_users(
    message: Message,
    user_repository: UserRepository,
    required_role: str = "admin",
) -> None:
    if not _admin(message, user_repository, required_role):
        await message.answer(text("ru", "admin_access_denied"))
        return

    users = user_repository.admin_users(limit=20)
    if not users:
        await message.answer(text("ru", "admin_users_empty"))
        return

    now = datetime.now(timezone.utc)
    lines = [text("ru", "admin_users_title", count=len(users))]
    for row in users:
        name = escape(_display_name(row))
        issued = row.get("issued_at") or "—"
        expires = row.get("expires_at") or "—"
        status = "—"
        if expires != "—":
            try:
                expires_dt = datetime.strptime(
                    expires,
                    "%Y-%m-%d %H:%M:%S UTC",
                ).replace(tzinfo=timezone.utc)
                remaining = expires_dt - now
                if remaining.total_seconds() <= 0:
                    status = text("ru", "admin_vpn_expired")
                else:
                    hours = int(remaining.total_seconds() // 3600)
                    status = text(
                        "ru",
                        "admin_vpn_remaining",
                        days=hours // 24,
                        hours=hours % 24,
                        minutes=int((remaining.total_seconds() % 3600) // 60),
                    )
            except (TypeError, ValueError):
                status = "—"

        lines.append(
            text(
                "ru",
                "admin_user_row",
                telegram_id=row["telegram_id"],
                name=name,
                registered_at=row["registered_at"],
                issued_at=issued,
                expires_at=expires,
                status=status,
                language=row["language"],
            )
        )

    await message.answer("\n\n".join(lines))


@router.message(Command("stats"))
async def handle_admin_stats(
    message: Message,
    user_repository: UserRepository,
    required_role: str = "admin",
    xui_service: XUIService | None = None,
) -> None:
    if not _admin(message, user_repository, required_role):
        await message.answer(text("en", "admin_access_denied"))
        return

    sender_id = _sender_id(message)
    if sender_id is None:
        await message.answer(text("en", "admin_access_denied"))
        return
    user = user_repository.get(sender_id)
    language = user["language"] if user else "ru"
    now_dt = datetime.now(timezone.utc)
    now = now_dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    stats = user_repository.admin_stats(now)

    xui = xui_service or XUIService(
        panel_url=settings.xui_panel_url,
        host_header=settings.xui_panel_host_header,
        api_token=settings.xui_api_token,
        username=settings.xui_username,
        password=settings.xui_password,
        inbound_id=settings.xui_inbound_id,
        free_group=settings.xui_free_group,
        paid_group=settings.xui_paid_group,
        vip_group=settings.xui_vip_group,
        verify_ssl=settings.xui_verify_ssl,
        limit_hwid=settings.xui_limit_hwid,
    )
    try:
        inbounds = await xui.list_inbounds()
        clients = await xui.list_client_usage()
        groups = await xui.list_client_groups()

        today_prefix = now[:10]
        xui_total_clients = len(clients)
        xui_today_clients = sum(
            1
            for client in clients
            if _client_issued_date(client) == today_prefix
        )
        xui_active_clients = 0
        now_ms = int(now_dt.timestamp() * 1000)

        inbound_ids = ", ".join(str(inbound["id"]) for inbound in inbounds)
        if not inbound_ids:
            inbound_ids = "—"

        client_lines = []
        inactive_clients = 0
        for client in clients:
            up, down = _client_traffic(client)
            traffic = _bytes_to_mb(up + down)
            expiry_time = int(client.get("expiryTime", 0) or 0)
            limit_bytes = max(int(client.get("totalGB", 0) or 0), 0)
            is_enabled = bool(client.get("enable", True))
            is_not_expired = expiry_time == 0 or expiry_time > now_ms
            is_not_limited = limit_bytes == 0 or up + down < limit_bytes
            if is_enabled and is_not_expired and is_not_limited:
                xui_active_clients += 1
            if not is_enabled or not is_not_expired or not is_not_limited:
                inactive_clients += 1
            if expiry_time > 0:
                expiry_dt = datetime.fromtimestamp(expiry_time / 1000, timezone.utc)
                remaining = expiry_dt - now_dt
                if remaining.total_seconds() <= 0:
                    continue
                hours = int(remaining.total_seconds() // 3600)
                duration = text(
                    language,
                    "3xui_remaining",
                    days=hours // 24,
                    hours=hours % 24,
                )
            else:
                duration = "∞"
            if not is_enabled or not is_not_limited:
                continue
            telegram_id = client.get("tgId") or client.get("tg_id")
            if telegram_id in (None, "", 0, "0"):
                telegram_name = escape(text(language, "3xui_not_tg_client"))
            else:
                telegram_name = escape(
                    _telegram_display(user_repository, telegram_id)
                )
            enabled = "●" if client.get("enable", True) else "○"
            client_lines.append(
                f"{enabled} <code>{telegram_name}</code> | "
                f"{traffic} MB | {duration}"
            )

        if not client_lines:
            client_lines.append(text(language, "3xui_active_clients_empty"))
        if len(client_lines) > 30:
            shown = client_lines[:30]
            shown.append(
                text(
                    language,
                    "3xui_clients_truncated",
                    total=len(client_lines),
                )
            )
            client_lines = shown

        group_values = []
        for group in groups:
            name = escape(str(group.get("name") or group.get("groupName") or "—"))
            count = group.get("clientCount")
            if count is None:
                count = group.get("clients")
            if count is None:
                count = group.get("memberCount")
            if count is None:
                count = group.get("count")
            if count is None:
                count = group.get("members")
            if count is None:
                count = 0
            group_values.append(f"{name}: {count}")
        if not group_values:
            group_values.append(text(language, "3xui_groups_empty"))
        group_line = " | ".join(group_values)

        xui_text = text(
            language,
            "admin_3xui_stats",
            inbound_total=len(inbounds),
            inbound_ids=inbound_ids,
            clients="\n".join(client_lines),
            inactive_clients=inactive_clients,
            groups=group_line,
        )
    except (XUIServiceError, aiohttp.ClientError, TimeoutError):
        xui_total_clients = 0
        xui_today_clients = 0
        xui_active_clients = 0
        xui_text = text(language, "admin_3xui_stats_unavailable")

    base_text = text(
        language,
        "admin_stats",
        total_users=stats["total_users"],
        registered_today=stats["registered_today"],
        total_registrations=xui_total_clients,
        registrations_today=xui_today_clients,
        active_users=xui_active_clients,
        active_vpn=xui_active_clients,
        total_visits=stats["total_visits"],
        visits_today=stats["visits_today"],
    )

    await message.answer(
        base_text + "\n\n" + xui_text
    )
