from datetime import datetime, timezone
from html import escape
import logging

import aiohttp
from aiogram import F, Router
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)

from bot.config.settings import settings
from bot.i18n import language_codes, text
from bot.keyboards.main import (
    admin_command_keyboard,
    admin_user_keyboard,
    command_keyboard,
    moderator_command_keyboard,
    moderator_user_keyboard,
    role_keyboard,
    vpn_delivery_keyboard,
    vpn_extension_admin_keyboard,
    vpn_extension_keyboard,
    vpn_recreate_keyboard,
)
from bot.repositories.user_repository import UserRepository
from bot.services.vpn_extension_service import (
    ExtensionRequestConflict,
    ExtensionRequestDeclinedWait,
    ExtensionRequestPending,
    MissingVPNClient,
    MissingVPNRegistration,
    VPNExtensionService,
)
from bot.services.xui import XUIService, XUIServiceError, render_qr_payload
from bot.utils.time_utils import format_remaining_text
from bot.utils.vpn_delivery import vpn_link_html


router = Router()
logger = logging.getLogger(__name__)


DONATION_CALLBACK_AMOUNTS = {
    f"donate_{amount}_stars": amount
    for amount in settings.donation_amounts
}


def _available_roles(telegram_id: int) -> list[str]:
    roles = ["user"]
    if telegram_id in settings.bot_moderator_ids:
        roles.append("moderator")
    if settings.bot_admin_id == telegram_id:
        roles.append("admin")
    return roles


@router.callback_query(F.data.startswith("language_"))
async def handle_language(
    callback: CallbackQuery,
    user_repository: UserRepository,
) -> None:
    if callback.from_user is None:
        await callback.answer()
        return

    language = callback.data.removeprefix("language_")
    if language not in language_codes():
        await callback.answer(text("en", "invalid_language"))
        return
    registered_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    user = user_repository.save(
        telegram_id=callback.from_user.id,
        first_name=callback.from_user.first_name,
        last_name=callback.from_user.last_name,
        username=callback.from_user.username,
        registered_at=registered_at,
        language=language,
    )

    parts = [
        escape(part)
        for part in (user["first_name"], user["last_name"])
        if part
    ]
    if parts:
        name = " ".join(parts)
    elif callback.from_user.username:
        name = f"@{escape(callback.from_user.username)}"
    else:
        name = str(callback.from_user.id)

    confirmation = text(
        language,
        "hello",
        name=name,
        selected_language=text(language, "language_name"),
    )
    if (
        settings.bot_admin_id == callback.from_user.id
        or callback.from_user.id in settings.bot_moderator_ids
    ):
        confirmation += "\n\n" + text(language, "admin_available_commands")

    active_role = user.get("active_role", "user")
    await callback.message.answer(
        confirmation,
        reply_markup=(
            admin_command_keyboard(language)
            if active_role == "admin"
            and callback.from_user.id == settings.bot_admin_id
            else moderator_command_keyboard(language)
            if active_role == "moderator"
            else admin_user_keyboard(language)
            if callback.from_user.id == settings.bot_admin_id
            else moderator_user_keyboard(language)
            if callback.from_user.id in settings.bot_moderator_ids
            else command_keyboard(language)
        ),
    )
    if callback.from_user.id == settings.bot_admin_id:
        await callback.message.answer(
            text(language, "role_switch_title"),
            reply_markup=role_keyboard(
                language,
                active_role,
                _available_roles(callback.from_user.id),
            ),
        )
    await callback.answer()


@router.callback_query(F.data.in_(DONATION_CALLBACK_AMOUNTS))
async def handle_donate(
    callback: CallbackQuery,
    user_repository: UserRepository,
) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return
    user = user_repository.get(callback.from_user.id)
    if user is None:
        await callback.answer(text("en", "choose_language_first"), show_alert=True)
        return

    callback_key = callback.data
    stars = DONATION_CALLBACK_AMOUNTS.get(callback_key)
    if stars is None:
        await callback.answer(text(user["language"], "invalid_command"))
        return

    await callback.message.answer_invoice(
        title=text(user["language"], "donate_title"),
        description=text(user["language"], "donate_description"),
        payload=f"donate:{callback.from_user.id}:{stars}",
        currency="XTR",
        prices=[
            LabeledPrice(
                label=f"⭐ {stars}",
                amount=stars,
            )
        ],
    )
    await callback.answer()


@router.callback_query(F.data == "vpn_recreate_no")
async def handle_vpn_recreate_no(
    callback: CallbackQuery,
    user_repository: UserRepository,
) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return
    user = user_repository.get(callback.from_user.id)
    language = user["language"] if user else "en"
    await callback.message.answer(text(language, "vpn_recreate_declined"))
    await callback.answer()


@router.callback_query(F.data == "vpn_recreate_yes")
async def handle_vpn_recreate_yes(
    callback: CallbackQuery,
    user_repository: UserRepository,
    xui_service: XUIService,
    vpn_extension_service: VPNExtensionService,
) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return
    user = user_repository.get(callback.from_user.id)
    language = user["language"] if user else "en"
    if user is None:
        await callback.answer(text("en", "choose_language_first"), show_alert=True)
        return

    status = await vpn_extension_service.get_user_vpn_status(
        callback.from_user.id,
    )
    if status.kind not in ("recreate", "missing"):
        await callback.answer(
            text(language, "vpn_recreate_declined"),
            show_alert=True,
        )
        return
    if (
        status.kind == "missing"
        and not (
            status.registration
            and int(status.registration.get("deleted_from_xui", 0) or 0) == 1
        )
    ):
        await callback.answer(
            text(language, "vpn_recreate_declined"),
            show_alert=True,
        )
        return

    from bot.user.commands import handle_register

    await handle_register(
        callback.message,
        user_repository,
        xui_service,
        telegram_id=callback.from_user.id,
    )
    await callback.answer()


@router.callback_query(F.data == "vpn_request_extension")
async def handle_vpn_extension_request(
    callback: CallbackQuery,
    user_repository: UserRepository,
    vpn_extension_service: VPNExtensionService,
) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return
    user = user_repository.get(callback.from_user.id)
    if user is None:
        await callback.answer(text("en", "choose_language_first"), show_alert=True)
        return
    language = user["language"]
    try:
        submission = await vpn_extension_service.submit(
            callback.from_user.id,
            user,
        )
    except MissingVPNRegistration:
        await callback.answer(text(language, "vpn_status_none"), show_alert=True)
        return
    except MissingVPNClient:
        await callback.message.answer(
            text(language, "vpn_recreate_prompt"),
            reply_markup=vpn_recreate_keyboard(language),
        )
        await callback.answer()
        return
    except ExtensionRequestDeclinedWait as exc:
        await callback.answer(
            text(
                language,
                "vpn_extension_declined_wait",
                remaining=format_remaining_text(language, exc.remaining.total_seconds()),
            ),
            show_alert=True,
        )
        return
    except ExtensionRequestPending as exc:
        await callback.answer(
            text(language, "vpn_extension_sent", requested_at=exc.requested_at)
            + "\n"
            + text(
                language,
                "support_rate_limited",
                remaining=format_remaining_text(
                    language,
                    exc.remaining.total_seconds(),
                ),
            ),
            show_alert=True,
        )
        return
    except (XUIServiceError, aiohttp.ClientError, TimeoutError):
        await callback.answer(text(language, "vpn_register_error"), show_alert=True)
        return
    except ExtensionRequestConflict:
        await callback.answer(text(language, "vpn_extension_failed"), show_alert=True)
        return

    saved = submission.request
    live_expiry_ms = submission.live_expiry_ms
    live_expiry = submission.live_expiry
    requested_at = submission.requested_at
    now = submission.now

    name = " ".join(
        part
        for part in (user.get("first_name"), user.get("last_name"))
        if part
    )
    if not name:
        name = f"@{user['username']}" if user.get("username") else str(user["telegram_id"])
    username = f"@{escape(user['username'])}" if user.get("username") else text(language, "not_specified")
    remaining_seconds = (
        max((live_expiry - now).total_seconds(), 0)
        if live_expiry is not None
        else 0
    )
    remaining_text = (
        "∞"
        if live_expiry_ms == 0
        else text(
            language,
            "admin_vpn_remaining",
            days=int(remaining_seconds // 86400),
            hours=int((remaining_seconds % 86400) // 3600),
            minutes=int((remaining_seconds % 3600) // 60),
        )
    )
    privileged_ids = list(
        dict.fromkeys(
            ([settings.bot_admin_id] if settings.bot_admin_id is not None else [])
            + settings.bot_moderator_ids
        )
    )
    for index, privileged_id in enumerate(privileged_ids):
        try:
            admin_message = await callback.bot.send_message(
                chat_id=privileged_id,
                text=text(
                    language,
                    "vpn_extension_notification",
                    name=escape(name),
                    telegram_id=user["telegram_id"],
                    username=username,
                    remaining=remaining_text,
                    requested_at=requested_at,
                ),
                reply_markup=vpn_extension_admin_keyboard(saved["id"]),
            )
            if index == 0:
                user_repository.save_extension_admin_message(
                    saved["id"],
                    privileged_id,
                    admin_message.message_id,
                )
        except TelegramForbiddenError:
            logger.warning(
                "Privileged recipient blocked the bot",
                extra={"telegram_id": privileged_id},
            )
        except Exception:
            logger.exception(
                "Could not notify privileged recipient",
                extra={"telegram_id": privileged_id},
            )
    await callback.answer(text(language, "vpn_extension_requested"), show_alert=True)


@router.callback_query(F.data.in_(("vpn_format_link", "vpn_format_qr")))
async def handle_vpn_format_switch(
    callback: CallbackQuery,
    user_repository: UserRepository,
    vpn_extension_service: VPNExtensionService,
    xui_service: XUIService,
) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return

    user = user_repository.get(callback.from_user.id)
    if user is None:
        await callback.answer(text("en", "choose_language_first"), show_alert=True)
        return

    language = user["language"]
    target_format = "link" if callback.data == "vpn_format_link" else "qr"
    status = await vpn_extension_service.get_user_vpn_status(
        callback.from_user.id,
    )
    registration = status.registration or {}
    if status.kind != "active":
        if status.kind == "lookup_failed":
            await callback.answer(
                text(language, "vpn_register_error"),
                show_alert=True,
            )
            return
        if status.kind == "recreate":
            await callback.message.answer(
                text(language, "vpn_recreate_prompt"),
                reply_markup=vpn_recreate_keyboard(language),
            )
            await callback.answer()
            return
        if status.kind == "missing":
            from bot.user.commands import handle_register

            await handle_register(
                callback.message,
                user_repository,
                xui_service,
            )
            await callback.answer()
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
        elif (
            status.pending_status not in (None, "approved")
            and status.pending_requested_at
        ):
            caption += "\n\n" + text(
                language,
                "vpn_extension_sent",
                requested_at=status.pending_requested_at,
            )
        caption += "\n\n" + text(language, "vpn_help_link")
        await callback.message.answer(
            caption,
            reply_markup=reply_markup,
        )
        await callback.answer()
        return

    payload = status.live_payload or str(
        registration.get("qr_payload") or ""
    )
    reply_markup = vpn_delivery_keyboard(
        language,
        target_format,
        include_extension=(status.reply_action == "extension"),
    )
    status_caption = ""
    if status.kind == "active" and status.expires_at is not None:
        remaining_seconds = status.remaining_seconds
        if remaining_seconds >= 365 * 86400:
            status_caption = text(language, "vpn_status_long")
        else:
            status_caption = text(
                language,
                "vpn_status",
                expires_at=status.expires_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
                days=int(remaining_seconds // 86400),
                hours=int((remaining_seconds % 86400) // 3600),
                minutes=int((remaining_seconds % 3600) // 60),
            )
        status_caption += "\n\n"
        if target_format == "link":
            status_caption += text(language, "vpn_link_copy_hint") + "\n\n"
        status_caption += text(language, "vpn_help_link")

    if target_format == "link":
        if not payload:
            await callback.answer(text(language, "vpn_register_error"), show_alert=True)
            return
        await callback.message.answer(
            (
                status_caption + "\n\n"
                if status_caption
                else ""
            )
            + vpn_link_html(
                payload,
                title=text(language, "vpn_link_title"),
            ),
            reply_markup=reply_markup,
        )
    else:
        if not payload:
            await callback.answer(text(language, "vpn_register_error"), show_alert=True)
            return
        try:
            await callback.message.answer_photo(
                photo=BufferedInputFile(
                    render_qr_payload(payload),
                    filename="vpn-qr.png",
                ),
                caption=status_caption or None,
                reply_markup=reply_markup,
            )
        except Exception:
            logger.exception(
                "Could not send VPN QR for telegram_id=%s",
                callback.from_user.id,
            )
            await callback.answer(
                text(language, "vpn_register_error"),
                show_alert=True,
            )
            return

    await callback.answer()


@router.pre_checkout_query()
async def handle_pre_checkout(
    pre_checkout_query: PreCheckoutQuery,
) -> None:
    parts = pre_checkout_query.invoice_payload.split(":")
    valid = (
        len(parts) == 3
        and parts[0] == "donate"
        and parts[1].isdigit()
        and int(parts[1]) == pre_checkout_query.from_user.id
        and parts[2].isdigit()
        and int(parts[2]) in DONATION_CALLBACK_AMOUNTS.values()
    )
    await pre_checkout_query.answer(ok=valid)


@router.message(F.successful_payment)
async def handle_successful_payment(
    message: Message,
    user_repository: UserRepository,
) -> None:
    payment = message.successful_payment
    parts = payment.invoice_payload.split(":")
    if (
        len(parts) != 3
        or parts[0] != "donate"
        or not parts[1].isdigit()
        or not parts[2].isdigit()
        or int(parts[1]) != message.from_user.id
        or int(parts[2]) not in DONATION_CALLBACK_AMOUNTS.values()
    ):
        logger.warning(
            "Rejected successful donation payment with invalid payload from tg_id=%s",
            message.from_user.id,
        )
        return
    if (
        payment.currency != "XTR"
        or payment.total_amount != int(parts[2])
    ):
        logger.warning(
            "Rejected successful donation payment with invalid currency/amount "
            "from tg_id=%s",
            message.from_user.id,
        )
        return

    stars = int(parts[2])
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    try:
        saved = user_repository.save_donation(
            telegram_id=message.from_user.id,
            stars=stars,
            telegram_payment_charge_id=payment.telegram_payment_charge_id,
            provider_payment_charge_id=payment.provider_payment_charge_id or "",
            currency=payment.currency,
            total_amount=payment.total_amount,
            invoice_payload=payment.invoice_payload,
            created_at=created_at,
        )
    except ValueError:
        logger.exception(
            "Could not save successful donation for tg_id=%s",
            message.from_user.id,
        )
        return

    if saved is not None:
        user = user_repository.get(message.from_user.id)
        language = user["language"] if user else "en"
        logger.info(
            "Donation saved: tg_id=%s stars=%s charge_id=%s",
            message.from_user.id,
            stars,
            payment.telegram_payment_charge_id,
        )
        await message.answer(text(language, "donation_saved", stars=stars))
