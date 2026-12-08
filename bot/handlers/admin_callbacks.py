from datetime import datetime, timedelta, timezone
from html import escape
import logging
import sqlite3

import aiohttp
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, FSInputFile

from bot.config.settings import settings
from bot.admin.access import is_privileged_id
from bot.i18n import text
from bot.keyboards.main import (
    vpn_delivery_keyboard,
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
from bot.utils.vpn_delivery import vpn_link_html


async def _revoke_old_reissue_client(
    xui_service: XUIService,
    old_email: str,
    request_id: int,
) -> bool:
    if not old_email:
        logger.error(
            "Could not revoke old 3X-UI client without email during reissue; "
            "request_id=%s",
            request_id,
        )
        return False
    try:
        await xui_service.delete_client(old_email)
        return True
    except (XUIServiceError, aiohttp.ClientError, TimeoutError):
        logger.exception(
            "Could not delete old 3X-UI client during reissue; "
            "request_id=%s old_email=%s",
            request_id,
            old_email,
        )
        return False


async def _notify_reissue_failure(
    bot,
    telegram_id: int,
    language: str,
) -> None:
    try:
        await bot.send_message(
            chat_id=telegram_id,
            text=text(language, "vpn_reissue_failed"),
        )
    except Exception:
        logger.exception(
            "Could not notify user about failed VPN reissue telegram_id=%s",
            telegram_id,
        )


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


@router.callback_query(F.data.startswith("disabled_vpn_reissue_approve:"))
async def handle_vpn_reissue_approve(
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
        request_id = int(callback.data.split(":", 1)[1])
    except (AttributeError, ValueError, IndexError):
        await callback.answer(text("ru", "invalid_command"), show_alert=True)
        return

    request = user_repository.get_reissue_request(request_id)
    if request is None or request["status"] != "pending":
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return
    if user_repository.claim_reissue_request(request_id) is None:
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return
    registration = user_repository.get_vpn_registration(request["vpn_registration_id"])
    if (
        registration is None
        or registration["telegram_id"] != request["telegram_id"]
        or registration["xui_client_id"] != request["xui_client_id"]
    ):
        user_repository.release_reissue_request(request_id)
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return
    owner = user_repository.get(request["telegram_id"])
    if owner is None:
        user_repository.release_reissue_request(request_id)
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return

    try:
        now = datetime.now(timezone.utc)
        old_client = await xui_service.get_client_state(
            registration["xui_client_id"],
            request["telegram_id"],
        )
        if old_client is None:
            user_repository.release_reissue_request(request_id)
            await callback.answer(text("ru", "vpn_qr_expired"), show_alert=True)
            return
        old_email = str(old_client.get("email") or "").strip()
        expiry_ms = int(old_client.get("expiryTime", 0) or 0)
        remaining_ms = max(expiry_ms - int(now.timestamp() * 1000), 0)
        if remaining_ms <= 0:
            user_repository.release_reissue_request(request_id)
            await callback.answer(text("ru", "vpn_qr_expired"), show_alert=True)
            return

        issued_at = now.strftime("%Y-%m-%d %H:%M:%S UTC")
        raw_limit = old_client.get("totalGB", old_client.get("total", 0))
        try:
            total_gb = max(int(raw_limit or 0), 0)
        except (TypeError, ValueError):
            total_gb = 0
        try:
            used_up = max(int(old_client.get("up", 0) or 0), 0)
        except (TypeError, ValueError):
            used_up = 0
        try:
            used_down = max(int(old_client.get("down", 0) or 0), 0)
        except (TypeError, ValueError):
            used_down = 0
        remaining_quota = (
            max(total_gb - used_up - used_down, 1)
            if total_gb > 0
            else 0
        )
        new_registration = await xui_service.create_registration(
            telegram_id=request["telegram_id"],
            first_name=owner["first_name"],
            last_name=owner["last_name"],
            username=owner["username"],
            registered_at=owner["registered_at"],
            storage_path=settings.db_path,
            issued_at=issued_at,
            duration_days=settings.vpn_duration_days,
            remaining_ms=remaining_ms,
            total_gb=remaining_quota,
            used_up=0,
            used_down=0,
        )
        new_email = str(new_registration.get("email") or "").strip()
        new_client_id = str(new_registration.get("xui_client_id") or "").strip()

        new_client_created = await xui_service.wait_for_client_state(
            new_client_id,
            request["telegram_id"],
            present=True,
        )
        if not new_client_created:
            if new_email:
                try:
                    await xui_service.delete_client(new_email)
                except (XUIServiceError, aiohttp.ClientError, TimeoutError):
                    logger.exception(
                        "Could not remove replacement 3X-UI client because "
                        "it was not visible after creation: request_id=%s "
                        "new_email=%s",
                        request_id,
                        new_email,
                    )
            user_repository.release_reissue_request(request_id)
            await _notify_reissue_failure(
                callback.bot,
                request["telegram_id"],
                owner["language"],
            )
            await callback.answer(
                text("ru", "vpn_reissue_failed"),
                show_alert=True,
            )
            return

        old_deleted = await _revoke_old_reissue_client(
            xui_service,
            old_email,
            request_id,
        )
        if not old_deleted:
            if new_email:
                try:
                    await xui_service.delete_client(new_email)
                except (XUIServiceError, aiohttp.ClientError, TimeoutError):
                    logger.exception(
                        "Could not remove replacement 3X-UI client after "
                        "old-client deletion failure: request_id=%s "
                        "new_email=%s",
                        request_id,
                        new_email,
                    )
            user_repository.release_reissue_request(request_id)
            await _notify_reissue_failure(
                callback.bot,
                request["telegram_id"],
                owner["language"],
            )
            await callback.answer(
                text("ru", "vpn_reissue_failed"),
                show_alert=True,
            )
            return

        old_client_removed = await xui_service.wait_for_client_state(
            registration["xui_client_id"],
            request["telegram_id"],
            present=False,
        )
        new_client_after_cleanup = await xui_service.wait_for_client_state(
            new_client_id,
            request["telegram_id"],
            present=True,
        )
        if not old_client_removed or not new_client_after_cleanup:
            if not old_client_removed:
                logger.error(
                    "Old 3X-UI client is still visible after reissue deletion: "
                    "request_id=%s old_email=%s",
                    request_id,
                    old_email,
                )
            if not new_client_after_cleanup:
                logger.error(
                    "Replacement 3X-UI client is missing after reissue "
                    "cleanup: request_id=%s new_email=%s",
                    request_id,
                    new_email,
                )
            if new_email:
                try:
                    await xui_service.delete_client(new_email)
                except (XUIServiceError, aiohttp.ClientError, TimeoutError):
                    logger.exception(
                        "Could not remove replacement 3X-UI client after "
                        "cleanup verification failure: request_id=%s "
                        "new_email=%s",
                        request_id,
                        new_email,
                    )
            user_repository.release_reissue_request(request_id)
            await _notify_reissue_failure(
                callback.bot,
                request["telegram_id"],
                owner["language"],
            )
            await callback.answer(
                text("ru", "vpn_reissue_failed"),
                show_alert=True,
            )
            return

        handled_at = now.strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            saved = (
                user_repository.replace_vpn_registration_and_approve_reissue(
                    reissue_request_id=request_id,
                    handled_by=callback.from_user.id,
                    handled_at=handled_at,
                    old_registration_id=registration["id"],
                    telegram_id=request["telegram_id"],
                    xui_inbound_id=new_registration["xui_inbound_id"],
                    xui_client_id=new_registration["xui_client_id"],
                    qr_payload=new_registration["qr_payload"],
                    qr_image_path=new_registration["qr_image_path"],
                    issued_at=issued_at,
                    expires_at=new_registration["expires_at"],
                )
            )
        except sqlite3.Error:
            logger.exception(
                "Could not atomically replace reissued VPN registration and "
                "approve request; removing new 3X-UI client: request_id=%s",
                request_id,
            )
            try:
                await xui_service.delete_client(
                    new_email
                )
            except (XUIServiceError, aiohttp.ClientError, TimeoutError):
                logger.exception(
                    "Could not remove orphan 3X-UI client after database "
                    "failure: request_id=%s",
                    request_id,
                )
            user_repository.release_reissue_request(request_id)
            await _notify_reissue_failure(
                callback.bot,
                request["telegram_id"],
                owner["language"],
            )
            await callback.answer(
                text("ru", "vpn_reissue_failed"),
                show_alert=True,
            )
            return
    except (
        XUIServiceError,
        aiohttp.ClientError,
        TimeoutError,
        sqlite3.Error,
    ):
        user_repository.release_reissue_request(request_id)
        logger.exception(
            "VPN reissue failed for request_id=%s admin_id=%s",
            request_id,
            callback.from_user.id,
        )
        await _notify_reissue_failure(
            callback.bot,
            request["telegram_id"],
            owner["language"],
        )
        await callback.answer(text("ru", "vpn_reissue_failed"), show_alert=True)
        return

    language = owner["language"]
    reissue_caption = text(
        language,
        "vpn_reissue_approved",
        expires_at=saved["expires_at"],
    )

    if settings.vpn_response_format == "qr":
        image = FSInputFile(saved["qr_image_path"], filename="vpn-qr.png")
        try:
            await callback.bot.send_photo(
                chat_id=request["telegram_id"],
                photo=image,
                caption=reissue_caption,
                reply_markup=vpn_delivery_keyboard(language, "qr"),
            )
        except Exception:
            logger.exception(
                "Could not notify user about approved VPN reissue request_id=%s",
                request_id,
            )

    if settings.vpn_response_format == "link":
        payload = str(saved.get("qr_payload") or "")
        if payload:
            link_text = vpn_link_html(
                payload,
                title=text(language, "vpn_link_title"),
            )
            try:
                await callback.bot.send_message(
                    chat_id=request["telegram_id"],
                    text=(
                        reissue_caption
                        + "\n\n"
                        + text(language, "vpn_link_copy_hint")
                        + "\n\n"
                        + link_text
                    ),
                    reply_markup=vpn_delivery_keyboard(language, "link"),
                )
            except Exception:
                logger.exception(
                    "Could not send VPN link to reissue user request_id=%s",
                    request_id,
                )
    try:
        await callback.bot.send_message(
            chat_id=callback.from_user.id,
            text=text(
                "ru",
                "vpn_reissue_admin_approved",
                name=escape(
                    " ".join(
                        part
                        for part in (owner["first_name"], owner["last_name"])
                        if part
                    )
                    or (
                        f"@{owner['username']}"
                        if owner.get("username")
                        else str(owner["telegram_id"])
                    )
                ),
                telegram_id=request["telegram_id"],
            ),
        )
    except Exception:
        logger.exception(
            "Could not notify admin about approved VPN reissue request_id=%s",
            request_id,
        )
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await callback.answer(
        text("ru", "vpn_reissue_admin_reissued_alert"),
        show_alert=True,
    )


@router.callback_query(F.data.startswith("disabled_vpn_reissue_decline:"))
async def handle_vpn_reissue_decline(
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
    request = user_repository.get_reissue_request(request_id)
    if request is None or request["status"] != "pending":
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return
    handled_at = datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )
    if user_repository.handle_reissue_request(
        request_id,
        callback.from_user.id,
        handled_at,
        "declined",
    ) is None:
        await callback.answer(text("ru", "vpn_extension_failed"), show_alert=True)
        return
    owner = user_repository.get(request["telegram_id"])
    language = owner["language"] if owner else "ru"
    try:
        await callback.bot.send_message(
            chat_id=request["telegram_id"],
            text=text(language, "vpn_reissue_declined"),
        )
    except Exception:
        logger.exception(
            "Could not notify user about declined VPN reissue request_id=%s",
            request_id,
        )
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await callback.answer(
        text("ru", "vpn_reissue_declined_alert"),
        show_alert=True,
    )
