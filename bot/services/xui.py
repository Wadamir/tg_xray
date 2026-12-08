import base64
import asyncio
import io
import json
import ssl
import uuid
import socket
import re
import time
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
from urllib.parse import quote, urlencode, urlparse

import aiohttp
import qrcode
from qrcode.constants import ERROR_CORRECT_L


logger = logging.getLogger(__name__)


def render_qr_payload(payload: str) -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    buffer = io.BytesIO()
    qr.make_image().save(buffer)
    return buffer.getvalue()


def save_qr_payload(payload: str, qr_path: Path) -> None:
    qr_path.parent.mkdir(parents=True, exist_ok=True)
    qr_path.write_bytes(render_qr_payload(payload))


class XUIServiceError(RuntimeError):
    pass


class XUIService:
    def __init__(
        self,
        panel_url: str,
        username: str | None = None,
        password: str | None = None,
        host_header: str | None = None,
        inbound_id: int | None = None,
        free_group: str | None = None,
        paid_group: str | None = None,
        vip_group: str | None = None,
        verify_ssl: bool = False,
        api_token: str | None = None,
        limit_hwid: int | None = None,
        clients_cache_ttl_seconds: float = 20.0,
    ):
        self.panel_url = panel_url.rstrip("/") + "/"
        self.username = username
        self.password = password
        self.host_header = host_header
        self.api_token = api_token.strip() if api_token else None
        self.inbound_id = inbound_id
        self.free_group = free_group.strip() if free_group else None
        self.paid_group = paid_group.strip() if paid_group else None
        self.vip_group = vip_group.strip() if vip_group else None
        self.verify_ssl = verify_ssl
        self.limit_hwid = limit_hwid
        self.csrf_token: str | None = None
        self.clients_cache_ttl_seconds = max(
            0.0,
            float(clients_cache_ttl_seconds),
        )
        self._clients_cache: list[dict] | None = None
        self._clients_cache_at: float | None = None
        self._clients_cache_lock = asyncio.Lock()
        self._base_path_discovered = False
        self._base_path_discovery_lock = asyncio.Lock()
        self._session: aiohttp.ClientSession | None = None
        self._session_lock = asyncio.Lock()

    @staticmethod
    def build_client_email(
        telegram_id: int,
        issued_at: str,
    ) -> str:
        issued_at_dt = datetime.strptime(
            issued_at,
            "%Y-%m-%d %H:%M:%S UTC",
        ).replace(tzinfo=timezone.utc)
        return (
            f"tg_{telegram_id}_"
            f"{issued_at_dt.strftime('%Y-%m-%d')}_"
            f"{uuid.uuid4().hex[:8]}"
        )

    @staticmethod
    def is_bot_client_email(telegram_id: int, email: str) -> bool:
        return email.strip().startswith(f"tg_{telegram_id}_")

    async def _get_session(self) -> aiohttp.ClientSession:
        async with self._session_lock:
            if self._session is None or self._session.closed:
                ssl_context = None
                if not self.verify_ssl:
                    ssl_context = ssl.create_default_context()
                    ssl_context.check_hostname = False
                    ssl_context.verify_mode = ssl.CERT_NONE
                connector = aiohttp.TCPConnector(
                    ssl=ssl_context if ssl_context is not None else True,
                    limit=100,
                )
                self._session = aiohttp.ClientSession(
                    connector=connector,
                    connector_owner=True,
                    timeout=aiohttp.ClientTimeout(total=20),
                )
            return self._session

    async def close(self) -> None:
        async with self._session_lock:
            if self._session is not None and not self._session.closed:
                await self._session.close()
            self._session = None

    async def _invalidate_clients_cache(self) -> None:
        async with self._clients_cache_lock:
            self._clients_cache = None
            self._clients_cache_at = None

    async def invalidate_clients_cache(self) -> None:
        await self._invalidate_clients_cache()

    @staticmethod
    def build_client_comment(
        telegram_id: int,
        first_name: str | None,
        last_name: str | None,
        username: str | None,
    ) -> str:
        name = " ".join(
            part.strip()
            for part in (first_name, last_name)
            if part and part.strip()
        )
        nickname = f"@{username}" if username else str(telegram_id)
        if name:
            return f"{name} | {nickname}"
        return nickname

    def _request_headers(
        self,
        extra: dict[str, str] | None = None,
    ) -> dict[str, str]:
        headers = {}
        if self.host_header:
            headers["Host"] = self.host_header
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"
        if extra:
            headers.update(extra)
        if self.csrf_token:
            headers.setdefault("X-CSRF-Token", self.csrf_token)
        return headers

    async def verify_connection(self) -> None:
        session = await self._get_session()
        logger.info(
            "3X-UI startup check: panel_url=%s verify_ssl=%s",
            self.panel_url,
            self.verify_ssl,
        )
        try:
            await self._discover_base_path(session)
        except aiohttp.ClientError as exc:
            raise XUIServiceError(
                "Could not connect to 3X-UI. Check XUI_ACCESS_URL."
            ) from exc
        logger.info(
            "3X-UI startup check: panel page reachable at %s [success]",
            self.panel_url,
        )
        if self.api_token:
            await self._verify_api_token(session)
        else:
            await self._login(session)
        await self._verify_client_groups(session)

    async def _verify_client_groups(
        self,
        session: aiohttp.ClientSession,
    ) -> None:
        configured = [
            ("XUI_FREE_GROUP", self.free_group),
            ("XUI_PAID_GROUP", self.paid_group),
            ("XUI_VIP_GROUP", self.vip_group),
        ]
        configured = [(name, value) for name, value in configured if value]
        if not configured:
            logger.info("3X-UI startup check: client groups not configured")
            return

        url = self.panel_url + "panel/api/clients/groups"
        async with session.get(
            url,
            headers=self._request_headers({
                "Accept": "application/json",
            }),
        ) as response:
            text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"Could not verify 3X-UI client groups, HTTP "
                    f"{response.status}: {text[:500]}"
                )
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid client groups JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            message = data.get("msg") if isinstance(data, dict) else ""
            raise XUIServiceError(
                f"Could not verify 3X-UI client groups: "
                f"{message or 'success=false'}"
            )

        rows = data.get("obj") or []
        if not isinstance(rows, list):
            raise XUIServiceError(
                "3X-UI returned an invalid client groups response"
            )
        existing_names = {
            str(
                row.get("name")
                or row.get("groupName")
                or ""
            ).strip().lower()
            for row in rows
            if isinstance(row, dict)
        }

        for variable_name, group_name in configured:
            if group_name.lower() not in existing_names:
                raise XUIServiceError(
                    f"{variable_name}={group_name} does not exist in 3X-UI"
                )
            logger.info(
                "3X-UI startup check: client group %s exists [success]",
                group_name,
            )

    async def _verify_api_token(
        self,
        session: aiohttp.ClientSession,
    ) -> None:
        url = self.panel_url + "panel/api/inbounds/list"
        async with session.get(
            url,
            headers=self._request_headers({
                "Accept": "application/json",
            }),
        ) as response:
            text = await response.text()
            if response.status == 401:
                raise XUIServiceError(
                    "Could not authenticate to 3X-UI: invalid or expired XUI_API_TOKEN."
                )
            if response.status == 403:
                raise XUIServiceError(
                    "3X-UI rejected XUI_API_TOKEN. "
                    "Create an enabled API token with admin scope."
                )
            if response.status != 200:
                raise XUIServiceError(
                    f"3X-UI API token check failed with HTTP {response.status}: "
                    f"{text[:500]}"
                )
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid JSON during API token verification"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            message = data.get("msg") if isinstance(data, dict) else ""
            raise XUIServiceError(
                f"3X-UI API token was rejected: {message or 'success=false'}"
            )
        logger.info(
            "3X-UI startup check: Bearer API token authenticated [success]"
        )
        inbound_count = len(data.get("obj") or []) if isinstance(data.get("obj"), list) else None
        logger.info(
            "3X-UI startup check: inbound API reachable; inbound_count=%s [success]",
            inbound_count if inbound_count is not None else "unknown",
        )

    async def create_registration(
        self,
        telegram_id: int,
        first_name: str | None,
        last_name: str | None,
        username: str | None,
        registered_at: str,
        storage_path: str,
        issued_at: str,
        duration_days: int,
        remaining_ms: int | None = None,
        total_gb: int = 0,
        used_up: int = 0,
        used_down: int = 0,
    ) -> dict:
        session = await self._get_session()
        await self._discover_base_path(session)
        if not self.api_token:
            await self._login(session)
        inbound = await self._get_inbound(session)

        client_id = str(uuid.uuid4())
        issued_at_dt = datetime.strptime(
            issued_at,
            "%Y-%m-%d %H:%M:%S UTC",
        ).replace(tzinfo=timezone.utc)
        email = self.build_client_email(telegram_id, issued_at)
        expires_at_dt = (
            issued_at_dt + timedelta(milliseconds=remaining_ms)
            if remaining_ms is not None
            else issued_at_dt + timedelta(days=duration_days)
        )
        await self._add_client(
            session,
            inbound,
            client_id,
            email,
            telegram_id,
            int(expires_at_dt.timestamp() * 1000),
            self.build_client_comment(
                telegram_id,
                first_name,
                last_name,
                username,
            ),
            total_gb=total_gb,
            used_up=used_up,
            used_down=used_down,
        )
        if self.free_group:
            await self._add_client_to_group(
                session,
                [email],
                self.free_group,
            )
        links = await self.get_client_links(email)

        payload = links[0] if links else self._build_uri(
            inbound,
            client_id,
            email,
            first_name,
        )
        await self._invalidate_clients_cache()
        qr_directory = Path(storage_path).parent / "qrcodes"
        qr_path = qr_directory / f"{telegram_id}-{issued_at[:10]}-{uuid.uuid4().hex[:8]}.png"
        await asyncio.to_thread(save_qr_payload, payload, qr_path)

        return {
            "xui_inbound_id": int(inbound["id"]),
            "xui_client_id": client_id,
            "email": email,
            "qr_payload": payload,
            "qr_image_path": str(qr_path),
            "expires_at": expires_at_dt.strftime("%Y-%m-%d %H:%M:%S UTC"),
        }

    async def _discover_base_path(self, session: aiohttp.ClientSession) -> None:
        async with self._base_path_discovery_lock:
            if self._base_path_discovered:
                return

            for candidate in self._base_url_candidates():
                try:
                    async with session.get(
                        candidate,
                        headers=self._request_headers(),
                    ) as response:
                        if response.status not in (200, 301, 302, 303, 307, 308):
                            continue
                        html = await response.text()
                        final_url = str(response.url)
                except aiohttp.ClientError:
                    continue

                final_path = urlparse(final_url).path.rstrip("/")
                if (
                    final_path
                    and final_path != ""
                    and "/assets/" not in final_path
                    and not final_path.endswith("/login")
                ):
                    self.panel_url = f"{final_url.rstrip('/')}/"
                    self._base_path_discovered = True
                    return

                match = re.search(
                    r'window\.X_UI_BASE_PATH\s*=\s*[`"\']([^`"\']*)[`"\']',
                    html,
                )
                if match:
                    base_path = match.group(1).strip().strip("/")
                    if base_path:
                        self.panel_url = f"{candidate}{base_path}/"
                        self._base_path_discovered = True
                        return

                match = re.search(
                    r'(?:src|href)=["\']([^"\']*/assets/[^"\']+)["\']',
                    html,
                )
                if match:
                    asset_path = match.group(1)
                    prefix = asset_path.split("/assets/", 1)[0].strip("/")
                    if prefix:
                        self.panel_url = f"{candidate}{prefix}/"
                        self._base_path_discovered = True
                        return

    async def _get_csrf_token(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
    ) -> str:
        url = base_url + "csrf-token"
        logger.info(
            "3X-UI startup check: requesting CSRF token from %s",
            url,
        )
        async with session.get(
            url,
            headers=self._request_headers(),
        ) as response:
            text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"GET /csrf-token failed with HTTP {response.status}: "
                    f"{text[:500]}"
                )
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "GET /csrf-token returned invalid JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            message = data.get("msg") if isinstance(data, dict) else ""
            raise XUIServiceError(
                f"GET /csrf-token was rejected: {message or 'success=false'}"
            )

        token = data.get("obj")
        if not isinstance(token, str) or not token.strip():
            raise XUIServiceError(
                "GET /csrf-token returned no token"
            )
        self.csrf_token = token.strip()
        return self.csrf_token

    async def _login(self, session: aiohttp.ClientSession) -> None:
        for base_url in self._base_url_candidates():
            url = base_url + "login"
            try:
                csrf_token = await self._get_csrf_token(session, base_url)
            except XUIServiceError as exc:
                raise XUIServiceError(
                    f"3X-UI CSRF setup failed: {exc}"
                ) from exc

            logger.info(
                "3X-UI startup check: CSRF token obtained [success]"
            )
            request_headers = self._request_headers({
                "Accept": "application/json, text/plain, */*",
                "X-Requested-With": "XMLHttpRequest",
                "X-CSRF-Token": csrf_token,
            })
            login_attempts = (
                {"json": {
                    "username": self.username,
                    "password": self.password,
                    "twoFactorCode": "",
                }, "headers": request_headers},
                {"data": {
                    "username": self.username,
                    "password": self.password,
                    "twoFactorCode": "",
                }, "headers": request_headers},
            )
            panel_message = ""
            not_found = False
            forbidden = False

            for request_kwargs in login_attempts:
                payload_format = "json" if "json" in request_kwargs else "form"
                request_body = request_kwargs.pop(payload_format if payload_format == "json" else "data", None)
                headers = request_kwargs.pop("headers", {})
                logger.info(
                    "3X-UI startup check: trying login endpoint %s using %s",
                    url,
                    payload_format,
                )
                async with session.post(
                    url,
                    json=request_body if payload_format == "json" else None,
                    data=request_body if payload_format == "form" else None,
                    headers=headers,
                ) as response:
                    text = await response.text()
                    safe_headers = {
                        key: value
                        for key, value in response.headers.items()
                        if key.lower() not in {"set-cookie", "authorization", "proxy-authenticate"}
                    }
                    logger.warning(
                        "3X-UI login response: url=%s status=%s "
                        "payload_format=%s content_type=%s body=%s "
                        "response_headers=%s",
                        url,
                        response.status,
                        payload_format,
                        response.headers.get("Content-Type", ""),
                        text[:500],
                        safe_headers,
                    )
                    if response.status == 404:
                        not_found = True
                        break
                    if response.status in (401, 403):
                        if response.status == 403:
                            forbidden = True
                            continue
                        raise XUIServiceError(
                            "Could not log in to 3X-UI: invalid XUI_USERNAME or XUI_PASSWORD "
                            "or an account authentication rule."
                        )
                    if response.status != 200:
                        raise XUIServiceError(
                            f"3X-UI login failed with HTTP {response.status}: {text[:200]}"
                        )

                    try:
                        data = json.loads(text)
                    except json.JSONDecodeError:
                        raise XUIServiceError(
                            "Could not log in to 3X-UI: the login path is invalid "
                            "(check XUI_ACCESS_URL)."
                        )

                    if not isinstance(data, dict):
                        raise XUIServiceError(
                            "Could not log in to 3X-UI: unexpected login response."
                        )
                    if data.get("success") is True:
                        self.panel_url = base_url
                        logger.info(
                            "3X-UI startup check: login succeeded "
                            "with XUI_USERNAME [success]"
                        )
                        return

                    panel_message = str(data.get("msg") or "").strip()

            if not_found and not panel_message:
                continue

            if forbidden:
                raise XUIServiceError(
                    "3X-UI login returned HTTP 403 Forbidden after CSRF setup "
                    "for both JSON and form payloads. The CSRF session token or "
                    "panel Host/domain validation is being rejected. Verify that "
                    "127.0.0.1:8443 is allowed locally and inspect "
                    "/var/log/x-ui.log or journalctl -u x-ui."
                )

            if panel_message:
                lower_message = panel_message.lower()
                if "2fa" in lower_message or "two factor" in lower_message:
                    raise XUIServiceError(
                        "3X-UI requires 2FA. Configure a login account without 2FA "
                        "for XUI_USERNAME."
                    )
                raise XUIServiceError(
                    f"Could not log in to 3X-UI: {panel_message}"
                )

            raise XUIServiceError(
                "Could not log in to 3X-UI: the panel returned success=false "
                "with no error message. Verify exact XUI_USERNAME and XUI_PASSWORD "
                "(including special characters), and that the account is not "
                "locked or protected by 2FA."
            )

        raise XUIServiceError(
            "Incorrect 3X-UI Access URL: login endpoint was not found "
            "at XUI_ACCESS_URL."
        )

    def _base_url_candidates(self) -> list[str]:
        return [self.panel_url.rstrip("/") + "/"]

    async def list_client_usage(self) -> list[dict]:
        now = time.monotonic()
        cached = self._clients_cache
        cached_at = self._clients_cache_at
        if (
            cached is not None
            and cached_at is not None
            and now - cached_at
            < self.clients_cache_ttl_seconds
        ):
            return list(cached)

        async with self._clients_cache_lock:
            now = time.monotonic()
            if (
                self._clients_cache is not None
                and self._clients_cache_at is not None
                and now - self._clients_cache_at
                < self.clients_cache_ttl_seconds
            ):
                return list(self._clients_cache)

            clients = await self._fetch_client_usage()
            self._clients_cache = clients
            self._clients_cache_at = time.monotonic()
            return list(clients)

    async def _fetch_client_usage(self) -> list[dict]:
        session = await self._get_session()
        url = self.panel_url + "panel/api/clients/list"
        async with session.get(
            url,
            headers=self._request_headers({
                "Accept": "application/json",
            }),
        ) as response:
            text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"Could not read 3X-UI clients, HTTP {response.status}: "
                    f"{text[:500]}"
                )
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid clients/list JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            raise XUIServiceError(
                f"Could not read 3X-UI clients: "
                f"{data.get('msg') if isinstance(data, dict) else 'unexpected response'}"
            )
        return data.get("obj") or []

    async def get_client_state(
        self,
        client_id: str,
        telegram_id: int,
        *,
        allow_fallback: bool = True,
    ) -> dict | None:
        clients = await self.list_client_usage()
        telegram_id_text = str(telegram_id)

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

        tg_id_matches: list[dict] = []
        seen: set[int] = set()
        for client in walk(clients):
            marker = id(client)
            if marker in seen:
                continue
            seen.add(marker)
            candidates = (
                client.get("id"),
                client.get("password"),
                client.get("email"),
                client.get("subId"),
                client.get("sub_id"),
            )
            if any(str(candidate or "") == client_id for candidate in candidates):
                return client
            email = str(client.get("email") or "").strip()
            if (
                str(client.get("tgId") or "") == telegram_id_text
                and self.is_bot_client_email(telegram_id, email)
            ):
                tg_id_matches.append(client)

        if allow_fallback and len(tg_id_matches) == 1:
            return tg_id_matches[0]
        return None

    async def wait_for_client_state(
        self,
        client_id: str,
        telegram_id: int,
        *,
        present: bool,
        attempts: int = 6,
        delay_seconds: float = 0.25,
    ) -> bool:
        for attempt in range(attempts):
            await self.invalidate_clients_cache()
            client = await self.get_client_state(
                client_id,
                telegram_id,
                allow_fallback=False,
            )
            if (client is not None) == present:
                return True
            if attempt + 1 < attempts:
                await asyncio.sleep(delay_seconds)
        return False

    async def get_client_links(self, email: str) -> list[str]:
        session = await self._get_session()
        await self._discover_base_path(session)
        if not self.api_token:
            await self._login(session)

        encoded_email = quote(email, safe="")
        url = self.panel_url + f"panel/api/clients/links/{encoded_email}"
        async with session.get(
            url,
            headers=self._request_headers({
                "Accept": "application/json",
            }),
        ) as response:
            response_text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"Could not read 3X-UI client links, HTTP "
                    f"{response.status}: {response_text[:500]}"
                )
            try:
                data = json.loads(response_text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid client links JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            raise XUIServiceError(
                f"Could not read 3X-UI client links: "
                f"{data.get('msg') if isinstance(data, dict) else 'unexpected response'}"
            )
        links = data.get("obj")
        if not isinstance(links, list):
            return []
        return [
            str(link).strip()
            for link in links
            if isinstance(link, str)
            and link.strip().startswith(
                ("vless://", "vmess://", "trojan://", "ss://",
                 "hysteria://", "hy2://", "mtproto://")
            )
        ]

    async def list_client_groups(self) -> list[dict]:
        session = await self._get_session()
        await self._discover_base_path(session)
        if not self.api_token:
            await self._login(session)

        url = self.panel_url + "panel/api/clients/groups"
        async with session.get(
            url,
            headers=self._request_headers({
                "Accept": "application/json",
            }),
        ) as response:
            text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"Could not read 3X-UI client groups, HTTP "
                    f"{response.status}: {text[:500]}"
                )
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid client groups JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            raise XUIServiceError(
                f"Could not read 3X-UI client groups: "
                f"{data.get('msg') if isinstance(data, dict) else 'unexpected response'}"
            )
        return data.get("obj") or []

    async def list_inbounds(self) -> list[dict]:
        session = await self._get_session()
        await self._discover_base_path(session)
        if not self.api_token:
            await self._login(session)

        url = self.panel_url + "panel/api/inbounds/list"
        async with session.get(
            url,
            headers=self._request_headers({
                "Accept": "application/json",
            }),
        ) as response:
            text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"Could not read 3X-UI inbounds, HTTP {response.status}: "
                    f"{text[:500]}"
                )
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid inbounds/list JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            raise XUIServiceError(
                f"Could not read 3X-UI inbounds: "
                f"{data.get('msg') if isinstance(data, dict) else 'unexpected response'}"
            )
        return data.get("obj") or []

    async def delete_clients_for_telegram(
        self,
        telegram_id: int,
        *,
        keep_client_id: str | None = None,
    ) -> int:
        clients = await self.list_client_usage()
        deleted = 0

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

        seen_emails: set[str] = set()
        for client in walk(clients):
            if str(client.get("tgId") or "") != str(telegram_id):
                continue
            email = str(client.get("email") or "").strip()
            if not email or not self.is_bot_client_email(telegram_id, email):
                continue
            candidates = (
                client.get("id"),
                client.get("password"),
                client.get("email"),
                client.get("subId"),
                client.get("sub_id"),
            )
            if keep_client_id and any(
                str(candidate or "") == keep_client_id
                for candidate in candidates
            ):
                continue
            if email in seen_emails:
                continue
            seen_emails.add(email)
            await self.delete_client(email, invalidate_cache=False)
            deleted += 1

        if deleted:
            await self.invalidate_clients_cache()
        return deleted

    async def delete_client(
        self,
        email: str,
        *,
        invalidate_cache: bool = True,
    ) -> None:
        encoded_email = quote(email, safe="")
        session = await self._get_session()
        url = self.panel_url + f"panel/api/clients/del/{encoded_email}"
        async with session.post(
            url,
            headers=self._request_headers({
                "Accept": "application/json",
                "Content-Type": "application/json",
            }),
        ) as response:
            text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"Could not delete 3X-UI client, HTTP {response.status}: "
                    f"{text[:500]}"
                )
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid clients/del JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            raise XUIServiceError(
                f"Could not delete 3X-UI client: "
                f"{data.get('msg') if isinstance(data, dict) else 'unexpected response'}"
            )
        if invalidate_cache:
            await self._invalidate_clients_cache()

    async def extend_client(
        self,
        inbound_id: int,
        client_id: str,
        expiry_time_ms: int,
        comment: str,
    ) -> None:
        session = await self._get_session()
        await self._discover_base_path(session)
        if not self.api_token:
            await self._login(session)

        inbound = await self._get_inbound(session)
        raw_settings = inbound.get("settings", "{}")
        try:
            inbound_settings = (
                json.loads(raw_settings)
                if isinstance(raw_settings, str)
                else raw_settings or {}
            )
        except json.JSONDecodeError as exc:
            raise XUIServiceError(
                "Could not decode 3X-UI inbound settings"
            ) from exc
        if not isinstance(inbound_settings, dict):
            raise XUIServiceError(
                "3X-UI returned invalid inbound settings"
            )

        clients = inbound_settings.get("clients", [])
        client = next(
            (
                item
                for item in clients
                if str(item.get("id") or item.get("password") or "") == client_id
                or str(item.get("email") or "") == client_id
            ),
            None,
        )
        if client is None:
            client = await self.get_client_state(client_id, 0)
        if client is None:
            raise XUIServiceError("The 3X-UI client was not found")

        email = str(client.get("email") or "").strip()
        if not email:
            raise XUIServiceError("The 3X-UI client has no email")

        encoded_email = quote(email, safe="")
        url = self.panel_url + f"panel/api/clients/update/{encoded_email}"
        async with session.post(
            url,
            json={
                "email": email,
                "enable": True,
                "expiryTime": expiry_time_ms,
                "comment": comment,
            },
            headers=self._request_headers({
                "Accept": "application/json",
                "Content-Type": "application/json",
            }),
        ) as response:
            response_text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"Could not extend 3X-UI client, HTTP "
                    f"{response.status}: {response_text[:500]}"
                )
            try:
                data = json.loads(response_text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid updateClient JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            raise XUIServiceError(
                f"Could not extend 3X-UI client: "
                f"{data.get('msg') if isinstance(data, dict) else 'unexpected response'}"
            )
        await self._invalidate_clients_cache()

    async def set_client_enabled(
        self,
        client: dict,
        *,
        enabled: bool,
    ) -> None:
        email = str(client.get("email") or "").strip()
        if not email:
            raise XUIServiceError("The 3X-UI client has no email")

        updated_client = dict(client)
        updated_client["enable"] = enabled
        session = await self._get_session()
        await self._discover_base_path(session)
        if not self.api_token:
            await self._login(session)

        encoded_email = quote(email, safe="")
        url = self.panel_url + f"panel/api/clients/update/{encoded_email}"
        async with session.post(
            url,
            json=updated_client,
            headers=self._request_headers({
                "Accept": "application/json",
                "Content-Type": "application/json",
            }),
        ) as response:
            response_text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"Could not update 3X-UI client, HTTP "
                    f"{response.status}: {response_text[:500]}"
                )
            try:
                data = json.loads(response_text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid updateClient JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            raise XUIServiceError(
                f"Could not update 3X-UI client: "
                f"{data.get('msg') if isinstance(data, dict) else 'unexpected response'}"
            )
        await self._invalidate_clients_cache()

    async def _get_inbound(self, session: aiohttp.ClientSession) -> dict:
        data = None
        last_status = None
        for base_url in self._base_url_candidates():
            url = base_url + "panel/api/inbounds/list"
            async with session.get(
                url,
                headers=self._request_headers({
                    "Accept": "application/json, text/plain, */*",
                    "X-Requested-With": "XMLHttpRequest",
                }),
            ) as response:
                text = await response.text()
                last_status = response.status
                if response.status == 404:
                    continue
                if response.status != 200:
                    raise XUIServiceError(
                        f"Could not read 3X-UI inbounds, HTTP {response.status}: {text[:200]}"
                    )

                try:
                    data = json.loads(text)
                except json.JSONDecodeError as exc:
                    raise XUIServiceError("3X-UI returned invalid inbound JSON") from exc
                self.panel_url = base_url
                break

        if data is None:
            raise XUIServiceError(
                f"Could not find 3X-UI inbound API (HTTP {last_status})"
            )

        if not data.get("success"):
            raise XUIServiceError(
                f"Could not read 3X-UI inbounds: {data.get('msg', 'unknown error')}"
            )

        inbounds = data.get("obj") or []
        if not inbounds:
            raise XUIServiceError("No inbounds found in 3X-UI")

        if self.inbound_id is not None:
            inbound = next(
                (item for item in inbounds if int(item["id"]) == self.inbound_id),
                None,
            )
            if inbound is None:
                raise XUIServiceError(
                    f"Inbound ID {self.inbound_id} was not found in 3X-UI"
                )
            return inbound

        enabled = [item for item in inbounds if item.get("enable", True)]
        if len(enabled) == 1:
            return enabled[0]
        if enabled:
            for item in enabled:
                if item.get("protocol") in {"vless", "vmess", "trojan"}:
                    return item
        raise XUIServiceError(
            "Multiple enabled inbounds found. Set XUI_INBOUND_ID in the environment"
        )

    async def _add_client(
        self,
        session: aiohttp.ClientSession,
        inbound: dict,
        client_id: str,
        email: str,
        telegram_id: int,
        expiry_time_ms: int,
        comment: str,
        total_gb: int = 0,
        used_up: int = 0,
        used_down: int = 0,
    ) -> None:
        protocol = inbound.get("protocol", "").lower()
        if protocol == "vless":
            client = {
                "id": client_id,
                "email": email,
                "limitIp": self.limit_hwid or 0,
                "totalGB": max(int(total_gb or 0), 0),
                "up": max(int(used_up or 0), 0),
                "down": max(int(used_down or 0), 0),
                "enable": True,
                "flow": "xtls-rprx-vision",
                "tgId": telegram_id,
                "expiryTime": expiry_time_ms,
                "subId": email,
                "comment": comment,
            }
        elif protocol == "vmess":
            client = {
                "id": client_id,
                "email": email,
                "limitIp": self.limit_hwid or 0,
                "totalGB": max(int(total_gb or 0), 0),
                "up": max(int(used_up or 0), 0),
                "down": max(int(used_down or 0), 0),
                "enable": True,
                "tgId": telegram_id,
                "expiryTime": expiry_time_ms,
                "subId": email,
                "comment": comment,
            }
        elif protocol == "trojan":
            client = {
                "password": client_id,
                "email": email,
                "limitIp": self.limit_hwid or 0,
                "totalGB": max(int(total_gb or 0), 0),
                "up": max(int(used_up or 0), 0),
                "down": max(int(used_down or 0), 0),
                "enable": True,
                "tgId": telegram_id,
                "expiryTime": expiry_time_ms,
                "subId": email,
                "comment": comment,
            }
        else:
            raise XUIServiceError(
                f"Unsupported 3X-UI inbound protocol: {protocol or 'unknown'}"
            )

        url = self.panel_url + "panel/api/clients/add"
        async with session.post(
            url,
            json={
                "client": client,
                "inboundIds": [int(inbound["id"])],
            },
            headers=self._request_headers({
                "Accept": "application/json, text/plain, */*",
                "X-Requested-With": "XMLHttpRequest",
                "Content-Type": "application/json",
            }),
        ) as response:
            text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"Could not add 3X-UI client, HTTP {response.status}: "
                    f"{text[:500]}"
                )
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid /panel/api/clients/add JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            message = data.get("msg") if isinstance(data, dict) else ""
            raise XUIServiceError(
                f"Could not add 3X-UI client: {message or 'success=false'}"
            )

        logger.info(
            "3X-UI client created: inbound_id=%s email=%s [success]",
            inbound["id"],
            email,
        )

    async def _add_client_to_group(
        self,
        session: aiohttp.ClientSession,
        emails: list[str],
        group_name: str,
    ) -> None:
        url = self.panel_url + "panel/api/clients/groups/bulkAdd"
        async with session.post(
            url,
            json={
                "emails": emails,
                "group": group_name,
            },
            headers=self._request_headers({
                "Accept": "application/json, text/plain, */*",
                "X-Requested-With": "XMLHttpRequest",
                "Content-Type": "application/json",
            }),
        ) as response:
            text = await response.text()
            if response.status != 200:
                raise XUIServiceError(
                    f"Could not add 3X-UI client to group, HTTP "
                    f"{response.status}: {text[:500]}"
                )
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise XUIServiceError(
                    "3X-UI returned invalid client-group JSON"
                ) from exc

        if not isinstance(data, dict) or data.get("success") is not True:
            message = data.get("msg") if isinstance(data, dict) else ""
            raise XUIServiceError(
                f"Could not add 3X-UI client to group: "
                f"{message or 'success=false'}"
            )

        logger.info(
            "3X-UI client added to group: emails=%s group=%s [success]",
            emails,
            group_name,
        )

    def _get_stream_settings(self, inbound: dict) -> dict:
        stream = inbound.get("streamSettings")
        if isinstance(stream, str):
            try:
                return json.loads(stream)
            except json.JSONDecodeError:
                return {}
        return stream or {}

    def _detect_public_host(self, inbound: dict, stream: dict, security: str) -> str:
        if stream.get("network") == "ws":
            ws = stream.get("wsSettings") or {}
            host = ws.get("host")
            if host:
                return str(host).strip()

        if security in {"tls", "reality"}:
            tls_name = "tlsSettings" if security == "tls" else "realitySettings"
            tls = stream.get(tls_name) or {}
            nested = tls.get("settings") or {}
            server_names = (
                tls.get("serverName")
                or tls.get("serverNames")
                or nested.get("serverName")
                or nested.get("serverNames")
                or []
            )
            if isinstance(server_names, list) and server_names:
                return str(server_names[0]).strip()
            if isinstance(server_names, str) and server_names.strip():
                return server_names.strip()

        listen = str(inbound.get("listen") or "").strip()
        if listen and listen not in {"", "0.0.0.0", "::", "[::]"}:
            return listen

        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route_socket:
                route_socket.connect(("8.8.8.8", 80))
                return route_socket.getsockname()[0]
        except OSError as exc:
            raise XUIServiceError(
                "Could not detect the server address for the VPN configuration"
            ) from exc

    def _build_uri(
        self,
        inbound: dict,
        client_id: str,
        email: str,
        first_name: str | None,
    ) -> str:
        protocol = inbound.get("protocol", "").lower()
        port = int(inbound["port"])
        stream = self._get_stream_settings(inbound)
        network = stream.get("network") or "tcp"
        security = stream.get("security") or "none"
        public_host = self._detect_public_host(inbound, stream, security)
        name = f"{email}-{first_name or 'user'}"

        params: dict[str, str] = {
            "type": network,
            "security": security,
        }

        if network == "ws":
            ws = stream.get("wsSettings") or {}
            params["path"] = ws.get("path") or "/"
            params["host"] = ws.get("host") or public_host
        elif network == "grpc":
            grpc = stream.get("grpcSettings") or {}
            params["serviceName"] = grpc.get("serviceName") or ""
        elif network == "xhttp":
            xhttp = stream.get("xhttpSettings") or {}
            params["path"] = xhttp.get("path") or "/"

        if security == "tls":
            tls = stream.get("tlsSettings") or {}
            server_names = tls.get("serverName") or tls.get("serverNames") or []
            if isinstance(server_names, list):
                params["sni"] = server_names[0] if server_names else public_host
            else:
                params["sni"] = server_names
            params["fp"] = tls.get("settings", {}).get("fingerprint") or ""
        elif security == "reality":
            reality = stream.get("realitySettings") or {}
            settings = reality.get("settings") or {}
            server_names = reality.get("serverNames") or settings.get("serverNames") or []
            if isinstance(server_names, list):
                params["sni"] = server_names[0] if server_names else public_host
            else:
                params["sni"] = server_names
            params["pbk"] = settings.get("publicKey") or reality.get("publicKey") or ""
            params["sid"] = (
                settings.get("shortId")
                or reality.get("shortId")
                or reality.get("shortIds", [""])[0]
                or ""
            )
            params["fp"] = settings.get("fingerprint") or reality.get("fingerprint") or "chrome"

        query = urlencode({key: value for key, value in params.items() if value != ""})

        if protocol == "vless":
            return (
                f"vless://{client_id}@{public_host}:{port}"
                f"?encryption=none&{query}#"
                f"{quote(name)}"
            )
        if protocol == "trojan":
            return (
                f"trojan://{client_id}@{public_host}:{port}"
                f"?{query}#{quote(name)}"
            )
        if protocol == "vmess":
            inbound_settings = (
                json.loads(inbound["settings"])
                if isinstance(inbound.get("settings"), str)
                else inbound.get("settings") or {}
            )
            vmess_security = (
                (inbound_settings.get("clients") or [{}])[-1].get("security")
                or "auto"
            )
            config = {
                "v": "2",
                "ps": name,
                "add": public_host,
                "port": str(port),
                "id": client_id,
                "aid": "0",
                "scy": vmess_security,
                "net": network,
                "type": "none",
                "host": params.get("host", ""),
                "path": params.get("path", ""),
                "tls": "tls" if security == "tls" else "",
                "sni": params.get("sni", ""),
            }
            encoded = base64.urlsafe_b64encode(
                json.dumps(config, separators=(",", ":")).encode()
            ).decode().rstrip("=")
            return f"vmess://{encoded}"

        raise XUIServiceError(
            f"Unsupported 3X-UI inbound protocol: {protocol or 'unknown'}"
        )
