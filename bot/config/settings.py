from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings
from functools import cached_property
from urllib.parse import urlparse


class Settings(BaseSettings):
    bot_token: str
    bot_admin_id: int | None = None
    bot_moderator_ids_raw: str = Field(default="", alias="BOT_MODERATOR_IDS")
    app_env: str = "production"
    app_debug: bool = False
    db_path: str = "storage/db/bot.sqlite3"
    vpn_duration_days: int = 7
    donation_1: int = Field(default=10, alias="DONATION_1")
    donation_2: int = Field(default=100, alias="DONATION_2")
    donation_3: int = Field(default=500, alias="DONATION_3")
    donation_4: int = Field(default=1000, alias="DONATION_4")
    xui_expand_1: int = Field(default=1, alias="XUI_EXPAND_1")
    xui_expand_2: int = Field(default=24, alias="XUI_EXPAND_2")
    xui_expand_3: int = Field(default=168, alias="XUI_EXPAND_3")
    xui_expand_4: int = Field(default=720, alias="XUI_EXPAND_4")
    xui_access_url: str
    xui_api_token: str | None = None
    xui_username: str | None = None
    xui_password: str | None = Field(
        default=None,
        validation_alias="XUI_PASSWORD",
    )
    xui_inbound_id: int | None = None
    xui_free_group: str = ""
    xui_paid_group: str = ""
    xui_vip_group: str = ""
    xui_verify_ssl: bool = False
    xui_limit_hwid: int | None = None
    client_limit_interval_seconds: int = Field(
        default=300,
        alias="CLIENT_LIMIT_INTERVAL_SECONDS",
    )
    xui_clients_cache_ttl_seconds: float = Field(
        default=20.0,
        alias="XUI_CLIENTS_CACHE_TTL_SECONDS",
    )
    telegram_log_enabled: bool = Field(
        default=False,
        alias="TELEGRAM_LOG_ENABLED",
    )
    telegram_log_admin_id: int | None = Field(
        default=None,
        alias="TELEGRAM_LOG_ADMIN_ID",
    )
    telegram_log_level: str = Field(
        default="ERROR",
        alias="TELEGRAM_LOG_LEVEL",
    )
    telegram_log_queue_max: int = Field(
        default=50,
        alias="TELEGRAM_LOG_QUEUE_MAX",
    )
    telegram_log_dedupe_seconds: int = Field(
        default=300,
        alias="TELEGRAM_LOG_DEDUPE_SECONDS",
    )
    telegram_log_max_length: int = Field(
        default=3900,
        alias="TELEGRAM_LOG_MAX_LENGTH",
    )
    telegram_log_send_interval_seconds: float = Field(
        default=1.0,
        alias="TELEGRAM_LOG_SEND_INTERVAL_SECONDS",
    )
    vpn_response_format: str = Field(
        default="qr",
        alias="VPN_RESPONSE_FORMAT",
    )

    @model_validator(mode="before")
    @classmethod
    def validate_startup_environment(cls, values):
        env_names = {
            "bot_token": "BOT_TOKEN",
            "xui_access_url": "XUI_ACCESS_URL",
        }
        invalid = []
        for field_name, env_name in env_names.items():
            value = values.get(field_name)
            normalized = "" if value is None else str(value).strip().lower()
            if (
                normalized == ""
                or normalized.startswith("replace_with")
                or normalized.startswith("your_")
                or normalized.startswith("change_me")
            ):
                invalid.append(env_name)
        if invalid:
            raise ValueError(
                "Missing or unconfigured required environment variables: "
                + ", ".join(invalid)
            )
        token = values.get("xui_api_token")
        username = values.get("xui_username")
        password = (
            values.get("XUI_PASSWORD")
            or values.get("xui_password")
        )

        def _configured(value):
            if value is None:
                return False
            normalized = str(value).strip().lower()
            return bool(normalized) and not (
                normalized.startswith("replace_with")
                or normalized.startswith("your_")
                or normalized.startswith("change_me")
            )

        if not _configured(token) and not (
            _configured(username) and _configured(password)
        ):
            raise ValueError(
                "Configure XUI_API_TOKEN or both XUI_USERNAME and XUI_PASSWORD"
            )
        return values

    @field_validator("bot_admin_id", mode="before")
    @classmethod
    def empty_admin_id(cls, value):
        if value in ("", None):
            return None
        return value

    @field_validator("bot_moderator_ids_raw", mode="before")
    @classmethod
    def validate_moderator_ids_raw(cls, value):
        if value in ("", None):
            return ""
        normalized = str(value).replace(";", ",").replace(" ", ",")
        for item in normalized.split(","):
            item = item.strip()
            if item:
                try:
                    int(item)
                except ValueError as exc:
                    raise ValueError(
                        "BOT_MODERATOR_IDS must contain Telegram ID integers separated by commas"
                    ) from exc
        return normalized

    @property
    def bot_moderator_ids(self) -> list[int]:
        if not self.bot_moderator_ids_raw:
            return []
        values = (
            self.bot_moderator_ids_raw
            .replace(";", ",")
            .replace(" ", ",")
            .split(",")
        )
        ids = []
        for item in values:
            item = item.strip()
            if item:
                try:
                    ids.append(int(item))
                except ValueError:
                    raise ValueError(
                        "BOT_MODERATOR_IDS must contain Telegram ID integers separated by commas"
                    )
        return ids

    @field_validator("vpn_duration_days", mode="before")
    @classmethod
    def validate_vpn_duration_days(cls, value):
        try:
            days = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("VPN_DURATION_DAYS must be an integer") from exc
        if days < 1:
            raise ValueError("VPN_DURATION_DAYS must be at least 1")
        return days

    @field_validator("client_limit_interval_seconds", mode="before")
    @classmethod
    def validate_client_limit_interval_seconds(cls, value):
        try:
            seconds = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "CLIENT_LIMIT_INTERVAL_SECONDS must be an integer"
            ) from exc
        if seconds < 30:
            raise ValueError(
                "CLIENT_LIMIT_INTERVAL_SECONDS must be at least 30 seconds"
            )
        return seconds

    @field_validator("xui_clients_cache_ttl_seconds", mode="before")
    @classmethod
    def validate_xui_clients_cache_ttl_seconds(cls, value):
        try:
            ttl = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "XUI_CLIENTS_CACHE_TTL_SECONDS must be a number"
            ) from exc
        if ttl < 0 or ttl > 300:
            raise ValueError(
                "XUI_CLIENTS_CACHE_TTL_SECONDS must be between 0 and 300"
            )
        return ttl

    @field_validator("telegram_log_admin_id", mode="before")
    @classmethod
    def empty_telegram_log_admin_id(cls, value):
        if value in ("", None):
            return None
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "TELEGRAM_LOG_ADMIN_ID must be an integer"
            ) from exc

    @field_validator("telegram_log_level", mode="before")
    @classmethod
    def validate_telegram_log_level(cls, value):
        level = str(value or "ERROR").strip().upper()
        if level not in ("WARNING", "ERROR", "CRITICAL"):
            raise ValueError(
                "TELEGRAM_LOG_LEVEL must be WARNING, ERROR, or CRITICAL"
            )
        return level

    @field_validator("telegram_log_queue_max", mode="before")
    @classmethod
    def validate_telegram_log_queue_max(cls, value):
        try:
            size = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "TELEGRAM_LOG_QUEUE_MAX must be an integer"
            ) from exc
        if size < 1 or size > 1000:
            raise ValueError(
                "TELEGRAM_LOG_QUEUE_MAX must be between 1 and 1000"
            )
        return size

    @field_validator("telegram_log_dedupe_seconds", mode="before")
    @classmethod
    def validate_telegram_log_dedupe_seconds(cls, value):
        try:
            seconds = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "TELEGRAM_LOG_DEDUPE_SECONDS must be an integer"
            ) from exc
        if seconds < 0 or seconds > 3600:
            raise ValueError(
                "TELEGRAM_LOG_DEDUPE_SECONDS must be between 0 and 3600"
            )
        return seconds

    @field_validator("telegram_log_max_length", mode="before")
    @classmethod
    def validate_telegram_log_max_length(cls, value):
        try:
            length = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "TELEGRAM_LOG_MAX_LENGTH must be an integer"
            ) from exc
        if length < 400 or length > 3900:
            raise ValueError(
                "TELEGRAM_LOG_MAX_LENGTH must be between 400 and 3900"
            )
        return length

    @field_validator("telegram_log_send_interval_seconds", mode="before")
    @classmethod
    def validate_telegram_log_send_interval_seconds(cls, value):
        try:
            seconds = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "TELEGRAM_LOG_SEND_INTERVAL_SECONDS must be a number"
            ) from exc
        if seconds < 0.1 or seconds > 60:
            raise ValueError(
                "TELEGRAM_LOG_SEND_INTERVAL_SECONDS must be between 0.1 and 60"
            )
        return seconds

    @field_validator("vpn_response_format", mode="before")
    @classmethod
    def validate_vpn_response_format(cls, value):
        normalized = str(value or "qr").strip().lower()
        if normalized not in ("qr", "link", "both"):
            raise ValueError(
                "VPN_RESPONSE_FORMAT must be one of: qr, link, both"
            )
        return normalized

    @field_validator(
        "donation_1",
        "donation_2",
        "donation_3",
        "donation_4",
        mode="before",
    )
    @classmethod
    def validate_donation_amount(cls, value):
        try:
            amount = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Donation amount variables must contain positive integers"
            ) from exc
        if amount < 1:
            raise ValueError(
                "Donation amount variables must contain positive integers"
            )
        return amount

    @field_validator(
        "xui_expand_1",
        "xui_expand_2",
        "xui_expand_3",
        "xui_expand_4",
        mode="before",
    )
    @classmethod
    def validate_xui_expand(cls, value):
        try:
            hours = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "XUI_EXPAND variables must contain positive integers"
            ) from exc
        if hours < 1:
            raise ValueError(
                "XUI_EXPAND variables must contain positive integers"
            )
        return hours

    @property
    def donation_amounts(self) -> tuple[int, ...]:
        values = (
            self.donation_1,
            self.donation_2,
            self.donation_3,
            self.donation_4,
        )
        return tuple(dict.fromkeys(values))

    @property
    def xui_expand_hours(self) -> tuple[int, ...]:
        values = (
            self.xui_expand_1,
            self.xui_expand_2,
            self.xui_expand_3,
            self.xui_expand_4,
        )
        return tuple(dict.fromkeys(values))

    @property
    def xui_panel_url(self) -> str:
        parsed = urlparse(self.xui_access_url)
        base_path = parsed.path.strip().strip("/")
        scheme = parsed.scheme.lower()
        port = parsed.port or (443 if scheme == "https" else 80)
        host = parsed.hostname or "127.0.0.1"
        if not self.xui_verify_ssl:
            host = "127.0.0.1"
        return f"{scheme}://{host}:{port}/{base_path}/"

    @cached_property
    def xui_panel_host_header(self) -> str:
        parsed = urlparse(self.xui_access_url)
        port = parsed.port
        if port and port not in (80, 443):
            return f"{parsed.hostname}:{port}"
        return parsed.hostname or "127.0.0.1"

    @field_validator("xui_access_url")
    @classmethod
    def validate_access_url(cls, value: str) -> str:
        parsed = urlparse(value.strip())
        if parsed.scheme not in {"http", "https"}:
            raise ValueError("XUI_ACCESS_URL must start with http:// or https://")
        if not parsed.hostname:
            raise ValueError("XUI_ACCESS_URL must contain a panel host")
        if not parsed.path or parsed.path == "/":
            raise ValueError("XUI_ACCESS_URL must include the 3X-UI Web Base Path")
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError("XUI_ACCESS_URL contains an invalid port") from exc
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("XUI_ACCESS_URL contains an invalid port")
        return value.strip()

    @field_validator("xui_inbound_id", mode="before")
    @classmethod
    def empty_inbound_id(cls, value):
        if value in ("", None):
            return None
        return value

    @field_validator("xui_free_group", "xui_paid_group", "xui_vip_group", mode="before")
    @classmethod
    def normalize_client_group(cls, value):
        if value is None:
            return ""
        return str(value).strip()

    @field_validator("xui_limit_hwid", mode="before")
    @classmethod
    def validate_limit_hwid(cls, value):
        if value in ("", None):
            return None
        try:
            limit = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("XUI_LIMIT_HWID must be an integer or be left empty") from exc
        if limit < 1:
            raise ValueError("XUI_LIMIT_HWID must be at least 1")
        return limit

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"

try:
    settings = Settings()
except ValidationError as exc:
    details = []
    for error in exc.errors(include_url=False):
        field = ".".join(str(part) for part in error["loc"])
        details.append(f"{field}: {error['msg']}")
    raise SystemExit(
        "Configuration error:\n- " + "\n- ".join(details)
    ) from exc
