"""
Модуль работы с базой данных (SQLite).
Хранит пользователей, их знак зодиака, статус подписки, время рассылки,
данные для натальной карты и служебные поля для админки.
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "zodiac_bot.db"

# Список колонок, которые могут отсутствовать в старой базе — добавляются
# через ALTER TABLE при старте, чтобы обновление бота не ломало уже
# накопленные данные пользователей.
_MIGRATION_COLUMNS = {
    "created_at": "TEXT",
    "birth_date": "TEXT",      # ДД.ММ.ГГГГ
    "birth_time": "TEXT",      # ЧЧ:ММ или NULL, если неизвестно
    "birth_city": "TEXT",
    "birth_lat": "REAL",
    "birth_lon": "REAL",
    "utc_offset": "REAL",
}


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Создаёт таблицы и докатывает недостающие колонки, если их ещё нет."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY,
                username TEXT,
                zodiac_sign TEXT,
                subscribed INTEGER DEFAULT 0,
                send_hour INTEGER DEFAULT 9,
                send_minute INTEGER DEFAULT 0,
                last_sent_date TEXT
            )
            """
        )
        existing_cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        for col, col_type in _MIGRATION_COLUMNS.items():
            if col not in existing_cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type}")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def upsert_user(chat_id: int, username: str | None = None):
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT chat_id FROM users WHERE chat_id = ?", (chat_id,)
        ).fetchone()
        if existing is None:
            conn.execute(
                "INSERT INTO users (chat_id, username, created_at) VALUES (?, ?, ?)",
                (chat_id, username, _now_iso()),
            )
        elif username:
            conn.execute(
                "UPDATE users SET username = ? WHERE chat_id = ?",
                (username, chat_id),
            )


def set_zodiac_sign(chat_id: int, sign_key: str):
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET zodiac_sign = ? WHERE chat_id = ?",
            (sign_key, chat_id),
        )


def set_subscription(chat_id: int, subscribed: bool):
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET subscribed = ? WHERE chat_id = ?",
            (1 if subscribed else 0, chat_id),
        )


def set_send_time(chat_id: int, hour: int, minute: int = 0):
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET send_hour = ?, send_minute = ? WHERE chat_id = ?",
            (hour, minute, chat_id),
        )


def set_birth_data(
    chat_id: int,
    birth_date: str,
    birth_time: str | None,
    birth_city: str,
    lat: float,
    lon: float,
    utc_offset: float,
):
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE users
            SET birth_date = ?, birth_time = ?, birth_city = ?,
                birth_lat = ?, birth_lon = ?, utc_offset = ?
            WHERE chat_id = ?
            """,
            (birth_date, birth_time, birth_city, lat, lon, utc_offset, chat_id),
        )


def get_user(chat_id: int):
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE chat_id = ?", (chat_id,)
        ).fetchone()


def get_subscribed_users():
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE subscribed = 1 AND zodiac_sign IS NOT NULL"
        ).fetchall()


def mark_sent_today(chat_id: int, date_str: str):
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET last_sent_date = ? WHERE chat_id = ?",
            (date_str, chat_id),
        )


def get_all_chat_ids():
    with get_connection() as conn:
        rows = conn.execute("SELECT chat_id FROM users").fetchall()
        return [row["chat_id"] for row in rows]


# ---------- Запросы для админки ----------

def count_total_users() -> int:
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]


def count_subscribed_users() -> int:
    with get_connection() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM users WHERE subscribed = 1"
        ).fetchone()["c"]


def count_new_users_since(iso_date_str: str) -> int:
    with get_connection() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM users WHERE created_at >= ?", (iso_date_str,)
        ).fetchone()["c"]


def count_users_by_sign():
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT zodiac_sign, COUNT(*) AS c
            FROM users
            WHERE zodiac_sign IS NOT NULL
            GROUP BY zodiac_sign
            ORDER BY c DESC
            """
        ).fetchall()
        return [(row["zodiac_sign"], row["c"]) for row in rows]


def get_recent_users(limit: int = 10):
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM users ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
