import asyncio
import logging
from datetime import datetime, timedelta, timezone
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.types import Message

from bot.admin.access import effective_role, is_privileged
from bot.admin.commands import (
    handle_admin_stats,
    handle_admin_system,
    handle_admin_users,
)
from bot.config.settings import settings
from bot.i18n import language_codes, text
from bot.keyboards.main import (
    admin_command_keyboard,
    admin_user_keyboard,
    command_keyboard,
    donate_keyboard,
    language_keyboard,
    moderator_command_keyboard,
    moderator_user_keyboard,
    vpn_delivery_keyboard,
    vpn_extension_keyboard,
    vpn_recreate_keyboard,
    vpn_extension_requests_keyboard,
)
from bot.moderator.commands import (
    handle_moderator_stats,
    handle_moderator_system,
    handle_moderator_users,
)
from bot.repositories.user_repository import UserRepository
from bot.services.report_service import ReportService
from bot.services.vpn_extension_service import VPNExtensionService
from bot.services.xui import XUIService
from bot.utils.telegram_retry import retry_telegram_call
from bot.utils.time_utils import format_remaining_text
from bot.utils.vpn_delivery import vpn_link_html
from bot.user.commands import (
    AdminMessageStates,
    _ensure_registered,
    _vpn_qr_image,
    handle_register,
    handle_start,
)


router = Router()
logger = logging.getLogger(__name__)


@router.message(StateFilter(AdminMessageStates.waiting), F.text)
async def handle_admin_message(
    message: Message,
    user_repository: UserRepository,
    xui_service: XUIService,
    vpn_extension_service: VPNExtensionService,
    report_service: ReportService,
    state: FSMContext,
) -> None:
    user = user_repository.get(message.from_user.id)
    language = user["language"] if user else "en"

    if message.text and message.text.strip() == "/start":
        await state.clear()
        await handle_start(message, user_repository, state)
        return

    menu_texts = set()
    for locale in language_codes():
        for key in (
            "command_language",
            "command_vpn",
            "command_donate",
            "command_admin_message",
            "command_help",
            "admin_extension_requests",
            "stats_users_button",
            "stats_donations_button",
            "stats_3xui_button",
            "moderator_stats_button",
            "role_user",
            "role_moderator",
            "role_admin",
        ):
            menu_texts.add(text(locale, key))
    if message.text in menu_texts or (
        message.text
        and message.text.strip().startswith("/")
    ):
        await state.clear()
        await handle_text_menu(
            message,
            user_repository,
            xui_service,
            vpn_extension_service,
            report_service,
            state,
        )
        return

    text_value = (message.text or "").strip()
    if not text_value or len(text_value) > 4000:
        await message.answer(text(language, "admin_message_invalid"))
        return

    if user is None:
        await state.clear()
        await message.answer(text(language, "choose_language_first"))
        return

    latest_support = user_repository.latest_support_message(message.from_user.id)
    if latest_support:
        try:
            last_sent = datetime.strptime(
                latest_support["created_at"],
                "%Y-%m-%d %H:%M:%S UTC",
            ).replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            available_at = last_sent + timedelta(hours=1)
            if available_at > now:
                remaining = available_at - now
                wait_text = format_remaining_text(
                    language,
                    remaining.total_seconds(),
                )
                await message.answer(
                    text(language, "support_rate_limited", remaining=wait_text)
                )
                return
        except (KeyError, TypeError, ValueError):
            pass

    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    try:
        saved = user_repository.save_support_message(
            telegram_id=message.from_user.id,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
            username=message.from_user.username,
            message=text_value,
            created_at=created_at,
        )
    except ValueError:
        await message.answer(text(language, "admin_message_invalid"))
        return

    await state.clear()
    await message.answer(text(language, "admin_message_saved"))

    if settings.bot_admin_id is not None:
        name_parts = [
            escape(part)
            for part in (saved["first_name"], saved["last_name"])
            if part
        ]
        name = " ".join(name_parts)
        if not name:
            name = f"@{escape(saved['username'])}" if saved["username"] else str(saved["telegram_id"])
        username = f"@{escape(saved['username'])}" if saved["username"] else text(language, "not_specified")
        await retry_telegram_call(
            lambda: message.bot.send_message(
                chat_id=settings.bot_admin_id,
                text=text(
                    language,
                    "admin_message_notification",
                    name=name,
                    telegram_id=saved["telegram_id"],
                    username=username,
                    created_at=saved["created_at"],
                    message=escape(saved["message"]),
                ),
            )
        )


@router.message(F.text)
async def handle_text_menu(
    message: Message,
    user_repository: UserRepository,
    xui_service: XUIService,
    vpn_extension_service: VPNExtensionService,
    report_service: ReportService,
    state: FSMContext,
) -> None:
    if message.successful_payment is not None:
        return
    user = await asyncio.to_thread(_ensure_registered, message, user_repository)
    language = user.get("language") or "en"

    if message.text == text(language, "command_language"):
        await message.answer(
            text(language, "language_prompt"),
            reply_markup=language_keyboard(),
        )
        return

    if message.text == text(language, "command_help"):
        await message.answer(text(language, "vpn_help"))
        return

    if message.text == text(language, "command_donate"):
        if user is None:
            await message.answer(text(language, "choose_language_first"))
            return
        await message.answer(
            text(language, "donate_description"),
            reply_markup=donate_keyboard(language),
        )
        return

    if message.text == text(language, "command_admin_message"):
        if user is None:
            await message.answer(text(language, "choose_language_first"))
            return
        latest_support = user_repository.latest_support_message(message.from_user.id)
        if latest_support:
            try:
                last_sent = datetime.strptime(
                    latest_support["created_at"],
                    "%Y-%m-%d %H:%M:%S UTC",
                ).replace(tzinfo=timezone.utc)
                now = datetime.now(timezone.utc)
                available_at = last_sent + timedelta(hours=1)
                if available_at > now:
                    remaining = available_at - now
                    wait_text = format_remaining_text(
                        language,
                        remaining.total_seconds(),
                    )
                    await message.answer(
                        text(
                            language,
                            "support_rate_limited",
                            remaining=wait_text,
                        )
                    )
                    return
            except (KeyError, TypeError, ValueError):
                pass
        await state.set_state(AdminMessageStates.waiting)
        await message.answer(
            text(language, "admin_message_prompt")
            + "\n"
            + text(language, "admin_message_cancel_hint")
        )
        return

    if message.text == text(language, "command_vpn"):
        if user is None:
            user = await asyncio.to_thread(
                _ensure_registered,
                message,
                user_repository,
            )
            language = user.get("language") or "en"

        status = await vpn_extension_service.get_user_vpn_status(
            message.from_user.id
        )

        if status.kind == "lookup_failed":
            await message.answer(text(language, "vpn_register_error"))
            return
        if status.kind == "recreate":
            await message.answer(
                text(language, "vpn_recreate_prompt"),
                reply_markup=vpn_recreate_keyboard(language),
            )
            return
        if status.kind == "missing":
            await handle_register(message, user_repository, xui_service)
            return

        if status.kind == "active":
            image = _vpn_qr_image(
                status.registration or {},
            )
            if status.expires_at is not None:
                remaining_seconds = status.remaining_seconds
                reply_markup = None
                if status.reply_action == "extension":
                    reply_markup = vpn_extension_keyboard(language)

                if remaining_seconds >= 365 * 86400:
                    caption = text(language, "vpn_status_long")
                else:
                    caption = text(
                        language,
                        "vpn_status",
                        expires_at=status.expires_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
                        days=int(remaining_seconds // 86400),
                        hours=int((remaining_seconds % 86400) // 3600),
                        minutes=int((remaining_seconds % 3600) // 60),
                    )
                if settings.vpn_response_format == "link":
                    caption += "\n\n" + text(language, "vpn_link_copy_hint")
                caption += "\n\n" + text(language, "vpn_help_link")

                if status.decline_available_at is not None:
                    now = datetime.now(timezone.utc)
                    if status.decline_available_at > now:
                        remaining = status.decline_available_at - now
                        caption += "\n\n" + text(
                            language,
                            "vpn_extension_declined_wait",
                            remaining=format_remaining_text(
                                language,
                                remaining.total_seconds(),
                            ),
                        )
                if (
                    status.pending_status not in (None, "approved")
                    and status.pending_requested_at
                    and status.reply_action is None
                ):
                    caption += "\n\n" + text(
                        language,
                        "vpn_extension_sent",
                        requested_at=status.pending_requested_at,
                    )

                reply_markup = vpn_delivery_keyboard(
                    language,
                    settings.vpn_response_format,
                    include_extension=(status.reply_action == "extension"),
                )

                if settings.vpn_response_format == "qr":
                    if image is not None:
                        await message.answer_photo(
                            photo=image,
                            caption=caption,
                            reply_markup=reply_markup,
                        )
                    else:
                        await message.answer(
                            text(language, "vpn_qr_expired"),
                            reply_markup=reply_markup,
                        )

                if settings.vpn_response_format == "link":
                    payload = status.live_payload or str(
                        (status.registration or {}).get("qr_payload") or ""
                    )
                    if payload:
                        await message.answer(
                            caption
                            + "\n\n"
                            + vpn_link_html(
                                payload,
                                title=text(language, "vpn_link_title"),
                            ),
                            reply_markup=reply_markup,
                        )
                    else:
                        await message.answer(
                            text(language, "vpn_qr_expired"),
                            reply_markup=reply_markup,
                        )
                return

        caption = text(language, "vpn_qr_expired")
        reply_markup = None
        if status.decline_available_at is not None:
            now = datetime.now(timezone.utc)
            if status.decline_available_at > now:
                remaining = status.decline_available_at - now
                caption += "\n\n" + text(
                    language,
                    "vpn_extension_declined_wait",
                    remaining=format_remaining_text(
                        language,
                        remaining.total_seconds(),
                    ),
                )
        elif status.reply_action == "extension":
            reply_markup = vpn_extension_keyboard(language)
        elif status.pending_status not in (None, "approved") and status.pending_requested_at:
            caption += "\n\n" + text(
                language,
                "vpn_extension_sent",
                requested_at=status.pending_requested_at,
            )
        caption += "\n\n" + text(language, "vpn_help_link")
        await message.answer(caption, reply_markup=reply_markup)
        return

    active_role = effective_role(
        user,
        message.from_user.id if message.from_user is not None else 0,
    )

    if (
        message.text == text(language, "admin_extension_requests")
        and active_role == "admin"
    ):
        report, request_buttons = await report_service.get_pending_requests_report(
            language,
        )
        await message.answer(
            report,
            reply_markup=vpn_extension_requests_keyboard(request_buttons, language),
        )
        return

    if (
        message.text == text(language, "stats_users_button")
        and active_role in ("moderator", "admin")
    ):
        await message.answer(
            report_service.get_user_report(language, active_role)
        )
        return

    if (
        message.text == text(language, "stats_donations_button")
        and active_role in ("moderator", "admin")
    ):
        await message.answer(report_service.get_donation_report(language))
        return

    if (
        message.text == text(language, "stats_3xui_button")
        and active_role in ("moderator", "admin")
    ):
        if active_role == "admin":
            await handle_admin_stats(
                message,
                user_repository,
                "admin",
                xui_service,
            )
        else:
            await message.answer(report_service.get_expiring_report(language))
        return

    if (
        message.text == text(language, "moderator_stats_button")
        and active_role in ("moderator", "admin")
        and (
            message.from_user.id in settings.bot_moderator_ids
            or settings.bot_admin_id == message.from_user.id
        )
    ):
        if active_role == "admin":
            await handle_admin_stats(
                message,
                user_repository,
                "admin",
                xui_service,
            )
        else:
            await handle_moderator_stats(message, user_repository)
        return
    if is_privileged(message) and active_role in ("admin", "moderator"):
        if message.text == text(language, "command_system"):
            if active_role == "admin":
                await handle_admin_system(message, user_repository, "admin")
            else:
                await handle_moderator_system(message, user_repository)
            return
        if message.text == text(language, "command_users"):
            if active_role == "admin":
                await handle_admin_users(message, user_repository, "admin")
            else:
                await handle_moderator_users(message, user_repository)
            return
        if message.text == text(language, "command_stats"):
            if active_role == "admin":
                await handle_admin_stats(
                    message,
                    user_repository,
                    "admin",
                    xui_service,
                )
            else:
                await handle_moderator_stats(message, user_repository)
            return

    role_labels = {
        text(language, "role_user"): "user",
        text(language, "role_moderator"): "moderator",
        text(language, "role_admin"): "admin",
    }
    role = role_labels.get(message.text)
    if role:
        available = ["user"]
        if message.from_user.id in settings.bot_moderator_ids:
            available.append("moderator")
        if settings.bot_admin_id == message.from_user.id:
            available.append("admin")
        if role not in available:
            await message.answer(text(language, "admin_access_denied"))
            return
        user_repository.set_active_role(message.from_user.id, role)
        await message.answer(
            text(
                language,
                "role_changed",
                role=text(language, f"role_{role}"),
            ),
            reply_markup=(
                admin_command_keyboard(language)
                if role == "admin"
                else moderator_command_keyboard(language)
                if role == "moderator"
                else admin_user_keyboard(language)
                if message.from_user.id == settings.bot_admin_id
                else moderator_user_keyboard(language)
                if message.from_user.id in settings.bot_moderator_ids
                else command_keyboard(language)
            ),
        )
        return

    await message.answer(text(language, "invalid_command"))


@router.message(F.text.startswith("/"))
async def handle_unknown_command(
    message: Message,
    user_repository: UserRepository,
) -> None:
    user = await asyncio.to_thread(_ensure_registered, message, user_repository)
    language = user.get("language") or "en"
    await message.answer(text(language, "invalid_command"))


@router.message()
async def handle_any_first_message(
    message: Message,
    user_repository: UserRepository,
) -> None:
    if message.successful_payment is not None:
        return
    user = await asyncio.to_thread(_ensure_registered, message, user_repository)
    language = user.get("language") or "en"
    await message.answer(text(language, "invalid_command"))
