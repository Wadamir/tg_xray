from datetime import datetime, timedelta, timezone
from html import escape
import logging
import sqlite3

import aiohttp
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery

from bot.admin.access import is_privileged_id
from bot.i18n import text
from bot.keyboards.main import (
    vpn_extension_admin_keyboard,
)
from bot.repositories.user_repository import UserRepository
from bot.services.vpn_extension_service import (
    ExtensionRequestConflict,
    InvalidExtensionRequest,
    MissingVPNClient,
    VPNTrafficLimitReached,
    VPNExtensionService,
)
from bot.services.xui import XUIService, XUIServiceError
from bot.utils.time_utils import format_remaining_text


router = Router()
logger = logging.getLogger(__name__)


def _callback_is_privileged(callback: CallbackQuery) -> bool:
    if callback.from_user is None:
        return False
    return is_privileged_id(callback.from_user.id)


@router.callback_query(F.data.startswith("vpn_extend_"))
async def handle_vpn_extension_admin(
    callback: CallbackQuery,
    user_repository: UserRepository,
    vpn_extension_service: VPNExtensionService,
) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return
    if not _callback_is_privileged(callback):
        await callback.answer(text("ru", "admin_access_denied"), show_alert=True)
        return
    try:
        action, request_id_text = callback.data.split(":", 1)
        hours = int(action.removeprefix("vpn_extend_"))
        request_id = int(request_id_text)
    except (AttributeError, ValueError):
        await callback.answer(text("ru", "invalid_command"), show_alert=True)
        return
    try:
        approval = await vpn_extension_service.approve(
            request_id,
            hours,
            callback.from_user.id,
        )
    except InvalidExtensionRequest:
        await callback.answer(text("ru", "invalid_command"), show_alert=True)
        return
    except (MissingVPNClient, ExtensionRequestConflict):
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return
    except VPNTrafficLimitReached:
        await callback.answer(
            text("ru", "vpn_extension_traffic_limit"),
            show_alert=True,
        )
        return
    except sqlite3.Error:
        logger.exception(
            "VPN extension database failure request_id=%s admin_id=%s",
            request_id,
            callback.from_user.id,
        )
        await callback.answer(
            text("ru", "vpn_extension_failed"),
            show_alert=True,
        )
        return
    except (
        XUIServiceError,
        aiohttp.ClientError,
        TimeoutError,
    ):
        logger.exception(
            "VPN extension failed for request_id=%s admin_id=%s",
            request_id,
            callback.from_user.id,
        )
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return

    request = approval.request
    user = approval.owner
    expires_at = approval.expires_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    remaining_text = format_remaining_text(
        user["language"] if user else "ru",
        approval.remaining.total_seconds(),
    )
    language = user["language"] if user else "ru"
    admin_name = " ".join(
        part
        for part in (
            user.get("first_name") if user else None,
            user.get("last_name") if user else None,
        )
        if part
    )
    if not admin_name:
        admin_name = (
            f"@{user['username']}"
            if user and user.get("username")
            else str(request["telegram_id"])
        )
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            logger.warning(
                "Could not remove VPN extension buttons from admin message",
                exc_info=True,
            )
    try:
        await callback.bot.send_message(
            chat_id=request["telegram_id"],
            text=text(
                language,
                "vpn_extension_approved",
                hours=hours,
                expires_at=expires_at,
                remaining=remaining_text,
            ),
        )
    except Exception:
        logger.exception(
            "Could not notify user about approved VPN extension request_id=%s",
            request_id,
        )

    try:
        await callback.bot.send_message(
            chat_id=callback.from_user.id,
            text=text(
                "ru",
                "vpn_extension_admin_approved",
                name=escape(admin_name),
                telegram_id=request["telegram_id"],
                hours=hours,
                expires_at=expires_at,
            ),
        )
    except Exception:
        logger.exception(
            "Could not notify admin about approved VPN extension request_id=%s",
            request_id,
        )

    await callback.answer(
        text(
            "ru",
            "vpn_extension_admin_approved",
            name=escape(admin_name),
            telegram_id=request["telegram_id"],
            hours=hours,
            expires_at=expires_at,
        ),
        show_alert=True,
    )


@router.callback_query(F.data.startswith("vpn_open_request:"))
async def handle_vpn_open_request(
    callback: CallbackQuery,
    user_repository: UserRepository,
    xui_service: XUIService,
) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return
    if not _callback_is_privileged(callback):
        await callback.answer(text("ru", "admin_access_denied"), show_alert=True)
        return
    try:
        _, request_type, request_id_text = callback.data.split(":", 2)
        request_id = int(request_id_text)
    except (AttributeError, ValueError, IndexError):
        await callback.answer(text("ru", "invalid_command"), show_alert=True)
        return

    if request_type != "extension":
        await callback.answer(text("ru", "invalid_command"), show_alert=True)
        return
    request = user_repository.get_extension_request(request_id)
    notification_key = "vpn_extension_notification"
    admin_keyboard = vpn_extension_admin_keyboard(request_id)
    if request is None or request["status"] != "pending":
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return

    user = user_repository.get(request["telegram_id"])
    name = " ".join(
        part
        for part in (
            user.get("first_name") if user else None,
            user.get("last_name") if user else None,
        )
        if part
    )
    if not name:
        name = (
            f"@{user['username']}"
            if user and user.get("username")
            else str(request["telegram_id"])
        )
    username = (
        f"@{escape(user['username'])}"
        if user and user.get("username")
        else text("ru", "not_specified")
    )
    language = user["language"] if user else "ru"

    remaining = text(language, "admin_vpn_lookup_failed")
    registration = user_repository.get_vpn_registration(request["vpn_registration_id"])
    if registration:
        try:
            client = await xui_service.get_client_state(
                registration["xui_client_id"],
                request["telegram_id"],
            )
            if client is not None:
                expiry_ms = int(client.get("expiryTime", 0) or 0)
                if expiry_ms > 0:
                    expires_at = datetime.fromtimestamp(
                        expiry_ms / 1000,
                        timezone.utc,
                    )
                    delta = expires_at - datetime.now(timezone.utc)
                    if delta.total_seconds() <= 0:
                        remaining = text(language, "admin_vpn_expired")
                    else:
                        remaining = format_remaining_text(
                            language,
                            delta.total_seconds(),
                        )
        except (XUIServiceError, aiohttp.ClientError, TimeoutError):
            remaining = text(language, "admin_vpn_lookup_failed")

    await callback.message.answer(
        text(
            "ru",
            notification_key,
            name=escape(name),
            telegram_id=request["telegram_id"],
            username=username,
            remaining=remaining,
            requested_at=request["requested_at"],
        ),
        reply_markup=admin_keyboard,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vpn_decline:"))
async def handle_vpn_extension_decline(
    callback: CallbackQuery,
    user_repository: UserRepository,
) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return
    if not _callback_is_privileged(callback):
        await callback.answer(text("ru", "admin_access_denied"), show_alert=True)
        return

    try:
        request_id = int(callback.data.split(":", 1)[1])
    except (AttributeError, ValueError, IndexError):
        await callback.answer(text("ru", "invalid_command"), show_alert=True)
        return

    request = user_repository.get_extension_request(request_id)
    if request is None or request["status"] != "pending":
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return

    registration = user_repository.get_vpn_registration(request["vpn_registration_id"])
    if (
        registration is None
        or registration["telegram_id"] != request["telegram_id"]
        or registration["xui_client_id"] != request["xui_client_id"]
    ):
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return

    now = datetime.now(timezone.utc)
    handled_at = now.strftime("%Y-%m-%d %H:%M:%S UTC")
    handled = user_repository.handle_extension_request(
        request_id,
        callback.from_user.id,
        handled_at,
        status="declined",
    )
    if handled is None:
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return

    user = user_repository.get(request["telegram_id"])
    language = user["language"] if user else "ru"
    try:
        await callback.bot.send_message(
            chat_id=request["telegram_id"],
            text=(
                text(language, "vpn_extension_declined")
                + "\n"
                + text(
                    language,
                    "vpn_extension_declined_wait",
                    remaining=format_remaining_text(
                        language,
                        timedelta(hours=24).total_seconds()
                    ),
                )
            ),
        )
    except Exception:
        logger.exception(
            "Could not notify user about declined VPN extension request_id=%s",
            request_id,
        )
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        logger.warning(
            "Could not remove declined VPN extension buttons",
            exc_info=True,
        )
    await callback.answer(
        text("ru", "vpn_extension_declined_alert"),
        show_alert=True,
    )
