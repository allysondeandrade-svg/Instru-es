import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_conn():
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS platform_tokens (
                platform TEXT PRIMARY KEY,
                shop_id TEXT NOT NULL,
                access_token TEXT NOT NULL,
                refresh_token TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS message_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL DEFAULT 'shopee',
                name TEXT NOT NULL,
                match_sku TEXT NOT NULL DEFAULT '*',
                trigger_status TEXT NOT NULL DEFAULT 'READY_TO_SHIP',
                message_template TEXT NOT NULL,
                attachment_path TEXT,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS message_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                order_sn TEXT NOT NULL,
                buyer_id TEXT,
                buyer_name TEXT,
                sku TEXT,
                trigger_status TEXT NOT NULL,
                rule_id INTEGER,
                status TEXT NOT NULL,
                message_sent TEXT,
                attachment_path TEXT,
                detail TEXT,
                dry_run INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                UNIQUE(platform, order_sn, trigger_status, rule_id)
            );
            """
        )


def save_token(
    platform: str,
    shop_id: str,
    access_token: str,
    refresh_token: str,
    expires_at: int,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO platform_tokens (platform, shop_id, access_token, refresh_token, expires_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(platform) DO UPDATE SET
                shop_id = excluded.shop_id,
                access_token = excluded.access_token,
                refresh_token = excluded.refresh_token,
                expires_at = excluded.expires_at,
                updated_at = excluded.updated_at
            """,
            (platform, str(shop_id), access_token, refresh_token, int(expires_at), utc_now_iso()),
        )


def get_token(platform: str) -> Optional[dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM platform_tokens WHERE platform = ?",
            (platform,),
        ).fetchone()
        return dict(row) if row else None


def list_rules(platform: Optional[str] = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if platform:
            rows = conn.execute(
                "SELECT * FROM message_rules WHERE platform = ? ORDER BY id DESC",
                (platform,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM message_rules ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


def create_rule(
    platform: str,
    name: str,
    match_sku: str,
    trigger_status: str,
    message_template: str,
    attachment_path: Optional[str] = None,
    enabled: bool = True,
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO message_rules
                (platform, name, match_sku, trigger_status, message_template, attachment_path, enabled, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                platform,
                name.strip(),
                match_sku.strip() or "*",
                trigger_status.strip().upper(),
                message_template,
                attachment_path,
                1 if enabled else 0,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM message_rules WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def toggle_rule(rule_id: int, enabled: bool) -> Optional[dict[str, Any]]:
    with get_conn() as conn:
        conn.execute(
            "UPDATE message_rules SET enabled = ?, updated_at = ? WHERE id = ?",
            (1 if enabled else 0, utc_now_iso(), rule_id),
        )
        row = conn.execute("SELECT * FROM message_rules WHERE id = ?", (rule_id,)).fetchone()
        return dict(row) if row else None


def delete_rule(rule_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM message_rules WHERE id = ?", (rule_id,))
        return cur.rowcount > 0


def has_sent_message(platform: str, order_sn: str, trigger_status: str, rule_id: int) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT 1 FROM message_logs
            WHERE platform = ? AND order_sn = ? AND trigger_status = ? AND rule_id = ?
              AND status IN ('sent', 'simulated')
            """,
            (platform, order_sn, trigger_status, rule_id),
        ).fetchone()
        return row is not None


def log_message(
    platform: str,
    order_sn: str,
    buyer_id: str,
    buyer_name: str,
    sku: str,
    trigger_status: str,
    rule_id: int,
    status: str,
    message_sent: str,
    attachment_path: Optional[str],
    detail: str,
    dry_run: bool,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO message_logs
                (platform, order_sn, buyer_id, buyer_name, sku, trigger_status, rule_id, status, message_sent, attachment_path, detail, dry_run, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(platform, order_sn, trigger_status, rule_id) DO UPDATE SET
                status = excluded.status,
                detail = excluded.detail,
                dry_run = excluded.dry_run,
                created_at = excluded.created_at
            """,
            (
                platform,
                order_sn,
                buyer_id,
                buyer_name,
                sku,
                trigger_status,
                rule_id,
                status,
                message_sent,
                attachment_path,
                detail,
                1 if dry_run else 0,
                utc_now_iso(),
            ),
        )


def list_logs(limit: int = 100) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM message_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
