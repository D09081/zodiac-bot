"""
«Лёгкая» натальная карта — Солнце, Луна и Асцендент, посчитанные по
упрощённым астрономическим формулам на чистом Python (без тяжёлых
библиотек вроде pyswisseph, которые сложно гарантированно собрать на
бесплатном хостинге).

Точность:
- Солнце — практически точно (± несколько угловых минут);
- Луна — приблизительно (± 1-2°, обычно достаточно для определения знака);
- Асцендент — приблизительно, чувствителен к точности времени и часового
  пояса рождения; при неизвестном времени рождения не считается вообще.

Геокодирование города выполняется через открытый бесплатный сервис
Nominatim (OpenStreetMap), без ключа.
"""

import math
from datetime import datetime, timedelta

import httpx

from horoscope_api import ZODIAC_SIGNS

_SIGN_ORDER = list(ZODIAC_SIGNS.keys())  # aries..pisces, начиная с 0°

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
# Nominatim требует указывать осмысленный User-Agent в запросах
_HEADERS = {"User-Agent": "zodiac-horoscope-telegram-bot/1.0"}


async def geocode_city(city: str) -> dict | None:
    """Возвращает {'lat': ..., 'lon': ..., 'display_name': ...} или None,
    если город не найден."""
    params = {"q": city, "format": "json", "limit": 1}
    async with httpx.AsyncClient(timeout=8.0, headers=_HEADERS) as client:
        resp = await client.get(NOMINATIM_URL, params=params)
        resp.raise_for_status()
        results = resp.json()
    if not results:
        return None
    item = results[0]
    return {
        "lat": float(item["lat"]),
        "lon": float(item["lon"]),
        "display_name": item.get("display_name", city),
    }


def _julian_day(dt_utc: datetime) -> float:
    y, m = dt_utc.year, dt_utc.month
    d = dt_utc.day + (dt_utc.hour + dt_utc.minute / 60 + dt_utc.second / 3600) / 24
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + b - 1524.5


def _sign_from_longitude(lon_deg: float) -> str:
    lon_deg %= 360
    index = int(lon_deg // 30) % 12
    return _SIGN_ORDER[index]


def sun_longitude(dt_utc: datetime) -> float:
    """Эклиптическая долгота Солнца (упрощённая формула, точность в пределах
    угловых минут — этого достаточно для определения знака)."""
    d = _julian_day(dt_utc) - 2451545.0
    g = math.radians((357.529 + 0.98560028 * d) % 360)
    q = (280.459 + 0.98564736 * d) % 360
    return (q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) % 360


def moon_longitude(dt_utc: datetime) -> float:
    """Эклиптическая долгота Луны (упрощённая формула Пола Шлитера —
    точность около 1°, чего почти всегда достаточно, чтобы определить
    знак; вблизи границы знаков возможна ошибка)."""
    d = _julian_day(dt_utc) - 2451545.0
    l = (218.316 + 13.176396 * d) % 360
    m = math.radians((134.963 + 13.064993 * d) % 360)
    return (l + 6.289 * math.sin(m)) % 360


def ascendant_longitude(dt_utc: datetime, lat: float, lon_east: float) -> float:
    """Эклиптическая долгота Асцендента. Требует точного времени и
    координат — при неизвестном времени рождения использовать нельзя."""
    jd = _julian_day(dt_utc)
    t = (jd - 2451545.0) / 36525.0
    gmst_deg = (
        280.46061837
        + 360.98564736629 * (jd - 2451545.0)
        + 0.000387933 * t**2
        - (t**3) / 38710000
    ) % 360
    lst_deg = (gmst_deg + lon_east) % 360
    eps_deg = 23.4392911 - 0.0130042 * t

    ramc = math.radians(lst_deg)
    eps = math.radians(eps_deg)
    lat_rad = math.radians(lat)

    y = math.cos(ramc)
    x = -(math.sin(eps) * math.tan(lat_rad) + math.cos(eps) * math.sin(ramc))
    asc = math.degrees(math.atan2(y, x)) % 360
    return asc


def build_natal_reading(
    birth_date: str,
    birth_time: str | None,
    lat: float,
    lon: float,
    utc_offset: float,
) -> dict:
    """birth_date — 'ДД.ММ.ГГГГ', birth_time — 'ЧЧ:ММ' или None.
    Возвращает словарь со знаками Солнца, Луны и (если известно время)
    Асцендента, плюс признак известности времени."""
    day, month, year = (int(x) for x in birth_date.split("."))
    if birth_time:
        hour, minute = (int(x) for x in birth_time.split(":"))
        time_known = True
    else:
        hour, minute = 12, 0  # полдень — нейтральное допущение, если время неизвестно
        time_known = False

    local_dt = datetime(year, month, day, hour, minute)
    utc_dt = local_dt - timedelta(hours=utc_offset)

    sun_sign = _sign_from_longitude(sun_longitude(utc_dt))
    moon_sign = _sign_from_longitude(moon_longitude(utc_dt))

    result = {"sun_sign": sun_sign, "moon_sign": moon_sign, "time_known": time_known}

    if time_known:
        asc_sign = _sign_from_longitude(ascendant_longitude(utc_dt, lat, lon))
        result["ascendant_sign"] = asc_sign

    return result
