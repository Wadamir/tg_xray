import sqlite3

from bot.db.db import Database
from bot.config.settings import settings


def _clean_user_text(value: str | None) -> str | None:
    if value is None:
        return None
    return "".join(
        char
        for char in value
        if char in "\n\r\t" or ord(char) >= 32
    ).strip()


class UserRepository:
    def __init__(self, database: Database):
        self.database = database

    def ensure_user_exists(
        self,
        telegram_id: int,
        first_name: str | None,
        last_name: str | None,
        username: str | None,
        language_code: str | None,
        registered_at: str,
    ) -> dict:
        existing = self.get(telegram_id)
        if existing is not None:
            return existing

        code = (language_code or "").lower()
        if code.startswith("ru"):
            language = "ru"
        elif code.startswith("ba"):
            language = "ba"
        else:
            language = "en"

        return self.save(
            telegram_id=telegram_id,
            first_name=first_name,
            last_name=last_name,
            username=username,
            registered_at=registered_at,
            language=language,
        )

    def save(
        self,
        telegram_id: int,
        first_name: str | None,
        last_name: str | None,
        username: str | None,
        registered_at: str,
        language: str,
    ) -> dict:
        with self.database._connect() as connection:
            connection.execute(
                """
                INSERT INTO users (
                    telegram_id, first_name, last_name, username, registered_at, language
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(telegram_id) DO UPDATE SET
                    first_name = excluded.first_name,
                    last_name = excluded.last_name,
                    username = excluded.username,
                    language = excluded.language
                """,
                (
                    telegram_id,
                    first_name,
                    last_name,
                    username,
                    registered_at,
                    language,
                ),
            )
            row = connection.execute(
                "SELECT * FROM users WHERE telegram_id = ?",
                (telegram_id,),
            ).fetchone()
        return dict(row)

    def get(self, telegram_id: int) -> dict | None:
        with self.database._connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE telegram_id = ?",
                (telegram_id,),
            ).fetchone()
        return dict(row) if row else None

    def set_active_role(self, telegram_id: int, role: str) -> None:
        with self.database._connect() as connection:
            connection.execute(
                "UPDATE users SET active_role = ? WHERE telegram_id = ?",
                (role, telegram_id),
            )

    def save_vpn_registration(
        self,
        telegram_id: int,
        xui_inbound_id: int,
        xui_client_id: str,
        qr_payload: str,
        qr_image_path: str,
        issued_at: str,
        expires_at: str,
    ) -> dict:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO vpn_registrations (
                    telegram_id,
                    xui_inbound_id,
                    xui_client_id,
                    qr_payload,
                    qr_image_path,
                    issued_at,
                    expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_id,
                    xui_inbound_id,
                    xui_client_id,
                    qr_payload,
                    qr_image_path,
                    issued_at,
                    expires_at,
                ),
            )
            row = connection.execute(
                "SELECT * FROM vpn_registrations WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        return dict(row)

    def replace_vpn_registration(
        self,
        old_registration_id: int,
        telegram_id: int,
        xui_inbound_id: int,
        xui_client_id: str,
        qr_payload: str,
        qr_image_path: str,
        issued_at: str,
        expires_at: str,
    ) -> dict:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO vpn_registrations (
                    telegram_id,
                    xui_inbound_id,
                    xui_client_id,
                    qr_payload,
                    qr_image_path,
                    issued_at,
                    expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_id,
                    xui_inbound_id,
                    xui_client_id,
                    qr_payload,
                    qr_image_path,
                    issued_at,
                    expires_at,
                ),
            )
            new_registration_id = cursor.lastrowid
            old_update = connection.execute(
                """
                UPDATE vpn_registrations
                SET deleted_from_xui = 1
                WHERE id = ?
                """,
                (old_registration_id,),
            )
            if old_update.rowcount != 1:
                raise sqlite3.IntegrityError(
                    "Old VPN registration could not be marked deleted"
                )
            row = connection.execute(
                "SELECT * FROM vpn_registrations WHERE id = ?",
                (new_registration_id,),
            ).fetchone()
        return dict(row)

    def replace_vpn_registration_and_approve_reissue(
        self,
        reissue_request_id: int,
        handled_by: int,
        handled_at: str,
        old_registration_id: int,
        telegram_id: int,
        xui_inbound_id: int,
        xui_client_id: str,
        qr_payload: str,
        qr_image_path: str,
        issued_at: str,
        expires_at: str,
    ) -> dict:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO vpn_registrations (
                    telegram_id,
                    xui_inbound_id,
                    xui_client_id,
                    qr_payload,
                    qr_image_path,
                    issued_at,
                    expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_id,
                    xui_inbound_id,
                    xui_client_id,
                    qr_payload,
                    qr_image_path,
                    issued_at,
                    expires_at,
                ),
            )
            new_registration_id = cursor.lastrowid

            old_update = connection.execute(
                """
                UPDATE vpn_registrations
                SET deleted_from_xui = 1
                WHERE id = ?
                """,
                (old_registration_id,),
            )
            if old_update.rowcount != 1:
                raise sqlite3.IntegrityError(
                    "Old VPN registration could not be marked deleted"
                )

            request_update = connection.execute(
                """
                UPDATE vpn_reissue_requests
                SET status = 'approved',
                    handled_at = ?,
                    handled_by = ?
                WHERE id = ? AND status = 'processing'
                """,
                (
                    handled_at,
                    handled_by,
                    reissue_request_id,
                ),
            )
            if request_update.rowcount != 1:
                raise sqlite3.IntegrityError(
                    "Reissue request could not be marked approved"
                )

            row = connection.execute(
                "SELECT * FROM vpn_registrations WHERE id = ?",
                (new_registration_id,),
            ).fetchone()
        return dict(row)

    def record_visit(
        self,
        telegram_id: int,
        first_name: str | None,
        last_name: str | None,
        username: str | None,
        visited_at: str,
    ) -> None:
        with self.database._connect() as connection:
            connection.execute(
                """
                INSERT INTO user_visits (
                    telegram_id,
                    first_name,
                    last_name,
                    username,
                    visited_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (telegram_id, first_name, last_name, username, visited_at),
            )

    def save_support_message(
        self,
        telegram_id: int,
        first_name: str | None,
        last_name: str | None,
        username: str | None,
        message: str,
        created_at: str,
    ) -> dict:
        if not isinstance(telegram_id, int) or telegram_id <= 0:
            raise ValueError("Invalid Telegram user ID")
        cleaned = _clean_user_text(message)
        if not cleaned or len(cleaned) > 4000:
            raise ValueError("Support message must contain 1 to 4000 characters")
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO support_messages (
                    telegram_id, first_name, last_name, username, message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_id,
                    _clean_user_text(first_name),
                    _clean_user_text(last_name),
                    _clean_user_text(username),
                    cleaned,
                    created_at,
                ),
            )
            row = connection.execute(
                "SELECT * FROM support_messages WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        return dict(row)

    def save_donation(
        self,
        telegram_id: int,
        stars: int,
        telegram_payment_charge_id: str,
        provider_payment_charge_id: str,
        currency: str,
        total_amount: int,
        invoice_payload: str,
        created_at: str,
    ) -> dict | None:
        if not isinstance(telegram_id, int) or telegram_id <= 0:
            raise ValueError("Invalid Telegram user ID")
        if stars not in settings.donation_amounts:
            raise ValueError("Invalid donation amount")
        charge_id = _clean_user_text(telegram_payment_charge_id)
        if not charge_id or len(charge_id) > 255:
            raise ValueError("Invalid Telegram payment charge ID")
        payload = _clean_user_text(invoice_payload)
        if not payload or len(payload) > 255:
            raise ValueError("Invalid invoice payload")
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO donations (
                    telegram_id,
                    stars,
                    telegram_payment_charge_id,
                    provider_payment_charge_id,
                    currency,
                    total_amount,
                    invoice_payload,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_id,
                    stars,
                    charge_id,
                    provider_payment_charge_id or "",
                    currency,
                    total_amount,
                    payload,
                    created_at,
                ),
            )
            if cursor.rowcount == 0:
                row = connection.execute(
                    """
                    SELECT * FROM donations
                    WHERE telegram_payment_charge_id = ?
                    """,
                    (charge_id,),
                ).fetchone()
                return dict(row) if row else None
            row = connection.execute(
                "SELECT * FROM donations WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        return dict(row)

    def latest_vpn_registration(self, telegram_id: int) -> dict | None:
        with self.database._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM vpn_registrations
                WHERE telegram_id = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (telegram_id,),
            ).fetchone()
        return dict(row) if row else None

    def latest_support_message(self, telegram_id: int) -> dict | None:
        with self.database._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM support_messages
                WHERE telegram_id = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (telegram_id,),
            ).fetchone()
        return dict(row) if row else None

    def latest_extension_request(self, telegram_id: int) -> dict | None:
        with self.database._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM vpn_extension_requests
                WHERE telegram_id = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (telegram_id,),
            ).fetchone()
        return dict(row) if row else None

    def create_extension_request(
        self,
        telegram_id: int,
        vpn_registration_id: int,
        xui_client_id: str,
        requested_at: str,
    ) -> dict | None:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO vpn_extension_requests (
                    telegram_id, vpn_registration_id, xui_client_id, requested_at, status
                )
                SELECT ?, ?, ?, ?, 'pending'
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM vpn_extension_requests
                    WHERE telegram_id = ? AND status = 'pending'
                )
                """,
                (
                    telegram_id,
                    vpn_registration_id,
                    xui_client_id,
                    requested_at,
                    telegram_id,
                ),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM vpn_extension_requests WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        return dict(row) if row else None

    def get_extension_request(self, request_id: int) -> dict | None:
        with self.database._connect() as connection:
            row = connection.execute(
                "SELECT * FROM vpn_extension_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def save_extension_target(
        self,
        request_id: int,
        base_expiry_ms: int,
        target_expiry_ms: int,
    ) -> dict | None:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE vpn_extension_requests
                SET base_expiry_ms = ?, target_expiry_ms = ?
                WHERE id = ? AND status = 'processing'
                """,
                (base_expiry_ms, target_expiry_ms, request_id),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM vpn_extension_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def clear_extension_target(self, request_id: int) -> dict | None:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE vpn_extension_requests
                SET base_expiry_ms = NULL, target_expiry_ms = NULL
                WHERE id = ? AND status = 'processing'
                """,
                (request_id,),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM vpn_extension_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def save_extension_admin_message(
        self,
        request_id: int,
        chat_id: int,
        message_id: int,
    ) -> None:
        with self.database._connect() as connection:
            connection.execute(
                """
                UPDATE vpn_extension_requests
                SET admin_chat_id = ?, admin_message_id = ?
                WHERE id = ?
                """,
                (chat_id, message_id, request_id),
            )

    def pending_extension_requests(self) -> list[dict]:
        with self.database._connect() as connection:
            rows = connection.execute(
                """
                SELECT er.*,
                       u.first_name,
                       u.last_name,
                       u.username,
                       vr.expires_at
                FROM vpn_extension_requests er
                JOIN users u ON u.telegram_id = er.telegram_id
                LEFT JOIN vpn_registrations vr
                    ON vr.id = er.vpn_registration_id
                WHERE er.status = 'pending'
                ORDER BY er.requested_at ASC, er.id ASC
                """,
            ).fetchall()
        return [dict(row) for row in rows]

    def pending_extension_and_reissue_requests(self) -> list[dict]:
        with self.database._connect() as connection:
            extension_rows = connection.execute(
                """
                SELECT
                    er.id,
                    er.telegram_id,
                    er.requested_at,
                    er.xui_client_id,
                    u.first_name,
                    u.last_name,
                    u.username
                FROM vpn_extension_requests er
                JOIN users u ON u.telegram_id = er.telegram_id
                WHERE er.status = 'pending'
                """
            ).fetchall()
            reissue_rows = connection.execute(
                """
                SELECT
                    rr.id,
                    rr.telegram_id,
                    rr.requested_at,
                    rr.xui_client_id,
                    u.first_name,
                    u.last_name,
                    u.username
                FROM vpn_reissue_requests rr
                JOIN users u ON u.telegram_id = rr.telegram_id
                WHERE rr.status = 'pending'
                """
            ).fetchall()

        combined = []
        for row in extension_rows:
            item = dict(row)
            item["request_type"] = "extension"
            combined.append(item)
        for row in reissue_rows:
            item = dict(row)
            item["request_type"] = "reissue"
            combined.append(item)

        combined.sort(
            key=lambda item: (
                item["requested_at"],
                item["id"],
            )
        )
        return combined

    def latest_reissue_request(self, telegram_id: int) -> dict | None:
        with self.database._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM vpn_reissue_requests
                WHERE telegram_id = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (telegram_id,),
            ).fetchone()
        return dict(row) if row else None

    def create_reissue_request(
        self,
        telegram_id: int,
        vpn_registration_id: int,
        xui_client_id: str,
        requested_at: str,
    ) -> dict | None:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO vpn_reissue_requests (
                    telegram_id, vpn_registration_id, xui_client_id, requested_at, status
                )
                SELECT ?, ?, ?, ?, 'pending'
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM vpn_reissue_requests
                    WHERE telegram_id = ? AND status = 'pending'
                )
                """,
                (
                    telegram_id,
                    vpn_registration_id,
                    xui_client_id,
                    requested_at,
                    telegram_id,
                ),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM vpn_reissue_requests WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        return dict(row) if row else None

    def get_reissue_request(self, request_id: int) -> dict | None:
        with self.database._connect() as connection:
            row = connection.execute(
                "SELECT * FROM vpn_reissue_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def save_reissue_admin_message(
        self,
        request_id: int,
        chat_id: int,
        message_id: int,
    ) -> None:
        with self.database._connect() as connection:
            connection.execute(
                """
                UPDATE vpn_reissue_requests
                SET admin_chat_id = ?, admin_message_id = ?
                WHERE id = ?
                """,
                (chat_id, message_id, request_id),
            )

    def handle_reissue_request(
        self,
        request_id: int,
        handled_by: int,
        handled_at: str,
        status: str,
    ) -> dict | None:
        if status not in ("approved", "declined"):
            return None
        with self.database._connect() as connection:
            allowed_status = "processing" if status == "approved" else "pending"
            cursor = connection.execute(
                """
                UPDATE vpn_reissue_requests
                SET status = ?, handled_at = ?, handled_by = ?
                WHERE id = ? AND status = ?
                """,
                (status, handled_at, handled_by, request_id, allowed_status),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM vpn_reissue_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def claim_reissue_request(self, request_id: int) -> dict | None:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE vpn_reissue_requests
                SET status = 'processing',
                    handled_at = '',
                    handled_by = NULL
                WHERE id = ? AND status = 'pending'
                """,
                (request_id,),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM vpn_reissue_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def release_reissue_request(self, request_id: int) -> dict | None:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE vpn_reissue_requests
                SET status = 'pending',
                    handled_at = '',
                    handled_by = NULL
                WHERE id = ? AND status = 'processing'
                """,
                (request_id,),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM vpn_reissue_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def get_vpn_registration(self, registration_id: int) -> dict | None:
        with self.database._connect() as connection:
            row = connection.execute(
                "SELECT * FROM vpn_registrations WHERE id = ?",
                (registration_id,),
            ).fetchone()
        return dict(row) if row else None

    def extend_vpn_registration(
        self,
        registration_id: int,
        expires_at: str,
    ) -> dict | None:
        with self.database._connect() as connection:
            connection.execute(
                """
                UPDATE vpn_registrations
                SET expires_at = ?, suspended = 0
                WHERE id = ?
                """,
                (expires_at, registration_id),
            )
            row = connection.execute(
                "SELECT * FROM vpn_registrations WHERE id = ?",
                (registration_id,),
            ).fetchone()
        return dict(row) if row else None

    def update_vpn_qr_payload(
        self,
        registration_id: int,
        qr_payload: str,
    ) -> dict | None:
        with self.database._connect() as connection:
            connection.execute(
                "UPDATE vpn_registrations SET qr_payload = ? WHERE id = ?",
                (qr_payload, registration_id),
            )
            row = connection.execute(
                "SELECT * FROM vpn_registrations WHERE id = ?",
                (registration_id,),
            ).fetchone()
        return dict(row) if row else None

    def sync_vpn_registration_xui_client(
        self,
        registration_id: int,
        xui_client_id: str,
    ) -> dict | None:
        with self.database._connect() as connection:
            connection.execute(
                "UPDATE vpn_registrations SET xui_client_id = ? WHERE id = ?",
                (xui_client_id, registration_id),
            )
            row = connection.execute(
                "SELECT * FROM vpn_registrations WHERE id = ?",
                (registration_id,),
            ).fetchone()
        return dict(row) if row else None

    def clear_vpn_registration(self, registration_id: int) -> dict | None:
        with self.database._connect() as connection:
            connection.execute(
                """
                UPDATE vpn_registrations
                SET xui_client_id = '',
                    qr_payload = '',
                    qr_image_path = '',
                    issued_at = '',
                    expires_at = '',
                    deleted_from_xui = 1
                WHERE id = ?
                """,
                (registration_id,),
            )
            row = connection.execute(
                "SELECT * FROM vpn_registrations WHERE id = ?",
                (registration_id,),
            ).fetchone()
        return dict(row) if row else None

    def sync_vpn_registration_expiry(
        self,
        registration_id: int,
        expires_at: str,
    ) -> dict | None:
        return self.extend_vpn_registration(registration_id, expires_at)

    def claim_extension_request(self, request_id: int) -> dict | None:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE vpn_extension_requests
                SET status = 'processing'
                WHERE id = ? AND status = 'pending'
                """,
                (request_id,),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM vpn_extension_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def release_extension_request(self, request_id: int) -> dict | None:
        with self.database._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE vpn_extension_requests
                SET status = 'pending',
                    handled_at = '',
                    handled_by = NULL
                WHERE id = ? AND status = 'processing'
                """,
                (request_id,),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM vpn_extension_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def handle_extension_request(
        self,
        request_id: int,
        handled_by: int,
        handled_at: str,
        status: str = "approved",
    ) -> dict | None:
        if status not in ("approved", "declined"):
            return None
        with self.database._connect() as connection:
            allowed_status = "processing" if status == "approved" else "pending"
            cursor = connection.execute(
                """
                UPDATE vpn_extension_requests
                SET status = ?, handled_at = ?, handled_by = ?
                WHERE id = ? AND status = ?
                """,
                (status, handled_at, handled_by, request_id, allowed_status),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM vpn_extension_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return dict(row) if row else None

    def active_vpn_registrations(self) -> list[dict]:
        with self.database._connect() as connection:
            rows = connection.execute(
                """
                SELECT vr.*, u.language
                FROM vpn_registrations vr
                JOIN users u ON u.telegram_id = vr.telegram_id
                WHERE vr.deleted_from_xui = 0
                  AND vr.suspended = 0
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def save_limit_event(
        self,
        telegram_id: int,
        xui_client_id: str,
        xui_inbound_id: int | None,
        used_bytes: int,
        limit_bytes: int,
        reason: str,
        detected_at: str,
    ) -> None:
        with self.database._connect() as connection:
            exists = connection.execute(
                """
                SELECT 1 FROM vpn_limit_events
                WHERE telegram_id = ? AND xui_client_id = ? AND reason = ?
                LIMIT 1
                """,
                (telegram_id, xui_client_id, reason),
            ).fetchone()
            if exists:
                return
            connection.execute(
                """
                INSERT INTO vpn_limit_events (
                    telegram_id,
                    xui_client_id,
                    xui_inbound_id,
                    used_bytes,
                    limit_bytes,
                    reason,
                    detected_at,
                    deleted_from_xui
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    telegram_id,
                    xui_client_id,
                    xui_inbound_id,
                    used_bytes,
                    limit_bytes,
                    reason,
                    detected_at,
                ),
            )

    def mark_registration_deleted(self, registration_id: int) -> None:
        with self.database._connect() as connection:
            connection.execute(
                "UPDATE vpn_registrations SET deleted_from_xui = 1 WHERE id = ?",
                (registration_id,),
            )

    def mark_registration_suspended(self, registration_id: int) -> None:
        with self.database._connect() as connection:
            connection.execute(
                "UPDATE vpn_registrations SET suspended = 1 WHERE id = ?",
                (registration_id,),
            )

    def admin_users(self, limit: int = 50) -> list[dict]:
        with self.database._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    u.telegram_id,
                    u.first_name,
                    u.last_name,
                    u.username,
                    u.registered_at,
                    u.language,
                    vr.issued_at,
                    vr.expires_at,
                    vr.xui_client_id
                FROM users u
                LEFT JOIN vpn_registrations vr
                    ON vr.id = (
                        SELECT vr2.id
                        FROM vpn_registrations vr2
                        WHERE vr2.telegram_id = u.telegram_id
                        ORDER BY vr2.id DESC
                        LIMIT 1
                    )
                ORDER BY u.registered_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def admin_stats(self, now: str) -> dict:
        with self.database._connect() as connection:
            total_users = connection.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0]
            total_registrations = connection.execute(
                "SELECT COUNT(*) FROM vpn_registrations"
            ).fetchone()[0]
            total_visits = connection.execute(
                "SELECT COUNT(*) FROM user_visits"
            ).fetchone()[0]
            active_vpn = connection.execute(
                """
                SELECT COUNT(*)
                FROM vpn_registrations
                WHERE expires_at != ''
                  AND expires_at >= ?
                """,
                (now,),
            ).fetchone()[0]
            active_from_latest = connection.execute(
                """
                SELECT COUNT(*)
                FROM users u
                WHERE EXISTS (
                    SELECT 1
                    FROM vpn_registrations vr
                    WHERE vr.telegram_id = u.telegram_id
                      AND vr.expires_at >= ?
                      AND vr.id = (
                          SELECT vr_latest.id
                          FROM vpn_registrations vr_latest
                          WHERE vr_latest.telegram_id = u.telegram_id
                          ORDER BY vr_latest.id DESC
                          LIMIT 1
                      )
                )
                """,
                (now,),
            ).fetchone()[0]
            today_prefix = now[:10]
            registered_today = connection.execute(
                "SELECT COUNT(*) FROM users WHERE substr(registered_at, 1, 10) = ?",
                (today_prefix,),
            ).fetchone()[0]
            registrations_today = connection.execute(
                """
                SELECT COUNT(*)
                FROM vpn_registrations
                WHERE substr(issued_at, 1, 10) = ?
                """,
                (today_prefix,),
            ).fetchone()[0]
            visits_today = connection.execute(
                "SELECT COUNT(*) FROM user_visits WHERE substr(visited_at, 1, 10) = ?",
                (today_prefix,),
            ).fetchone()[0]

        return {
            "total_users": total_users,
            "total_registrations": total_registrations,
            "total_visits": total_visits,
            "active_vpn": active_vpn,
            "active_users": active_from_latest,
            "registered_today": registered_today,
            "registrations_today": registrations_today,
            "visits_today": visits_today,
        }

    def moderator_stats(self, now: str) -> dict:
        today_prefix = now[:10]
        with self.database._connect() as connection:
            total_users = connection.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0]
            registered_today = connection.execute(
                """
                SELECT COUNT(*)
                FROM users
                WHERE substr(registered_at, 1, 10) = ?
                """,
                (today_prefix,),
            ).fetchone()[0]
            total_qr = connection.execute(
                "SELECT COUNT(*) FROM vpn_registrations"
            ).fetchone()[0]
            qr_today = connection.execute(
                """
                SELECT COUNT(*)
                FROM vpn_registrations
                WHERE substr(issued_at, 1, 10) = ?
                """,
                (today_prefix,),
            ).fetchone()[0]
            active_qr = connection.execute(
                """
                SELECT COUNT(*)
                FROM vpn_registrations
                WHERE expires_at != ''
                  AND expires_at >= ?
                """,
                (now,),
            ).fetchone()[0]
            expired_qr = connection.execute(
                """
                SELECT COUNT(*)
                FROM vpn_registrations
                WHERE expires_at = ''
                   OR expires_at < ?
                """,
                (now,),
            ).fetchone()[0]

        return {
            "total_users": total_users,
            "registered_today": registered_today,
            "total_qr": total_qr,
            "qr_today": qr_today,
            "active_qr": active_qr,
            "expired_qr": expired_qr,
        }

    def user_stats(self, now: str) -> dict:
        today_prefix = now[:10]
        with self.database._connect() as connection:
            total_users = connection.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0]
            today_users = connection.execute(
                """
                SELECT telegram_id, first_name, last_name, username
                FROM users
                WHERE substr(registered_at, 1, 10) = ?
                ORDER BY registered_at ASC
                """,
                (today_prefix,),
            ).fetchall()
            new_users_today = connection.execute(
                """
                SELECT COUNT(*)
                FROM users
                WHERE substr(registered_at, 1, 10) = ?
                """,
                (today_prefix,),
            ).fetchone()[0]
            active_users_today = connection.execute(
                """
                SELECT COUNT(DISTINCT telegram_id)
                FROM user_visits
                WHERE substr(visited_at, 1, 10) = ?
                """,
                (today_prefix,),
            ).fetchone()[0]
            total_qr = connection.execute(
                "SELECT COUNT(*) FROM vpn_registrations"
            ).fetchone()[0]
            qr_today = connection.execute(
                """
                SELECT COUNT(*)
                FROM vpn_registrations
                WHERE substr(issued_at, 1, 10) = ?
                """,
                (today_prefix,),
            ).fetchone()[0]
        return {
            "total_users": total_users,
            "new_users_today": new_users_today,
            "active_users_today": active_users_today,
            "today_users": [dict(row) for row in today_users],
            "total_qr": total_qr,
            "qr_today": qr_today,
        }

    def donation_stats(self, now: str) -> dict:
        today_prefix = now[:10]
        with self.database._connect() as connection:
            totals = connection.execute(
                """
                SELECT COUNT(*), COALESCE(SUM(stars), 0)
                FROM donations
                """
            ).fetchone()
            today = connection.execute(
                """
                SELECT COUNT(*), COALESCE(SUM(stars), 0)
                FROM donations
                WHERE substr(created_at, 1, 10) = ?
                """,
                (today_prefix,),
            ).fetchone()
            all_donors = connection.execute(
                """
                SELECT
                    d.telegram_id,
                    u.first_name,
                    u.last_name,
                    u.username,
                    COUNT(d.id) AS donation_count,
                    SUM(d.stars) AS stars
                FROM donations d
                LEFT JOIN users u ON u.telegram_id = d.telegram_id
                GROUP BY d.telegram_id
                ORDER BY stars DESC, d.telegram_id ASC
                """
            ).fetchall()
            today_donors = connection.execute(
                """
                SELECT
                    d.telegram_id,
                    u.first_name,
                    u.last_name,
                    u.username,
                    COUNT(d.id) AS donation_count,
                    SUM(d.stars) AS stars
                FROM donations d
                LEFT JOIN users u ON u.telegram_id = d.telegram_id
                WHERE substr(d.created_at, 1, 10) = ?
                GROUP BY d.telegram_id
                ORDER BY stars DESC, d.telegram_id ASC
                """,
                (today_prefix,),
            ).fetchall()
            recent_donations = connection.execute(
                """
                SELECT
                    d.telegram_id,
                    d.stars,
                    d.created_at,
                    u.first_name,
                    u.last_name,
                    u.username
                FROM donations d
                LEFT JOIN users u ON u.telegram_id = d.telegram_id
                ORDER BY d.created_at DESC, d.id DESC
                LIMIT 20
                """,
            ).fetchall()
        return {
            "total_count": totals[0],
            "total_stars": totals[1],
            "today_count": today[0],
            "today_stars": today[1],
            "all_donors": [dict(row) for row in all_donors],
            "today_donors": [dict(row) for row in today_donors],
            "recent_donations": [dict(row) for row in recent_donations],
        }

    def expiring_qr_stats(self, now: str, hours: int = 24) -> dict:
        from datetime import datetime, timedelta, timezone

        now_dt = datetime.strptime(now, "%Y-%m-%d %H:%M:%S UTC").replace(
            tzinfo=timezone.utc
        )
        future = (now_dt + timedelta(hours=hours)).strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        )
        with self.database._connect() as connection:
            total_qr = connection.execute(
                "SELECT COUNT(*) FROM vpn_registrations"
            ).fetchone()[0]
            qr_today = connection.execute(
                """
                SELECT COUNT(*)
                FROM vpn_registrations
                WHERE substr(issued_at, 1, 10) = ?
                """,
                (now[:10],),
            ).fetchone()[0]
            rows = connection.execute(
                """
                SELECT
                    vr.telegram_id,
                    vr.expires_at,
                    u.first_name,
                    u.last_name,
                    u.username
                FROM vpn_registrations vr
                JOIN users u ON u.telegram_id = vr.telegram_id
                WHERE vr.expires_at != ''
                  AND vr.expires_at >= ?
                  AND vr.expires_at <= ?
                ORDER BY vr.expires_at ASC
                """,
                (now, future),
            ).fetchall()
        return {
            "total_qr": total_qr,
            "qr_today": qr_today,
            "expiring": [dict(row) for row in rows],
        }