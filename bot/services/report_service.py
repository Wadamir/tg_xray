from datetime import datetime, timezone
from html import escape

import aiohttp

from bot.i18n import text
from bot.repositories.user_repository import UserRepository
from bot.services.xui import XUIService, XUIServiceError
from bot.utils.time_utils import format_remaining_text


class ReportService:
    def __init__(
        self,
        user_repository: UserRepository,
        xui_service: XUIService,
        clock=None,
    ):
        self.user_repository = user_repository
        self.xui_service = xui_service
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    @staticmethod
    def _report_name(row: dict) -> str:
        name = " ".join(
            part
            for part in (row.get("first_name"), row.get("last_name"))
            if part
        )
        if name:
            return escape(name)
        if row.get("username"):
            return "@" + escape(row["username"])
        return escape(str(row.get("telegram_id", "")))

    async def get_pending_requests_report(
        self,
        language: str,
    ) -> tuple[str, list[tuple[str, int]]]:
        requests = self.user_repository.pending_extension_requests()
        if not requests:
            return text(language, "admin_extension_requests_empty"), []

        lines = [text(language, "admin_extension_requests")]
        request_buttons = []
        now = self.clock()

        for request in requests:
            request_type = request["request_type"]
            emoji = "🟦"
            request_buttons.append((request_type, request["id"]))
            name = " ".join(
                part
                for part in (request.get("first_name"), request.get("last_name"))
                if part
            )
            if not name:
                name = f"@{request['username']}" if request.get("username") else "—"

            remaining = text(language, "admin_vpn_lookup_failed")
            try:
                client = await self.xui_service.get_client_state(
                    request["xui_client_id"],
                    request["telegram_id"],
                )
                if client is not None:
                    expiry_ms = int(client.get("expiryTime", 0) or 0)
                    if expiry_ms > 0:
                        expires_at = datetime.fromtimestamp(
                            expiry_ms / 1000,
                            timezone.utc,
                        )
                        delta = expires_at - now
                        if delta.total_seconds() <= 0:
                            remaining = text(language, "admin_vpn_expired")
                        else:
                            remaining = format_remaining_text(
                                language,
                                delta.total_seconds(),
                            )
            except (XUIServiceError, aiohttp.ClientError, TimeoutError):
                remaining = text(language, "admin_vpn_lookup_failed")

            lines.append(
                text(
                    language,
                    "admin_pending_request_row",
                    emoji=emoji,
                    request_id=request["id"],
                    telegram_id=request["telegram_id"],
                    name=escape(name),
                    requested_at=request["requested_at"],
                    remaining=remaining,
                )
            )

        return "\n".join(lines), request_buttons

    def get_donation_report(self, language: str) -> str:
        now = self.clock().strftime("%Y-%m-%d %H:%M:%S UTC")
        stats = self.user_repository.donation_stats(now)
        all_lines = [
            text(
                language,
                "stats_donor_line",
                name=self._report_name(row),
                count=row["donation_count"],
                stars=row["stars"],
            )
            for row in stats["all_donors"]
        ]
        today_lines = [
            text(
                language,
                "stats_donor_line",
                name=self._report_name(row),
                count=row["donation_count"],
                stars=row["stars"],
            )
            for row in stats["today_donors"]
        ]
        recent_lines = []
        for row in stats["recent_donations"]:
            name = " ".join(
                part
                for part in (row.get("first_name"), row.get("last_name"))
                if part
            )
            if not name and row.get("username"):
                name = f"@{row['username']}"
            if not name:
                name = str(row["telegram_id"])
            recent_lines.append(
                f"{escape(name)} (TG: <code>{row['telegram_id']}</code>) — "
                f"{row['stars']} Stars — {row['created_at']}"
            )

        donors_parts = []
        if all_lines:
            donors_parts.append(text(language, "stats_donors_all_title"))
            donors_parts.extend(all_lines)
        else:
            donors_parts.append(text(language, "stats_donors_empty"))
        if today_lines:
            donors_parts.append("\n" + text(language, "stats_donors_today_title"))
            donors_parts.extend(today_lines)
        if recent_lines:
            donors_parts.append("\n" + text(language, "stats_donors_recent_title"))
            donors_parts.extend(recent_lines)

        return text(
            language,
            "stats_donations",
            total_count=stats["total_count"],
            total_stars=stats["total_stars"],
            today_count=stats["today_count"],
            today_stars=stats["today_stars"],
            donors="\n".join(donors_parts),
        )

    def get_user_report(self, language: str, active_role: str) -> str:
        now = self.clock().strftime("%Y-%m-%d %H:%M:%S UTC")
        stats = self.user_repository.user_stats(now)
        if active_role != "admin":
            return text(
                language,
                "stats_users",
                total_users=stats["total_users"],
                new_users_today=stats["new_users_today"],
                active_users_today=stats["active_users_today"],
            )

        names = []
        for row in stats["today_users"]:
            name = " ".join(
                part
                for part in (row.get("first_name"), row.get("last_name"))
                if part
            )
            if not name and row.get("username"):
                name = f"@{row['username']}"
            if not name:
                name = str(row["telegram_id"])
            names.append(escape(name))
        today_users = ", ".join(names) if names else text(language, "stats_users_today_empty")
        return text(
            language,
            "stats_users_admin",
            total_users=stats["total_users"],
            new_users_today=stats["new_users_today"],
            today_users=today_users,
            total_qr=stats["total_qr"],
            qr_today=stats["qr_today"],
        )

    def get_expiring_report(self, language: str) -> str:
        now = self.clock().strftime("%Y-%m-%d %H:%M:%S UTC")
        stats = self.user_repository.expiring_qr_stats(now, 24)
        expiring_lines = [
            text(
                language,
                "stats_expiring_line",
                name=self._report_name(row),
                expires_at=row["expires_at"],
            )
            for row in stats["expiring"]
        ]
        expiring_text = "\n".join(expiring_lines) or text(
            language,
            "stats_expiring_empty",
        )
        return text(
            language,
            "stats_3xui_moderator",
            total_qr=stats["total_qr"],
            qr_today=stats["qr_today"],
            expiring_count=len(stats["expiring"]),
            expiring=expiring_text,
        )
