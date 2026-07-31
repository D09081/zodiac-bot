"""
Телеграм-бот «Гороскоп и Астрология».

Функции:
- выбор знака зодиака;
- гороскоп на сегодня / неделю / месяц;
- упрощённая натальная карта (Солнце, Луна, Асцендент);
- совместимость знаков, фаза Луны, карта Таро дня, факты об астрологии;
- подписка на ежедневную рассылку гороскопа в выбранное время;
- админ-команды со статистикой и рассылкой (для ADMIN_IDS).

Запуск:
    export BOT_TOKEN="ваш_токен_от_BotFather"
    export ADMIN_IDS="123456789,987654321"   # необязательно
    python bot.py
"""

import logging
import os
import re
from datetime import datetime

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

import admin
import content
import database as db
import natal
from horoscope_api import BUTTON_TEXT_TO_KEY, PERIOD_RU, ZODIAC_SIGNS, get_horoscope, sign_ru_name

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")

NATAL_DATETIME, NATAL_CITY, NATAL_TZ = range(3)

# ---------- Клавиатуры ----------

def signs_keyboard(prefix: str = "sign") -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for key, (ru, _, emoji) in ZODIAC_SIGNS.items():
        row.append(InlineKeyboardButton(f"{emoji} {ru}", callback_data=f"{prefix}:{key}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)


def main_menu_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton("🔮 Гороскоп на сегодня", callback_data="menu:today")],
        [
            InlineKeyboardButton("📅 На неделю", callback_data="menu:weekly"),
            InlineKeyboardButton("🗓 На месяц", callback_data="menu:monthly"),
        ],
        [InlineKeyboardButton("🌌 Натальная карта", callback_data="menu:natal_start")],
        [
            InlineKeyboardButton("🌙 Луна сегодня", callback_data="menu:moon"),
            InlineKeyboardButton("🃏 Таро дня", callback_data="menu:tarot"),
        ],
        [
            InlineKeyboardButton("👫 Совместимость", callback_data="menu:compat_start"),
            InlineKeyboardButton("✨ Факт", callback_data="menu:fact"),
        ],
        [InlineKeyboardButton("♻️ Сменить знак зодиака", callback_data="menu:change_sign")],
        [
            InlineKeyboardButton("🔔 Подписаться", callback_data="menu:subscribe"),
            InlineKeyboardButton("🔕 Отписаться", callback_data="menu:unsubscribe"),
        ],
    ]
    return InlineKeyboardMarkup(buttons)


def signs_reply_keyboard() -> ReplyKeyboardMarkup:
    """Постоянная клавиатура снизу экрана со всеми знаками зодиака (3 в ряд)."""
    rows = []
    row = []
    for key, (ru, _, emoji) in ZODIAC_SIGNS.items():
        row.append(KeyboardButton(f"{emoji} {ru}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, one_time_keyboard=False)


def time_keyboard() -> InlineKeyboardMarkup:
    hours = [8, 9, 10, 12, 18, 21]
    buttons = [
        [InlineKeyboardButton(f"{h:02d}:00", callback_data=f"time:{h}")]
        for h in hours
    ]
    return InlineKeyboardMarkup(buttons)


def tz_keyboard() -> InlineKeyboardMarkup:
    zones = [
        ("+2 Калининград", 2), ("+3 Москва", 3), ("+4 Самара", 4),
        ("+5 Екатеринбург", 5), ("+6 Омск", 6), ("+7 Красноярск", 7),
        ("+8 Иркутск", 8), ("+9 Якутск", 9), ("+10 Владивосток", 10),
        ("+11 Магадан", 11), ("+12 Камчатка", 12), ("0 UTC", 0),
    ]
    rows, row = [], []
    for label, offset in zones:
        row.append(InlineKeyboardButton(label, callback_data=f"tz:{offset}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(rows)


def admin_menu_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton("📊 Статистика", callback_data="admin:stats")],
        [InlineKeyboardButton("👥 Последние пользователи", callback_data="admin:recent")],
    ]
    return InlineKeyboardMarkup(buttons)


# ---------- Основные команды ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    username = update.effective_user.username if update.effective_user else None
    db.upsert_user(chat_id, username)

    user = db.get_user(chat_id)
    if user and user["zodiac_sign"]:
        text = (
            f"С возвращением! ✨\n\n"
            f"Ваш знак зодиака: {sign_ru_name(user['zodiac_sign'])}\n"
            f"Выберите действие:"
        )
        await update.message.reply_text(text, reply_markup=main_menu_keyboard())
        await update.message.reply_text(
            "Также можно выбрать знак кнопкой снизу 👇", reply_markup=signs_reply_keyboard()
        )
    else:
        text = (
            "Привет! 🌌 Я бот-астролог.\n\n"
            "Умею: гороскоп на день/неделю/месяц, упрощённую натальную карту, "
            "совместимость знаков, фазу Луны, карту Таро дня и ежедневную рассылку.\n\n"
            "Выберите свой знак зодиака кнопкой снизу 👇"
        )
        await update.message.reply_text(text, reply_markup=signs_reply_keyboard())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 <b>Команды бота</b>\n\n"
        "/start — главное меню\n"
        "/horoscope — гороскоп на сегодня\n"
        "/weekly — гороскоп на неделю\n"
        "/monthly — гороскоп на месяц\n"
        "/natal — упрощённая натальная карта\n"
        "/compat — совместимость знаков\n"
        "/moon — фаза Луны сегодня\n"
        "/tarot — карта Таро дня\n"
        "/fact — случайный факт об астрологии\n"
        "/sign — сменить знак зодиака\n"
        "/subscribe — подписаться на ежедневную рассылку\n"
        "/unsubscribe — отписаться от рассылки\n"
        "/help — это сообщение"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def choose_sign_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Выберите свой знак зодиака кнопкой снизу 👇", reply_markup=signs_reply_keyboard()
    )


async def horoscope_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _send_period_horoscope(update, context, "daily")


async def weekly_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _send_period_horoscope(update, context, "weekly")


async def monthly_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _send_period_horoscope(update, context, "monthly")


async def _send_period_horoscope(update: Update, context: ContextTypes.DEFAULT_TYPE, period: str):
    chat_id = update.effective_chat.id
    user = db.get_user(chat_id)
    if not user or not user["zodiac_sign"]:
        await update.message.reply_text(
            "Сначала выберите знак зодиака:", reply_markup=signs_keyboard()
        )
        return
    await send_horoscope_text(chat_id, user["zodiac_sign"], context, period)


async def subscribe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = db.get_user(chat_id)
    if not user or not user["zodiac_sign"]:
        await update.message.reply_text(
            "Сначала выберите знак зодиака:", reply_markup=signs_keyboard()
        )
        return
    await update.message.reply_text(
        "В какое время присылать вам гороскоп каждый день?",
        reply_markup=time_keyboard(),
    )


async def unsubscribe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    db.set_subscription(chat_id, False)
    await update.message.reply_text("Вы отписались от ежедневной рассылки. 🔕")


async def moon_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m = content.moon_phase_today()
    text = (
        f"{m['emoji']} <b>Фаза Луны сегодня: {m['name']}</b>\n\n"
        f"Луне примерно {m['age_days']:.1f} дней от новолуния."
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def tarot_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    card = content.tarot_card_of_the_day(update.effective_chat.id)
    text = f"{card['emoji']} <b>Карта дня: {card['name']}</b>\n\n{card['meaning']}"
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def fact_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"✨ {content.random_fact()}")


async def compat_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = db.get_user(chat_id)
    if not user or not user["zodiac_sign"]:
        await update.message.reply_text(
            "Сначала выберите свой знак зодиака:", reply_markup=signs_reply_keyboard()
        )
        return
    await update.message.reply_text(
        "С каким знаком проверить совместимость?", reply_markup=signs_keyboard(prefix="compat")
    )


# ---------- Натальная карта (диалог) ----------

async def natal_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🌌 Посчитаем упрощённую натальную карту.\n\n"
        "Пришлите дату и время рождения в формате <code>ДД.ММ.ГГГГ ЧЧ:ММ</code>\n"
        "Если точное время неизвестно — можно прислать только дату: <code>ДД.ММ.ГГГГ</code> "
        "(тогда Солнце и Луну посчитаю, а Асцендент — нет, для него нужно точное время).\n\n"
        "Отменить в любой момент — /cancel",
        parse_mode=ParseMode.HTML,
    )
    return NATAL_DATETIME


async def natal_entry_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await context.bot.send_message(
        query.message.chat_id,
        "🌌 Посчитаем упрощённую натальную карту.\n\n"
        "Пришлите дату и время рождения в формате <code>ДД.ММ.ГГГГ ЧЧ:ММ</code>\n"
        "Если точное время неизвестно — можно прислать только дату: <code>ДД.ММ.ГГГГ</code> "
        "(тогда Солнце и Луну посчитаю, а Асцендент — нет, для него нужно точное время).\n\n"
        "Отменить в любой момент — /cancel",
        parse_mode=ParseMode.HTML,
    )
    return NATAL_DATETIME


async def natal_datetime_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.strip().split()
    try:
        date_part = parts[0]
        datetime.strptime(date_part, "%d.%m.%Y")
        time_part = None
        if len(parts) > 1:
            time_part = parts[1]
            datetime.strptime(time_part, "%H:%M")
    except (ValueError, IndexError):
        await update.message.reply_text(
            "Не получилось распознать дату. Пришлите в формате ДД.ММ.ГГГГ "
            "или ДД.ММ.ГГГГ ЧЧ:ММ, например: 15.06.1998 14:30"
        )
        return NATAL_DATETIME

    context.user_data["natal_date"] = date_part
    context.user_data["natal_time"] = time_part
    await update.message.reply_text("В каком городе вы родились? (например: Москва)")
    return NATAL_CITY


async def natal_city_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    city = update.message.text.strip()
    try:
        geo = await natal.geocode_city(city)
    except Exception:
        geo = None
    if not geo:
        await update.message.reply_text(
            "Не нашёл такой город. Попробуйте написать иначе, например вместе со страной: "
            "«Москва, Россия»"
        )
        return NATAL_CITY

    context.user_data["natal_city"] = geo["display_name"]
    context.user_data["natal_lat"] = geo["lat"]
    context.user_data["natal_lon"] = geo["lon"]
    await update.message.reply_text(
        f"Нашёл: {geo['display_name']}\n\nТеперь выберите часовой пояс на момент рождения:",
        reply_markup=tz_keyboard(),
    )
    return NATAL_TZ


async def natal_tz_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    offset = float(query.data.split(":", 1)[1])
    chat_id = query.message.chat_id
    ud = context.user_data

    reading = natal.build_natal_reading(
        ud["natal_date"], ud.get("natal_time"), ud["natal_lat"], ud["natal_lon"], offset
    )
    db.set_birth_data(
        chat_id, ud["natal_date"], ud.get("natal_time"), ud["natal_city"],
        ud["natal_lat"], ud["natal_lon"], offset,
    )
    await query.edit_message_text(_format_natal_reading(reading), parse_mode=ParseMode.HTML)
    return ConversationHandler.END


async def natal_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Отменено.")
    return ConversationHandler.END


def _format_natal_reading(reading: dict) -> str:
    lines = ["🌌 <b>Ваша натальная карта (упрощённо)</b>", ""]
    lines.append(f"☀️ Солнце: {sign_ru_name(reading['sun_sign'])} — базовая личность, воля, суть характера.")
    lines.append(f"🌙 Луна: {sign_ru_name(reading['moon_sign'])} — эмоции, внутренний мир, интуитивные реакции.")
    if reading.get("ascendant_sign"):
        lines.append(
            f"⬆️ Асцендент: {sign_ru_name(reading['ascendant_sign'])} — то, как вас воспринимают окружающие."
        )
    else:
        lines.append("⬆️ Асцендент не рассчитан — для этого нужно точное время рождения.")
    lines.append("")
    lines.append(
        "<i>Это упрощённый расчёт по открытым астрономическим формулам, а не "
        "профессиональная натальная карта — у знаков на границе возможна небольшая погрешность.</i>"
    )
    return "\n".join(lines)


# ---------- Нажатие на кнопку знака зодиака (постоянная клавиатура) ----------

async def sign_reply_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    sign_key = BUTTON_TEXT_TO_KEY[update.message.text]
    db.upsert_user(chat_id, update.effective_user.username if update.effective_user else None)
    db.set_zodiac_sign(chat_id, sign_key)
    await send_horoscope_text(chat_id, sign_key, context, "daily")


# ---------- Обработка нажатий на инлайн-кнопки ----------

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    data = query.data

    if data.startswith("sign:"):
        sign_key = data.split(":", 1)[1]
        db.upsert_user(chat_id, query.from_user.username if query.from_user else None)
        db.set_zodiac_sign(chat_id, sign_key)
        await query.edit_message_text(f"Отлично! Ваш знак — {sign_ru_name(sign_key)} ✅\n\nЧто дальше?")
        await context.bot.send_message(chat_id, "Выберите действие:", reply_markup=main_menu_keyboard())

    elif data.startswith("compat:"):
        sign_b = data.split(":", 1)[1]
        user = db.get_user(chat_id)
        if not user or not user["zodiac_sign"]:
            await context.bot.send_message(
                chat_id, "Сначала выберите свой знак зодиака:", reply_markup=signs_reply_keyboard()
            )
            return
        text = content.compatibility_text(user["zodiac_sign"], sign_b)
        await query.edit_message_text(
            f"{sign_ru_name(user['zodiac_sign'])} + {sign_ru_name(sign_b)}\n\n{text}"
        )

    elif data == "menu:today":
        await _send_period_from_callback(chat_id, context, "daily")

    elif data == "menu:weekly":
        await _send_period_from_callback(chat_id, context, "weekly")

    elif data == "menu:monthly":
        await _send_period_from_callback(chat_id, context, "monthly")

    elif data == "menu:moon":
        m = content.moon_phase_today()
        text = (
            f"{m['emoji']} <b>Фаза Луны сегодня: {m['name']}</b>\n\n"
            f"Луне примерно {m['age_days']:.1f} дней от новолуния."
        )
        await context.bot.send_message(chat_id, text, parse_mode=ParseMode.HTML)

    elif data == "menu:tarot":
        card = content.tarot_card_of_the_day(chat_id)
        text = f"{card['emoji']} <b>Карта дня: {card['name']}</b>\n\n{card['meaning']}"
        await context.bot.send_message(chat_id, text, parse_mode=ParseMode.HTML)

    elif data == "menu:fact":
        await context.bot.send_message(chat_id, f"✨ {content.random_fact()}")

    elif data == "menu:compat_start":
        user = db.get_user(chat_id)
        if not user or not user["zodiac_sign"]:
            await context.bot.send_message(
                chat_id, "Сначала выберите свой знак зодиака:", reply_markup=signs_reply_keyboard()
            )
            return
        await context.bot.send_message(
            chat_id, "С каким знаком проверить совместимость?", reply_markup=signs_keyboard(prefix="compat")
        )

    elif data == "menu:change_sign":
        await context.bot.send_message(
            chat_id, "Выберите свой знак зодиака кнопкой снизу 👇", reply_markup=signs_reply_keyboard()
        )

    elif data == "menu:subscribe":
        user = db.get_user(chat_id)
        if user and user["zodiac_sign"]:
            await context.bot.send_message(
                chat_id, "В какое время присылать вам гороскоп каждый день?", reply_markup=time_keyboard()
            )
        else:
            await context.bot.send_message(
                chat_id, "Сначала выберите знак зодиака:", reply_markup=signs_keyboard()
            )

    elif data == "menu:unsubscribe":
        db.set_subscription(chat_id, False)
        await context.bot.send_message(chat_id, "Вы отписались от рассылки. 🔕")

    elif data.startswith("time:"):
        hour = int(data.split(":", 1)[1])
        db.set_send_time(chat_id, hour, 0)
        db.set_subscription(chat_id, True)
        await query.edit_message_text(f"Готово! 🔔 Буду присылать гороскоп каждый день в {hour:02d}:00.")

    elif data == "admin:stats":
        if admin.is_admin(chat_id):
            await context.bot.send_message(chat_id, admin.stats_text(), parse_mode=ParseMode.HTML)

    elif data == "admin:recent":
        if admin.is_admin(chat_id):
            await context.bot.send_message(chat_id, admin.recent_users_text(), parse_mode=ParseMode.HTML)


async def _send_period_from_callback(chat_id: int, context: ContextTypes.DEFAULT_TYPE, period: str):
    user = db.get_user(chat_id)
    if user and user["zodiac_sign"]:
        await send_horoscope_text(chat_id, user["zodiac_sign"], context, period)
    else:
        await context.bot.send_message(
            chat_id, "Сначала выберите знак зодиака:", reply_markup=signs_keyboard()
        )


# ---------- Отправка гороскопа ----------

async def send_horoscope_text(chat_id: int, sign_key: str, context: ContextTypes.DEFAULT_TYPE, period: str = "daily"):
    result = await get_horoscope(sign_key, period)
    when = PERIOD_RU.get(period, "сегодня")
    header = f"{sign_ru_name(sign_key)} — гороскоп на {when}\n\n"
    footer = "" if result.source == "api" else "\n\n<i>(офлайн-режим: внешний сервис временно недоступен)</i>"
    await context.bot.send_message(chat_id, header + result.text + footer, parse_mode=ParseMode.HTML)


# ---------- Плановая рассылка ----------

async def check_subscriptions_job(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    for user in db.get_subscribed_users():
        if user["send_hour"] == now.hour and now.minute == user["send_minute"]:
            if user["last_sent_date"] == today_str:
                continue
            try:
                await send_horoscope_text(user["chat_id"], user["zodiac_sign"], context, "daily")
                db.mark_sent_today(user["chat_id"], today_str)
            except Exception as exc:
                logger.warning("Не удалось отправить гороскоп %s: %s", user["chat_id"], exc)


# ---------- Админ-команды ----------

async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not admin.is_admin(chat_id):
        return  # тихо игнорируем — не выдаём наличие админки посторонним
    await update.message.reply_text("🛠 <b>Админ-панель</b>", parse_mode=ParseMode.HTML, reply_markup=admin_menu_keyboard())


async def broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not admin.is_admin(chat_id):
        return
    text = " ".join(context.args) if context.args else None
    if not text:
        await update.message.reply_text("Использование: /broadcast Текст сообщения для всех пользователей")
        return

    sent, failed = 0, 0
    for cid in db.get_all_chat_ids():
        try:
            await context.bot.send_message(cid, f"📢 {text}")
            sent += 1
        except Exception:
            failed += 1
    await update.message.reply_text(f"Рассылка завершена: доставлено {sent}, не удалось {failed}.")


# ---------- Точка входа ----------

def main():
    if not BOT_TOKEN:
        raise SystemExit(
            "Не задан BOT_TOKEN. Установите переменную окружения BOT_TOKEN "
            "с токеном, полученным от @BotFather."
        )

    db.init_db()

    application = Application.builder().token(BOT_TOKEN).build()

    natal_conv = ConversationHandler(
        entry_points=[
            CommandHandler("natal", natal_entry),
            CallbackQueryHandler(natal_entry_callback, pattern="^menu:natal_start$"),
        ],
        states={
            NATAL_DATETIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, natal_datetime_handler)],
            NATAL_CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, natal_city_handler)],
            NATAL_TZ: [CallbackQueryHandler(natal_tz_handler, pattern="^tz:")],
        },
        fallbacks=[CommandHandler("cancel", natal_cancel)],
    )
    application.add_handler(natal_conv)

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("sign", choose_sign_command))
    application.add_handler(CommandHandler("horoscope", horoscope_command))
    application.add_handler(CommandHandler("weekly", weekly_command))
    application.add_handler(CommandHandler("monthly", monthly_command))
    application.add_handler(CommandHandler("moon", moon_command))
    application.add_handler(CommandHandler("tarot", tarot_command))
    application.add_handler(CommandHandler("fact", fact_command))
    application.add_handler(CommandHandler("compat", compat_command))
    application.add_handler(CommandHandler("subscribe", subscribe_command))
    application.add_handler(CommandHandler("unsubscribe", unsubscribe_command))
    application.add_handler(CommandHandler("admin", admin_command))
    application.add_handler(CommandHandler("broadcast", broadcast_command))

    application.add_handler(CallbackQueryHandler(button_handler))

    signs_pattern = "^(" + "|".join(re.escape(t) for t in BUTTON_TEXT_TO_KEY.keys()) + ")$"
    application.add_handler(
        MessageHandler(filters.TEXT & filters.Regex(signs_pattern), sign_reply_button_handler)
    )

    # Проверяем подписки каждую минуту
    application.job_queue.run_repeating(check_subscriptions_job, interval=60, first=5)

    logger.info("Бот запущен")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
