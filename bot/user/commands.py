import asyncio
from aiogram import Router
import logging
import sqlite3
from datetime import datetime, timezone
import aiohttp
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import Command, CommandStart
from aiogram.types import FSInputFile, Message

from bot.keyboards.main import (
    admin_command_keyboard,
    admin_user_keyboard,
    command_keyboard,
    language_keyboard,
    moderator_command_keyboard,
    moderator_user_keyboard,
    role_keyboard,
    vpn_delivery_keyboard,
)
from bot.repositories.user_repository import UserRepository
from bot.services.xui import XUIService, XUIServiceError
from bot.config.settings import settings
from bot.i18n import text
from bot.utils.telegram_retry import retry_telegram_call
from bot.utils.vpn_delivery import vpn_link_html


router = Router()
logger = logging.getLogger(__name__)


class AdminMessageStates(StatesGroup):
    waiting = State()


def _ensure_registered(
    message: Message,
    user_repository: UserRepository,
    telegram_id: int | None = None,
) -> dict:
    sender = message.from_user
    owner_id = telegram_id if telegram_id is not None else (
        sender.id if sender is not None else None
    )
    if owner_id is None:
        raise ValueError("Message has no sender")
    registered_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    profile_from_sender = sender is not None and sender.id == owner_id
    first_name = sender.first_name if sender is not None and profile_from_sender else None
    last_name = sender.last_name if sender is not None and profile_from_sender else None
    username = sender.username if sender is not None and profile_from_sender else None
    language_code = sender.language_code if sender is not None and profile_from_sender else None
    return user_repository.ensure_user_exists(
        telegram_id=owner_id,
        first_name=first_name,
        last_name=last_name,
        username=username,
        language_code=language_code,
        registered_at=registered_at,
    )


def _vpn_qr_image(
    registration: dict,
) -> FSInputFile | None:
    qr_image_path = registration.get("qr_image_path")
    if not isinstance(qr_image_path, str) or not qr_image_path:
        return None
    return FSInputFile(qr_image_path, filename="vpn-qr.png")


@router.message(CommandStart())
async def handle_start(
    message: Message,
    user_repository: UserRepository,
    state: FSMContext,
) -> None:
    sender = message.from_user
    if sender is None:
        await message.answer(text("en", "choose_language_first"))
        return
    await state.clear()
    visited_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    await asyncio.to_thread(
        user_repository.record_visit,
        sender.id,
        sender.first_name,
        sender.last_name,
        sender.username,
        visited_at,
    )

    existing_user = await asyncio.to_thread(user_repository.get, sender.id)
    user = existing_user
    if user:
        language = user["language"]
        if user["first_name"] and user["last_name"]:
            name = f"{user['first_name']} {user['last_name']}"
        elif user["first_name"]:
            name = user["first_name"]
        elif sender.username:
            name = f"@{sender.username}"
        else:
            name = str(sender.id)

        welcome_text = text(language, "welcome_back", name=name)
        if settings.bot_admin_id == sender.id:
            welcome_text += "\n\n" + text(language, "admin_available_commands")

        await retry_telegram_call(
            lambda: message.answer(
                welcome_text,
                reply_markup=(
                    admin_command_keyboard(language)
                    if user.get("active_role") == "admin"
                    and settings.bot_admin_id == sender.id
                    else moderator_command_keyboard(language)
                    if user.get("active_role") == "moderator"
                    and sender.id in settings.bot_moderator_ids
                    else admin_user_keyboard(language)
                    if settings.bot_admin_id == sender.id
                    else moderator_user_keyboard(language)
                    if sender.id in settings.bot_moderator_ids
                    else command_keyboard(language)
                ),
            ),
        )
        if settings.bot_admin_id == sender.id:
            active_role = user.get("active_role", "user")
            roles = ["user"]
            if sender.id in settings.bot_moderator_ids:
                roles.append("moderator")
            if settings.bot_admin_id == sender.id:
                roles.append("admin")
            await retry_telegram_call(
                lambda: message.answer(
                    text(language, "role_switch_title"),
                    reply_markup=role_keyboard(language, active_role, roles),
                ),
            )
        return

    await asyncio.to_thread(_ensure_registered, message, user_repository)
    await retry_telegram_call(
        lambda: message.answer(
            text("en", "language_prompt"),
            reply_markup=language_keyboard(),
        ),
    )


async def handle_register(
    message: Message,
    user_repository: UserRepository,
    xui_service: XUIService,
    telegram_id: int | None = None,
) -> None:
    sender = message.from_user
    owner_id = telegram_id if telegram_id is not None else (
        sender.id if sender is not None else None
    )
    if owner_id is None:
        await message.answer(text("en", "choose_language_first"))
        return
    user = await asyncio.to_thread(user_repository.get, owner_id)
    if user is None:
        user = await asyncio.to_thread(
            _ensure_registered,
            message,
            user_repository,
            owner_id,
        )
        owner_id = user["telegram_id"]

    issued_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    try:
        registration = await xui_service.create_registration(
            telegram_id=owner_id,
            first_name=user["first_name"],
            last_name=user["last_name"],
            username=user["username"],
            registered_at=user["registered_at"],
            storage_path=settings.db_path,
            issued_at=issued_at,
            duration_days=settings.vpn_duration_days,
        )
        try:
            await xui_service.delete_clients_for_telegram(
                owner_id,
                keep_client_id=registration["xui_client_id"],
            )
        except (XUIServiceError, aiohttp.ClientError, TimeoutError):
            logger.exception(
                "Could not clean up old VPN clients after creating a new key "
                "for Telegram user %s",
                owner_id,
            )
        old_registration = await asyncio.to_thread(
            user_repository.latest_vpn_registration,
            owner_id,
        )
        if old_registration is not None:
            saved = await asyncio.to_thread(
                user_repository.replace_vpn_registration,
                old_registration["id"],
                owner_id,
                registration["xui_inbound_id"],
                registration["xui_client_id"],
                registration["qr_payload"],
                registration["qr_image_path"],
                issued_at,
                registration["expires_at"],
            )
        else:
            saved = await asyncio.to_thread(
                user_repository.save_vpn_registration,
                owner_id,
                registration["xui_inbound_id"],
                registration["xui_client_id"],
                registration["qr_payload"],
                registration["qr_image_path"],
                issued_at,
                registration["expires_at"],
            )
    except (XUIServiceError, aiohttp.ClientError, TimeoutError, sqlite3.Error):
        logger.exception("Could not register VPN for Telegram user %s", owner_id)
        language = user.get("language") or "en"
        await message.answer(text(language, "vpn_register_error"))
        return

    language = user.get("language") or "en"
    issued_caption = (
        text(
            language,
            "vpn_issued",
            issued_at=saved["issued_at"],
            duration_days=settings.vpn_duration_days,
            expires_at=saved["expires_at"],
        )
        + "\n\n"
        + text(language, "vpn_usage_short")
    )
    payload = str(saved.get("qr_payload") or "")

    if settings.vpn_response_format == "qr":
        image = _vpn_qr_image(saved)
        if image is None:
            logger.error("QR image could not be generated for Telegram user %s", owner_id)
            await message.answer(text(language, "vpn_register_error"))
            return
        await retry_telegram_call(
            lambda: message.answer_photo(
                photo=image,
                caption=issued_caption,
                reply_markup=vpn_delivery_keyboard(language, "qr"),
            ),
        )

    if settings.vpn_response_format == "link" and payload:
        await retry_telegram_call(
            lambda: message.answer(
                issued_caption
                + "\n\n"
                + text(language, "vpn_link_copy_hint")
                + "\n\n"
                + vpn_link_html(
                    payload,
                    title=text(language, "vpn_link_title"),
                ),
                reply_markup=vpn_delivery_keyboard(language, "link"),
            ),
        )
        return

    if settings.vpn_response_format == "link":
        await retry_telegram_call(
            lambda: message.answer(
                text(language, "vpn_qr_expired"),
                reply_markup=vpn_delivery_keyboard(language, "link"),
            ),
        )


@router.message(Command("help"))
async def handle_help(
    message: Message,
    user_repository: UserRepository,
) -> None:
    user = await asyncio.to_thread(_ensure_registered, message, user_repository)
    language = user.get("language") or "en"
    await message.answer(text(language, "vpn_help"))
