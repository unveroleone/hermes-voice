"""The weather note: when a turn gets it, and what it says."""

from __future__ import annotations

from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.hermes_voice.const import CONF_SEND_TIME, CONF_SEND_WEATHER, CONF_WEATHER_ENTITY
from custom_components.hermes_voice.weather import wants_weather, weather_context

from .conftest import reply
from .test_conversation import CHAT, _chat_calls, _say, _setup

FORECAST = [
    {
        "datetime": "2026-12-11T11:00:00+00:00",
        "condition": "rainy",
        "templow": 2,
        "temperature": 7,
        "precipitation_probability": 80,
        "precipitation": 4.5,
    },
    {"datetime": "2026-12-12T11:00:00+00:00", "condition": "partlycloudy", "templow": 0, "temperature": 5},
]


def _weather(hass: HomeAssistant, entity_id: str = "weather.home", state: str = "rainy") -> None:
    hass.states.async_set(
        entity_id,
        state,
        {"temperature": 6, "temperature_unit": "°C", "wind_speed": 12, "wind_speed_unit": "km/h"},
    )


def _forecasts(hass: HomeAssistant, forecast: list[dict[str, Any]] | None = FORECAST) -> list[ServiceCall]:
    calls: list[ServiceCall] = []

    async def handle(call: ServiceCall) -> dict[str, Any]:
        calls.append(call)
        ids = call.data["entity_id"]
        return {eid: {"forecast": forecast} for eid in ([ids] if isinstance(ids, str) else ids)}

    hass.services.async_register("weather", "get_forecasts", handle, supports_response=SupportsResponse.ONLY)
    return calls


@pytest.mark.parametrize(
    ("text", "wanted"),
    [
        ("What's the weather like?", True),
        ("Do I need an umbrella today?", True),
        ("Brauche ich eine Jacke?", True),
        ("Piove domani?", True),
        ("Regnet es morgen?", True),
        ("Ist es windig?", True),
        ("Open the window.", False),
        ("Good morning", True),
        ("Turn on the kitchen light.", False),
        ("Play some music.", False),
    ],
)
def test_wants_weather(text: str, wanted: bool) -> None:
    """Weather words in English, German and Italian; other requests get no weather note."""
    assert wants_weather(text) is wanted


async def test_weather_note(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Now, today and tomorrow in one line, from the first weather entity."""
    freezer.move_to("2026-12-11T08:00:00+00:00")
    await hass.config.async_set_time_zone("UTC")
    _weather(hass, "weather.zeta")
    _weather(hass, "weather.alpha", "sunny")
    calls = _forecasts(hass)
    note = await weather_context(hass)
    assert note == (
        "Weather here: sunny, 6 °C now, wind 12 km/h; today rainy, 2 to 7 °C, 80 % rain (4.5 mm); "
        "tomorrow partlycloudy, 0 to 5 °C."
    )
    assert calls[0].data["entity_id"] in ("weather.alpha", ["weather.alpha"])


async def test_weather_note_chosen_entity_and_gaps(hass: HomeAssistant) -> None:
    """The chosen entity wins; a missing forecast is said, not left out."""
    _weather(hass, "weather.alpha", "sunny")
    _weather(hass, "weather.zeta", "cloudy")
    _forecasts(hass, forecast=None)
    assert await weather_context(hass, "weather.zeta") == (
        "Weather here: cloudy, 6 °C now, wind 12 km/h; forecast not available."
    )


async def test_weather_note_dates_west_of_utc(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Date-only and zoneless forecast times are local days: west of UTC they must not slip a day back."""
    await hass.config.async_set_time_zone("America/New_York")
    freezer.move_to("2026-12-11T15:00:00+00:00")  # 10:00 in New York
    hass.states.async_set("weather.home", "rainy", {"temperature_unit": "°F", "precipitation_unit": "in"})
    _forecasts(
        hass,
        [
            {"datetime": "2026-12-11", "condition": "rainy", "temperature": 45, "precipitation": 0.3},
            {"datetime": "2026-12-12T00:00:00", "condition": None, "templow": 30, "temperature": None},
        ],
    )
    assert await weather_context(hass) == (
        "Weather here: rainy; today rainy, up to 45 °F (0.3 in); tomorrow."
    )


async def test_weather_note_chosen_entity_missing(hass: HomeAssistant) -> None:
    """A chosen entity that is gone is reported as not available, not swapped for another place."""
    _weather(hass, "weather.elsewhere", "sunny")
    _forecasts(hass)
    assert await weather_context(hass, "weather.gone") == "Weather here: not available right now."


async def test_weather_note_unavailable_and_none(hass: HomeAssistant) -> None:
    """No weather entity: no note. An unavailable one says so."""
    assert await weather_context(hass) is None
    _weather(hass, state="unavailable")
    assert await weather_context(hass) == "Weather here: not available right now."


@pytest.mark.parametrize("on", [True, False])
async def test_weather_note_sent(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, on: bool) -> None:
    """A weather question gets the note before the words; the option turns it off."""
    _weather(hass)
    _forecasts(hass)
    await _setup(
        hass, aioclient_mock, {CONF_SEND_TIME: False, CONF_SEND_WEATHER: on, CONF_WEATHER_ENTITY: ""}
    )
    aioclient_mock.post(CHAT, json=reply("Take an umbrella."))
    await _say(hass, "Do I need an umbrella?")
    await _say(hass, "Turn on the light.")
    (first, _), (second, _) = _chat_calls(aioclient_mock)
    assert first["messages"][-1]["content"].startswith("[Weather here: rainy") is on
    assert second["messages"][-1]["content"] == "Turn on the light."
