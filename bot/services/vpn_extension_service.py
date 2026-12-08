import asyncio
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable
from pathlib import Path

import aiohttp

from bot.repositories.user_repository import UserRepository
from bot.services.xui import XUIService, XUIServiceError, save_qr_payload
from bot.utils.time_utils import parse_utc


logger = logging.getLogger(__name__)


class VPNExtensionServiceError(RuntimeError):
    pass


class InvalidExtensionRequest(VPNExtensionServiceError):
    pass


class ExtensionRequestPending(VPNExtensionServiceError):
    def __init__(self, requested_at: str, remaining: timedelta):
        super().__init__("VPN extension request is rate limited")
        self.requested_at = requested_at
        self.remaining = remaining


class ExtensionRequestDeclinedWait(VPNExtensionServiceError):
    def __init__(self, remaining: timedelta):
        super().__init__("VPN extension request declined cooldown is active")
        self.remaining = remaining


class MissingVPNRegistration(VPNExtensionServiceError):
    pass


class MissingVPNClient(VPNExtensionServiceError):
    pass


class VPNTrafficLimitReached(VPNExtensionServiceError):
    pass


class ExtensionRequestConflict(VPNExtensionServiceError):
    pass


@dataclass(frozen=True)
class VPNExtensionSubmission:
    request: dict
    registration: dict
    user: dict
    live_expiry_ms: int
    live_expiry: datetime | None
    requested_at: str
    now: datetime


@dataclass(frozen=True)
class VPNExtensionApproval:
    request: dict
    registration: dict
    owner: dict | None
    expires_at: datetime
    remaining: timedelta


@dataclass(frozen=True)
class VPNUserStatus:
    kind: str
    registration: dict | None
    expires_at: datetime | None
    remaining_seconds: float
    live_payload: str | None
    reply_action: str | None
    decline_available_at: datetime | None
    pending_requested_at: str | None
    pending_status: str | None = None


class VPNExtensionService:
    def __init__(
        self,
        user_repository: UserRepository,
        xui: XUIService,
        allowed_hours: tuple[int, ...] = (),
        clock: Callable[[], datetime] | None = None,
    ):
        self.user_repository = user_repository
        self.xui = xui
        self.allowed_hours = allowed_hours
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    async def get_user_vpn_status(self, telegram_id: int) -> VPNUserStatus:
        now = self.clock()
        registration = self.user_repository.latest_vpn_registration(telegram_id)
        if registration is None:
            return VPNUserStatus(
                kind="missing",
                registration=None,
                expires_at=None,
                remaining_seconds=0,
                live_payload=None,
                reply_action=None,
                decline_available_at=None,
                pending_requested_at=None,
            )

        if not registration.get("qr_image_path"):
            return VPNUserStatus(
                kind="missing",
                registration=registration,
                expires_at=None,
                remaining_seconds=0,
                live_payload=None,
                reply_action=None,
                decline_available_at=None,
                pending_requested_at=None,
            )

        try:
            await self.xui.invalidate_clients_cache()
            client = await self.xui.get_client_state(
                registration["xui_client_id"],
                telegram_id,
            )
        except (XUIServiceError, aiohttp.ClientError, TimeoutError):
            return VPNUserStatus(
                kind="lookup_failed",
                registration=registration,
                expires_at=None,
                remaining_seconds=0,
                live_payload=None,
                reply_action=None,
                decline_available_at=None,
                pending_requested_at=None,
            )

        if client is None:
            return VPNUserStatus(
                kind="recreate",
                registration=registration,
                expires_at=None,
                remaining_seconds=0,
                live_payload=None,
                reply_action=None,
                decline_available_at=None,
                pending_requested_at=None,
            )

        live_client_id = str(
            client.get("id")
            or client.get("password")
            or ""
        ).strip()
        if live_client_id and live_client_id != str(
            registration.get("xui_client_id") or ""
        ):
            self.user_repository.sync_vpn_registration_xui_client(
                registration["id"],
                live_client_id,
            )
            registration = {
                **registration,
                "xui_client_id": live_client_id,
            }

        live_payload = None
        email = str(
            client.get("email")
            or client.get("subId")
            or client.get("sub_id")
            or ""
        ).strip()
        if email:
            try:
                links = await self.xui.get_client_links(email)
                if links:
                    live_payload = links[0]
                    stored_payload = registration.get("qr_payload")
                    if live_payload != stored_payload:
                        qr_image_path = registration.get("qr_image_path")
                        if isinstance(qr_image_path, str) and qr_image_path:
                            await asyncio.to_thread(
                                save_qr_payload,
                                live_payload,
                                Path(qr_image_path),
                            )
                        self.user_repository.update_vpn_qr_payload(
                            registration["id"],
                            live_payload,
                        )
            except (XUIServiceError, aiohttp.ClientError, TimeoutError):
                pass

        if not bool(client.get("enable", True)):
            expires_at = now - timedelta(seconds=1)
        else:
            expiry_ms = int(client.get("expiryTime", 0) or 0)
            if expiry_ms > 0:
                expires_at = datetime.fromtimestamp(
                    expiry_ms / 1000,
                    timezone.utc,
                )
                expires_text = expires_at.strftime(
                    "%Y-%m-%d %H:%M:%S UTC"
                )
                self.user_repository.sync_vpn_registration_expiry(
                    registration["id"],
                    expires_text,
                )
            else:
                expires_at = datetime.max.replace(tzinfo=timezone.utc)

        remaining_seconds = max(
            (expires_at - now).total_seconds(),
            0,
        )
        latest_extension = self.user_repository.latest_extension_request(
            telegram_id
        )
        decline_available_at = None
        pending_requested_at = None
        latest_extension_at = None
        if latest_extension:
            pending_requested_at = latest_extension.get("requested_at")
            latest_extension_at = parse_utc(
                latest_extension.get("requested_at", "")
            )
            if latest_extension["status"] == "declined":
                declined_at = parse_utc(
                    latest_extension.get("handled_at", "")
                )
                if declined_at is not None:
                    decline_available_at = declined_at + timedelta(hours=24)

        reply_action = None
        if expires_at > now:
            if remaining_seconds < 86400:
                if (
                    decline_available_at is None
                    or decline_available_at <= now
                ) and (
                    latest_extension is None
                    or latest_extension["status"] == "approved"
                    or latest_extension_at is None
                    or latest_extension_at + timedelta(hours=1) <= now
                ):
                    reply_action = "extension"
            else:
                latest_reissue = self.user_repository.latest_reissue_request(
                    telegram_id
                )
                pending_reissue_matches_registration = (
                    latest_reissue is not None
                    and latest_reissue["status"] == "pending"
                    and str(latest_reissue.get("xui_client_id") or "")
                    == str(registration["xui_client_id"])
                    and int(latest_reissue.get("vpn_registration_id") or 0)
                    == int(registration["id"])
                )
                if not pending_reissue_matches_registration:
                    reply_action = "reissue"
        else:
            if (
                decline_available_at is None
                or decline_available_at <= now
            ) and (
                latest_extension is None
                or latest_extension["status"] == "approved"
                or latest_extension_at is None
                or latest_extension_at + timedelta(hours=1) <= now
            ):
                reply_action = "extension"

        kind = "active" if expires_at > now else "expired"
        return VPNUserStatus(
            kind=kind,
            registration=registration,
            expires_at=expires_at,
            remaining_seconds=remaining_seconds,
            live_payload=live_payload,
            reply_action=reply_action,
            decline_available_at=decline_available_at,
            pending_requested_at=pending_requested_at,
            pending_status=(
                latest_extension.get("status")
                if latest_extension is not None
                else None
            ),
        )

    async def submit(self, telegram_id: int, user: dict) -> VPNExtensionSubmission:
        registration = self.user_repository.latest_vpn_registration(telegram_id)
        if registration is None:
            raise MissingVPNRegistration

        now = self.clock()
        client = await self.xui.get_client_state(
            registration["xui_client_id"],
            telegram_id,
        )
        if client is None:
            raise MissingVPNClient

        live_expiry_ms = int(client.get("expiryTime", 0) or 0)
        live_expiry = (
            datetime.fromtimestamp(live_expiry_ms / 1000, timezone.utc)
            if live_expiry_ms > 0
            else None
        )

        latest = self.user_repository.latest_extension_request(telegram_id)
        latest_at = parse_utc(latest["requested_at"]) if latest else None
        if latest and latest["status"] == "declined":
            declined_at = parse_utc(latest.get("handled_at", ""))
            if declined_at is not None:
                declined_available_at = declined_at + timedelta(hours=24)
                if declined_available_at > now:
                    raise ExtensionRequestDeclinedWait(
                        declined_available_at - now
                    )

        if (
            latest
            and latest["status"] in ("pending", "declined")
            and latest_at is not None
            and latest_at + timedelta(hours=1) > now
        ):
            raise ExtensionRequestPending(
                latest["requested_at"],
                latest_at + timedelta(hours=1) - now,
            )

        requested_at = now.strftime("%Y-%m-%d %H:%M:%S UTC")
        saved = self.user_repository.create_extension_request(
            telegram_id=telegram_id,
            vpn_registration_id=registration["id"],
            xui_client_id=registration["xui_client_id"],
            requested_at=requested_at,
        )
        if saved is None:
            raise ExtensionRequestConflict

        return VPNExtensionSubmission(
            request=saved,
            registration=registration,
            user=user,
            live_expiry_ms=live_expiry_ms,
            live_expiry=live_expiry,
            requested_at=requested_at,
            now=now,
        )

    async def approve(
        self,
        request_id: int,
        hours: int,
        handled_by: int,
    ) -> VPNExtensionApproval:
        if hours not in self.allowed_hours:
            raise InvalidExtensionRequest

        request = self.user_repository.get_extension_request(request_id)
        if request is None or request["status"] != "pending":
            raise InvalidExtensionRequest

        registration = self.user_repository.get_vpn_registration(
            request["vpn_registration_id"]
        )
        if (
            registration is None
            or registration["telegram_id"] != request["telegram_id"]
            or registration["xui_client_id"] != request["xui_client_id"]
        ):
            raise InvalidExtensionRequest

        if self.user_repository.claim_extension_request(request_id) is None:
            raise ExtensionRequestConflict

        owner = self.user_repository.get(request["telegram_id"])
        owner_comment = XUIService.build_client_comment(
            request["telegram_id"],
            owner.get("first_name") if owner else None,
            owner.get("last_name") if owner else None,
            owner.get("username") if owner else None,
        )

        now = self.clock()
        try:
            client = await self.xui.get_client_state(
                registration["xui_client_id"],
                request["telegram_id"],
            )
        except (XUIServiceError, aiohttp.ClientError, TimeoutError):
            self.user_repository.release_extension_request(request_id)
            raise
        if client is None:
            self.user_repository.release_extension_request(request_id)
            raise MissingVPNClient

        try:
            total_gb = int(client.get("totalGB", client.get("total", 0)) or 0)
        except (TypeError, ValueError):
            total_gb = 0
        try:
            used_bytes = (
                int(client.get("up", 0) or 0)
                + int(client.get("down", 0) or 0)
            )
        except (TypeError, ValueError):
            used_bytes = 0
        if total_gb > 0 and used_bytes >= total_gb:
            try:
                self.user_repository.release_extension_request(request_id)
            except sqlite3.Error:
                logger.exception(
                    "Could not release traffic-limited extension request_id=%s",
                    request_id,
                )
            raise VPNTrafficLimitReached

        live_expiry_ms = int(client.get("expiryTime", 0) or 0)
        live_expiry = (
            datetime.fromtimestamp(live_expiry_ms / 1000, timezone.utc)
            if live_expiry_ms > 0
            else None
        )
        try:
            saved_target_ms = int(request.get("target_expiry_ms", 0) or 0)
        except (TypeError, ValueError):
            saved_target_ms = 0
        try:
            saved_base_ms = int(request.get("base_expiry_ms", 0) or 0)
        except (TypeError, ValueError):
            saved_base_ms = 0
        if saved_target_ms > 0:
            new_expiry = datetime.fromtimestamp(
                saved_target_ms / 1000,
                timezone.utc,
            )
            expected_target_ms = (
                int(
                    saved_base_ms
                    + timedelta(hours=hours).total_seconds() * 1000
                )
                if saved_base_ms > 0
                else saved_target_ms
            )
            target_matches_choice = (
                abs(saved_target_ms - int(expected_target_ms)) <= 1000
                and new_expiry > now
            )
            if (
                target_matches_choice
                and abs(live_expiry_ms - saved_target_ms) <= 1000
                and bool(client.get("enable", True))
            ):
                verification = client
            else:
                verification = None
                try:
                    cleared = self.user_repository.clear_extension_target(
                        request_id
                    )
                except sqlite3.Error:
                    self.user_repository.release_extension_request(request_id)
                    raise
                if cleared is None:
                    raise XUIServiceError("Could not clear stale extension target")
                base_expiry = live_expiry if live_expiry and live_expiry > now else now
                new_expiry = base_expiry + timedelta(hours=hours)
                new_expiry_ms = int(new_expiry.timestamp() * 1000)
                base_expiry_ms = int(base_expiry.timestamp() * 1000)
                try:
                    if self.user_repository.save_extension_target(
                        request_id,
                        base_expiry_ms,
                        new_expiry_ms,
                    ) is None:
                        raise XUIServiceError("Could not persist extension target")
                except sqlite3.Error:
                    self.user_repository.release_extension_request(request_id)
                    raise
        else:
            base_expiry = live_expiry if live_expiry and live_expiry > now else now
            new_expiry = base_expiry + timedelta(hours=hours)
            new_expiry_ms = int(new_expiry.timestamp() * 1000)
            base_expiry_ms = int(base_expiry.timestamp() * 1000)
            try:
                if self.user_repository.save_extension_target(
                    request_id,
                    base_expiry_ms,
                    new_expiry_ms,
                ) is None:
                    raise XUIServiceError("Could not persist extension target")
            except sqlite3.Error:
                self.user_repository.release_extension_request(request_id)
                raise
            verification = None

        try:
            if verification is None:
                await self.xui.extend_client(
                    inbound_id=registration["xui_inbound_id"],
                    client_id=registration["xui_client_id"],
                    expiry_time_ms=int(new_expiry.timestamp() * 1000),
                    comment=owner_comment,
                )
                verification = await self.xui.get_client_state(
                    registration["xui_client_id"],
                    request["telegram_id"],
                )
        except (XUIServiceError, aiohttp.ClientError, TimeoutError):
            self.user_repository.release_extension_request(request_id)
            raise
        if verification is None:
            self.user_repository.release_extension_request(request_id)
            raise XUIServiceError("3X-UI client disappeared after extension")

        verified_expiry_ms = int(verification.get("expiryTime", 0) or 0)
        if abs(verified_expiry_ms - int(new_expiry.timestamp() * 1000)) > 1000:
            self.user_repository.release_extension_request(request_id)
            raise XUIServiceError("3X-UI did not persist the requested expiry")
        if not bool(verification.get("enable", True)):
            self.user_repository.release_extension_request(request_id)
            raise XUIServiceError("3X-UI client remained disabled after extension")

        verified_expiry = datetime.fromtimestamp(
            verified_expiry_ms / 1000,
            timezone.utc,
        )
        expires_at = verified_expiry.strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            if self.user_repository.extend_vpn_registration(
                registration["id"],
                expires_at,
            ) is None:
                self.user_repository.release_extension_request(request_id)
                raise XUIServiceError("Could not update local VPN registration")
        except sqlite3.Error:
            self.user_repository.release_extension_request(request_id)
            raise

        handled_at = now.strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            if self.user_repository.handle_extension_request(
                request_id,
                handled_by,
                handled_at,
                status="approved",
            ) is None:
                self.user_repository.release_extension_request(request_id)
                raise ExtensionRequestConflict
        except sqlite3.Error:
            self.user_repository.release_extension_request(request_id)
            raise

        remaining = max(
            verified_expiry - self.clock(),
            timedelta(0),
        )
        return VPNExtensionApproval(
            request=request,
            registration=registration,
            owner=owner,
            expires_at=verified_expiry,
            remaining=remaining,
        )
