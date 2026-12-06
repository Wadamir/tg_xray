import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties

from bot.config.settings import settings
from bot.db.db import Database
from bot.admin.commands import router as admin_commands_router
from bot.moderator.commands import router as moderator_commands_router
from bot.handlers.callbacks import router as callbacks_router
from bot.handlers.messages import router as messages_router
from bot.user.commands import router as user_commands_router
from bot.repositories.user_repository import UserRepository
from bot.services.xui import XUIService
from bot.services.report_service import ReportService
from bot.services.vpn_extension_service import VPNExtensionService


logger = logging.getLogger(__name__)


def setup_bot() -> tuple[Bot, Dispatcher]:
    bot_properties = DefaultBotProperties(parse_mode="HTML")
    bot = Bot(token=settings.bot_token, default=bot_properties)
    dp = Dispatcher()

    database = Database(
        settings.db_path,
        vpn_duration_days=settings.vpn_duration_days,
    )
    user_repository = UserRepository(database)

    xui_service = XUIService(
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
        clients_cache_ttl_seconds=(
            settings.xui_clients_cache_ttl_seconds
        ),
    )
    vpn_extension_service = VPNExtensionService(
        user_repository=user_repository,
        xui=xui_service,
        allowed_hours=settings.xui_expand_hours,
    )
    report_service = ReportService(
        user_repository=user_repository,
        xui_service=xui_service,
    )

    dp.workflow_data.update(
        user_repository=user_repository,
        xui_service=xui_service,
        vpn_extension_service=vpn_extension_service,
        report_service=report_service,
        database=database,
    )

    dp.include_router(admin_commands_router)
    dp.include_router(moderator_commands_router)
    dp.include_router(callbacks_router)
    dp.include_router(user_commands_router)
    dp.include_router(messages_router)
    logger.info("Telegram handlers registered [success]")

    return bot, dp
