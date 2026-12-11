"""The weather from Home Assistant, for turns whose words ask for it or depend on it."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import LOGGER

# Words that ask for the weather or depend on it (English, German, Italian), and the morning greetings that
# usually want a short briefing.
_WEATHER_WORDS = re.compile(
    r"\b(weather|forecast|rain\w*|snow\w*|sun(ny)?|storm\w*|wind\w*|temperature|degrees?|cold|warm|hot|"
    r"jacket|coat|umbrella|outside|wetter|regen\w*|schnee\w*|sonn\w*|temperatur|grad|kalt|hei(ss|ß)|jacke|"
    r"schirm|draussen|draußen|meteo|tempo|piov\w*|pioggia|neve|nevica|sole|freddo|caldo|gradi|ombrello|giacca|"
    r"fuori|good morning|morning briefing|guten morgen|buongiorno|what'?s (on )?today|my day)\b",
    re.IGNORECASE,
)
FORECAST_TIMEOUT = 2.0  # seconds: the turn does not wait longer for the forecast


def wants_weather(text: str) -> bool:
    """The user's words ask for, or depend on, the weather."""
    return bool(_WEATHER_WORDS.search(text or ""))


async def weather_context(hass: HomeAssistant, entity_id: str = "") -> str | None:
    """The weather now, today and tomorrow, as one note; None without a weather entity.

    Asking Hermes for the weather takes several tool steps; Home Assistant has it locally. The entity is the
    chosen one, or else the first by entity id, so a second weather integration does not swap it. A part that
    is missing says so, so Hermes does not take a gap for a forecast.
    """
    state = hass.states.get(entity_id) if entity_id else None
    if state is None:
        states = sorted(hass.states.async_all("weather"), key=lambda st: st.entity_id)
        if not states:
            return None
        state = states[0]
    if state.state in ("unavailable", "unknown"):
        return "Weather here: not available right now."
    attrs = state.attributes
    unit = attrs.get("temperature_unit", "°C")
    now = f"Weather here: {state.state.replace('-', ' ')}"
    if attrs.get("temperature") is not None:
        now += f", {attrs['temperature']} {unit} now"
    if attrs.get("wind_speed") is not None:
        now += f", wind {attrs['wind_speed']} {attrs.get('wind_speed_unit', 'km/h')}"
    parts = [now]
    forecast = await _daily_forecast(hass, state.entity_id)
    if forecast is None:
        parts.append("forecast not available")
    else:
        today = dt_util.now().date()
        by_day: dict[date, dict[str, Any]] = {}
        for entry in forecast:
            when = dt_util.parse_datetime(str(entry.get("datetime") or ""))
            if when is not None:
                by_day.setdefault(dt_util.as_local(when).date(), entry)
        for name, offset in (("today", 0), ("tomorrow", 1)):
            day = by_day.get(today + timedelta(days=offset))
            if day is None:
                parts.append(f"{name} no forecast")
                continue
            low, high = day.get("templow"), day.get("temperature")
            temps = f"{low} to {high} {unit}" if low is not None else f"up to {high} {unit}"
            line = f"{name} {str(day.get('condition', '')).replace('-', ' ')}, {temps}"
            if day.get("precipitation_probability") is not None:
                line += f", {day['precipitation_probability']} % rain"
            if day.get("precipitation"):
                line += f" ({day['precipitation']} mm)"
            parts.append(line)
    return "; ".join(parts) + "."


async def _daily_forecast(hass: HomeAssistant, entity_id: str) -> list[dict[str, Any]] | None:
    """The entity's daily forecast, or None when it cannot be had in time."""
    try:
        async with asyncio.timeout(FORECAST_TIMEOUT):
            result = await hass.services.async_call(
                "weather",
                "get_forecasts",
                {"type": "daily"},
                target={"entity_id": entity_id},
                blocking=True,
                return_response=True,
            )
    except Exception as err:
        LOGGER.debug("No daily forecast from %s: %s", entity_id, err)
        return None
    forecast = ((result or {}).get(entity_id) or {}).get("forecast")
    return [d for d in forecast if isinstance(d, dict)] if isinstance(forecast, list) else None
