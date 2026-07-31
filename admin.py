"""
Админка бота — не веб-панель, а набор команд в самом Telegram, доступных
только пользователям из списка ADMIN_IDS. Это самый надёжный вариант для
бота, который работает поллингом на воркере без открытого HTTP-порта —
никакого отдельного сайта разворачивать не нужно.
"""

import os
from datetime import datetime, timedelta, timezone

import database as db
from horoscope_api import sign_ru_name

_raw_admin_ids = os.environ.get("ADMIN_IDS", "")
ADMIN_IDS: set[int] = {
    int(x.strip()) for x in _raw_admin_ids.split(",") if x.strip().isdigit()
}


def is_admin(chat_id: int) -> bool:
    return chat_id in ADMIN_IDS


def stats_text() -> str:
    total = db.count_total_users()
    subscribed = db.count_subscribed_users()

    now = datetime.now(timezone.utc)
    today_iso = now.strftime("%Y-%m-%d")
    week_ago_iso = (now - timedelta(days=7)).isoformat()

    new_today = db.count_new_users_since(today_iso)
    new_week = db.count_new_users_since(week_ago_iso)

    by_sign = db.count_users_by_sign()
    sign_lines = "\n".join(f"  {sign_ru_name(sign)} — {count}" for sign, count in by_sign)

    lines = [
        "📊 <b>Статистика бота</b>",
        "",
        f"👥 Всего пользователей: <b>{total}</b>",
        f"🔔 Подписаны на рассылку: <b>{subscribed}</b>",
        f"🆕 Новых сегодня: <b>{new_today}</b>",
        f"🆕 Новых за 7 дней: <b>{new_week}</b>",
    ]
    if sign_lines:
        lines.append("")
        lines.append("По знакам зодиака:")
        lines.append(sign_lines)
    return "\n".join(lines)


def recent_users_text(limit: int = 10) -> str:
    users = db.get_recent_users(limit)
    if not users:
        return "Пользователей пока нет."
    lines = [f"👥 <b>Последние {len(users)} пользователей</b>", ""]
    for u in users:
        uname = f"@{u['username']}" if u["username"] else f"id{u['chat_id']}"
        sign = sign_ru_name(u["zodiac_sign"]) if u["zodiac_sign"] else "знак не выбран"
        created = u["created_at"] or "—"
        lines.append(f"{uname} — {sign} — {created}")
    return "\n".join(lines)
