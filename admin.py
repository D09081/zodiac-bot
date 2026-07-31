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


def growth_text(days: int = 7) -> str:
    rows = db.count_new_users_by_day(days)
    if not rows:
        return "Пока нет данных о регистрациях по дням."
    lines = [f"📈 <b>Новые пользователи за последние {days} дней</b>", ""]
    for day, count in rows:
        bar = "▇" * min(count, 20)
        lines.append(f"{day}: {count} {bar}")
    return "\n".join(lines)


def banned_users_text() -> str:
    users = db.get_banned_users()
    if not users:
        return "🚫 Забаненных пользователей нет."
    lines = [f"🚫 <b>Забаненные пользователи ({len(users)})</b>", ""]
    for u in users:
        uname = f"@{u['username']}" if u["username"] else f"id{u['chat_id']}"
        reason = u["ban_reason"] or "без причины"
        lines.append(f"{uname} (id{u['chat_id']}) — {reason}")
    return "\n".join(lines)


def user_detail_text(u) -> str:
    uname = f"@{u['username']}" if u["username"] else "без username"
    sign = sign_ru_name(u["zodiac_sign"]) if u["zodiac_sign"] else "не выбран"
    subscribed = "да" if u["subscribed"] else "нет"
    banned = "да" if u["banned"] else "нет"
    lines = [
        f"👤 <b>{uname}</b> (id <code>{u['chat_id']}</code>)",
        "",
        f"Знак зодиака: {sign}",
        f"Подписка на рассылку: {subscribed}" + (f" ({u['send_hour']:02d}:{u['send_minute']:02d})" if u["subscribed"] else ""),
        f"Заблокирован: {banned}" + (f" — {u['ban_reason']}" if u["banned"] and u["ban_reason"] else ""),
        f"Дата регистрации: {u['created_at'] or '—'}",
    ]
    if u["birth_date"]:
        lines.append("")
        lines.append(f"Дата рождения: {u['birth_date']}" + (f" {u['birth_time']}" if u["birth_time"] else " (время неизвестно)"))
        lines.append(f"Город рождения: {u['birth_city'] or '—'}")
    return "\n".join(lines)


def admins_list_text() -> str:
    if not ADMIN_IDS:
        return "Список ADMIN_IDS пуст — админ-команды сейчас недоступны никому."
    ids = "\n".join(f"• <code>{i}</code>" for i in sorted(ADMIN_IDS))
    return f"🛡 <b>Администраторы бота</b>\n\n{ids}"


def users_csv_bytes() -> bytes:
    """Формирует CSV со всеми пользователями для выгрузки админом."""
    import csv
    import io

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "chat_id", "username", "zodiac_sign", "subscribed", "send_time",
        "banned", "created_at", "birth_date", "birth_time", "birth_city",
    ])
    for u in db.get_all_users_full():
        send_time = f"{u['send_hour']:02d}:{u['send_minute']:02d}" if u["subscribed"] else ""
        writer.writerow([
            u["chat_id"], u["username"] or "", u["zodiac_sign"] or "",
            "yes" if u["subscribed"] else "no", send_time,
            "yes" if u["banned"] else "no", u["created_at"] or "",
            u["birth_date"] or "", u["birth_time"] or "", u["birth_city"] or "",
        ])
    return buf.getvalue().encode("utf-8-sig")  # BOM, чтобы Excel сразу видел кириллицу
