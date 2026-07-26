"""
Модуль работы с базой данных (SQLite).
Хранит пользователей, их знак зодиака, статус подписки и время рассылки.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent / "zodiac_bot.db"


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
    """Создаёт таблицы, если их ещё нет."""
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


def upsert_user(chat_id: int, username: str | None = None):
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT chat_id FROM users WHERE chat_id = ?", (chat_id,)
        ).fetchone()
        if existing is None:
            conn.execute(
                "INSERT INTO users (chat_id, username) VALUES (?, ?)",
                (chat_id, username),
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
