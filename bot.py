"""
Телеграм-бот «Гороскоп и Астрология».

Функции:
- выбор знака зодиака;
- гороскоп на сегодня по запросу;
- подписка на ежедневную рассылку гороскопа в выбранное время;
- отписка от рассылки.

Запуск:
    export BOT_TOKEN="ваш_токен_от_BotFather"
    python bot.py
"""

import logging
import os
import re
from datetime import datetime, time as dt_time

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
    MessageHandler,
    filters,
)

import database as db
from horoscope_api import BUTTON_TEXT_TO_KEY, ZODIAC_SIGNS, get_daily_horoscope, sign_ru_name

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")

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
        [InlineKeyboardButton("♻️ Сменить знак зодиака", callback_data="menu:change_sign")],
        [InlineKeyboardButton("🔔 Подписаться на рассылку", callback_data="menu:subscribe")],
        [InlineKeyboardButton("🔕 Отписаться от рассылки", callback_data="menu:unsubscribe")],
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


# ---------- Команды ----------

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
        # Клавиатура со знаками остаётся снизу постоянно — можно в любой момент
        # нажать другой знак, чтобы сразу получить по нему гороскоп
        await update.message.reply_text(
            "Также можно выбрать знак кнопкой снизу 👇", reply_markup=signs_reply_keyboard()
        )
    else:
        text = (
            "Привет! 🌌 Я бот-астролог.\n\n"
            "Я умею присылать ежедневный гороскоп по вашему знаку зодиака "
            "и подписывать вас на регулярную рассылку в удобное время.\n\n"
            "Выберите свой знак зодиака кнопкой снизу 👇"
        )
        await update.message.reply_text(text, reply_markup=signs_reply_keyboard())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 <b>Команды бота</b>\n\n"
        "/start — главное меню\n"
        "/horoscope — гороскоп на сегодня\n"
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
    chat_id = update.effective_chat.id
    user = db.get_user(chat_id)
    if not user or not user["zodiac_sign"]:
        await update.message.reply_text(
            "Сначала выберите знак зодиака:", reply_markup=signs_keyboard()
        )
        return
    await send_horoscope_text(update.effective_chat.id, user["zodiac_sign"], context)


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


# ---------- Нажатие на кнопку знака зодиака (постоянная клавиатура) ----------

async def sign_reply_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Срабатывает, когда пользователь нажимает кнопку знака зодиака внизу экрана —
    сразу сохраняет знак и присылает гороскоп на сегодня по этому знаку."""
    chat_id = update.effective_chat.id
    sign_key = BUTTON_TEXT_TO_KEY[update.message.text]
    db.upsert_user(chat_id, update.effective_user.username if update.effective_user else None)
    db.set_zodiac_sign(chat_id, sign_key)
    await send_horoscope_text(chat_id, sign_key, context)


# ---------- Обработка нажатий на кнопки ----------

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    data = query.data

    if data.startswith("sign:"):
        sign_key = data.split(":", 1)[1]
        db.upsert_user(chat_id, query.from_user.username if query.from_user else None)
        db.set_zodiac_sign(chat_id, sign_key)
        await query.edit_message_text(
            f"Отлично! Ваш знак — {sign_ru_name(sign_key)} ✅\n\nЧто дальше?",
        )
        await context.bot.send_message(
            chat_id, "Выберите действие:", reply_markup=main_menu_keyboard()
        )

    elif data == "menu:today":
        user = db.get_user(chat_id)
        if user and user["zodiac_sign"]:
            await send_horoscope_text(chat_id, user["zodiac_sign"], context)
        else:
            await context.bot.send_message(
                chat_id, "Сначала выберите знак зодиака:", reply_markup=signs_keyboard()
            )

    elif data == "menu:change_sign":
        await context.bot.send_message(
            chat_id, "Выберите свой знак зодиака кнопкой снизу 👇", reply_markup=signs_reply_keyboard()
        )

    elif data == "menu:subscribe":
        user = db.get_user(chat_id)
        if user and user["zodiac_sign"]:
            await context.bot.send_message(
                chat_id,
                "В какое время присылать вам гороскоп каждый день?",
                reply_markup=time_keyboard(),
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
        await query.edit_message_text(
            f"Готово! 🔔 Буду присылать гороскоп каждый день в {hour:02d}:00."
        )


# ---------- Отправка гороскопа ----------

async def send_horoscope_text(chat_id: int, sign_key: str, context: ContextTypes.DEFAULT_TYPE):
    result = await get_daily_horoscope(sign_key)
    header = f"{sign_ru_name(sign_key)} — гороскоп на {datetime.now().strftime('%d.%m.%Y')}\n\n"
    footer = "" if result.source == "api" else "\n\n<i>(офлайн-режим: внешний сервис временно недоступен)</i>"
    await context.bot.send_message(
        chat_id, header + result.text + footer, parse_mode=ParseMode.HTML
    )


# ---------- Плановая рассылка ----------

async def check_subscriptions_job(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    for user in db.get_subscribed_users():
        if user["send_hour"] == now.hour and now.minute == user["send_minute"]:
            if user["last_sent_date"] == today_str:
                continue
            try:
                await send_horoscope_text(user["chat_id"], user["zodiac_sign"], context)
                db.mark_sent_today(user["chat_id"], today_str)
            except Exception as exc:
                logger.warning("Не удалось отправить гороскоп %s: %s", user["chat_id"], exc)


# ---------- Точка входа ----------

def main():
    if not BOT_TOKEN:
        raise SystemExit(
            "Не задан BOT_TOKEN. Установите переменную окружения BOT_TOKEN "
            "с токеном, полученным от @BotFather."
        )

    db.init_db()

    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("sign", choose_sign_command))
    application.add_handler(CommandHandler("horoscope", horoscope_command))
    application.add_handler(CommandHandler("subscribe", subscribe_command))
    application.add_handler(CommandHandler("unsubscribe", unsubscribe_command))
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
