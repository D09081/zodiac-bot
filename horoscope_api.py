"""
Работа со знаками зодиака и получение гороскопа из открытых API.

Используем связку из двух открытых источников (без обязательного платного ключа):
1. https://freehoroscopeapi.com  — основной источник (daily/weekly/monthly, JSON, без ключа)
2. https://aztro.sameerkumar.website — резервный источник (POST, без ключа)

Если оба недоступны — бот отдаёт локальный аккуратный текст-заглушку,
чтобы пользователь не остался без ответа.
"""

import random
import re
from dataclasses import dataclass

import httpx

MYMEMORY_MAX_CHARS = 480  # у MyMemory жёсткий лимит 500 символов на запрос, берём с запасом

# Порядок: ключ -> (русское имя, английское имя для API, эмодзи)
ZODIAC_SIGNS: dict[str, tuple[str, str, str]] = {
    "aries": ("Овен", "aries", "♈"),
    "taurus": ("Телец", "taurus", "♉"),
    "gemini": ("Близнецы", "gemini", "♊"),
    "cancer": ("Рак", "cancer", "♋"),
    "leo": ("Лев", "leo", "♌"),
    "virgo": ("Дева", "virgo", "♍"),
    "libra": ("Весы", "libra", "♎"),
    "scorpio": ("Скорпион", "scorpio", "♏"),
    "sagittarius": ("Стрелец", "sagittarius", "♐"),
    "capricorn": ("Козерог", "capricorn", "♑"),
    "aquarius": ("Водолей", "aquarius", "♒"),
    "pisces": ("Рыбы", "pisces", "♓"),
}


def sign_ru_name(sign_key: str) -> str:
    ru, _, emoji = ZODIAC_SIGNS[sign_key]
    return f"{emoji} {ru}"


# Текст кнопки ("♈ Овен") -> ключ знака ("aries"), для обработки нажатий
# на кнопки постоянной клавиатуры (ReplyKeyboardMarkup)
BUTTON_TEXT_TO_KEY: dict[str, str] = {
    f"{emoji} {ru}": key for key, (ru, _, emoji) in ZODIAC_SIGNS.items()
}


_FALLBACK_PHRASES = [
    "Сегодня хороший день, чтобы довести до конца то, что давно откладывали.",
    "Звёзды советуют прислушаться к интуиции — она сегодня особенно точна.",
    "День располагает к общению: важный разговор может изменить планы на неделю.",
    "Хороший момент для финансовых решений, но не спешите — взвесьте детали.",
    "Энергии сегодня много: направьте её в то, что давно хотели начать.",
    "Небольшая пауза пойдёт на пользу — не пытайтесь успеть всё и сразу.",
]


@dataclass
class HoroscopeResult:
    text: str
    source: str  # "api" или "fallback"


async def _try_freehoroscopeapi(sign_en: str, period: str = "daily") -> str | None:
    url = f"https://freehoroscopeapi.com/api/v1/get-horoscope/{period}?sign={sign_en}"
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        data = resp.json()
        return data.get("data", {}).get("horoscope")


async def _try_aztro(sign_en: str) -> str | None:
    # aztro — открытый API, принимающий POST-запросы без ключа
    url = f"https://aztro.sameerkumar.website/?sign={sign_en}&day=today"
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.post(url)
        resp.raise_for_status()
        data = resp.json()
        return data.get("description")


def _split_into_chunks(text: str, max_chars: int = MYMEMORY_MAX_CHARS) -> list[str]:
    """Режет текст на части не длиннее max_chars, стараясь резать по границе
    предложений, чтобы не ломать перевод посреди фразы."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            # если само предложение длиннее лимита — режем его жёстко по символам
            if len(sentence) > max_chars:
                for i in range(0, len(sentence), max_chars):
                    chunks.append(sentence[i : i + max_chars])
                current = ""
            else:
                current = sentence
    if current:
        chunks.append(current)
    return chunks


async def _translate_chunk(client: httpx.AsyncClient, text: str) -> str:
    url = "https://api.mymemory.translated.net/get"
    params = {"q": text, "langpair": "en|ru"}
    resp = await client.get(url, params=params)
    resp.raise_for_status()
    data = resp.json()
    translated = data.get("responseData", {}).get("translatedText")
    return translated or text


async def _translate_to_ru(text: str) -> str:
    """Переводит текст на русский через открытый бесплатный API MyMemory
    (без ключа, без регистрации). У MyMemory лимит 500 символов на один
    запрос, поэтому длинный текст режется на части и переводится по кускам,
    после чего части склеиваются обратно. Если перевод недоступен —
    возвращает исходный текст без изменений."""
    chunks = _split_into_chunks(text)
    async with httpx.AsyncClient(timeout=8.0) as client:
        translated_chunks = []
        for chunk in chunks:
            translated_chunks.append(await _translate_chunk(client, chunk))
    return " ".join(translated_chunks)


PERIOD_RU = {"daily": "сегодня", "weekly": "эту неделю", "monthly": "этот месяц"}


async def get_horoscope(sign_key: str, period: str = "daily") -> HoroscopeResult:
    """Возвращает гороскоп на день/неделю/месяц для знака зодиака, уже
    переведённый на русский язык. На daily-период есть резервный источник
    (aztro), у weekly/monthly резерв — только локальный текст-заглушка,
    так как aztro периодов не поддерживает."""
    _, sign_en, _ = ZODIAC_SIGNS[sign_key]

    fetchers = [lambda: _try_freehoroscopeapi(sign_en, period)]
    if period == "daily":
        fetchers.append(lambda: _try_aztro(sign_en))

    for fetcher in fetchers:
        try:
            text = await fetcher()
            if text:
                try:
                    text = await _translate_to_ru(text)
                except Exception:
                    pass  # если перевод не удался — отдаём английский текст, не падаем
                return HoroscopeResult(text=text, source="api")
        except Exception:
            continue

    # Резервный вариант — короткий, но осмысленный текст на русском
    phrase = random.choice(_FALLBACK_PHRASES)
    return HoroscopeResult(text=phrase, source="fallback")


async def get_daily_horoscope(sign_key: str) -> HoroscopeResult:
    """Совместимость со старым названием — гороскоп на сегодня."""
    return await get_horoscope(sign_key, "daily")
