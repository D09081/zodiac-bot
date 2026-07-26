"""
Работа со знаками зодиака и получение гороскопа из открытых API.

Используем связку из двух открытых источников (без обязательного платного ключа):
1. https://freehoroscopeapi.com  — основной источник (daily/weekly/monthly, JSON, без ключа)
2. https://aztro.sameerkumar.website — резервный источник (POST, без ключа)

Если оба недоступны — бот отдаёт локальный аккуратный текст-заглушку,
чтобы пользователь не остался без ответа.
"""

import random
from dataclasses import dataclass

import httpx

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


async def _try_freehoroscopeapi(sign_en: str) -> str | None:
    url = f"https://freehoroscopeapi.com/api/v1/get-horoscope/daily?sign={sign_en}"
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


async def get_daily_horoscope(sign_key: str) -> HoroscopeResult:
    """Возвращает гороскоп на сегодня для знака зодиака (текст на английском API переводится не будет,
    большинство открытых API отдают текст на английском — при необходимости можно прогнать через
    переводчик; здесь для простоты и надёжности используется собственный резервный текст на русском,
    если источники недоступны или отдают только английский текст)."""
    _, sign_en, _ = ZODIAC_SIGNS[sign_key]

    for fetcher in (_try_freehoroscopeapi, _try_aztro):
        try:
            text = await fetcher(sign_en)
            if text:
                return HoroscopeResult(text=text, source="api")
        except Exception:
            continue

    # Резервный вариант — короткий, но осмысленный текст на русском
    phrase = random.choice(_FALLBACK_PHRASES)
    return HoroscopeResult(text=phrase, source="fallback")
