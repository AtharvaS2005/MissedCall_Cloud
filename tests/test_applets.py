import io
import json
import sys
from datetime import date
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "worker"))
import applets
from gsm_guard import sanitize_and_fit_sms


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setenv("DATA_GOV_API_KEY", "test-key")
    monkeypatch.setattr(applets, "india_today", lambda: date(2026, 12, 16))


def response(data):
    return io.BytesIO(json.dumps(data).encode())


def row(market="Lasalgaon", district="Nashik", state="Maharashtra", price="1850", day="16/12/2026", **extra):
    return dict(market=market, district=district, state=state, commodity="Onion", modal_price=price, arrival_date=day, **extra)


def sms(reply):
    result = sanitize_and_fit_sms(reply)
    assert result["segments"] == 1
    assert result["units"] <= 160
    return result["text"]


@pytest.mark.parametrize("records,level,expected", [
    ([row("Pune", "Pune", price="100"), row()], "market", "Lasalgaon"),
    ([row("Pune", "Pune", price="100"), row("Pimpalgaon")], "district", "Pimpalgaon"),
    ([row("Delhi", "Delhi", "Delhi", "100"), row("Pune", "Pune")], "state", "Pune"),
    ([row("Delhi", "Delhi", "Delhi", "1700"), row("Agra", "Agra", "Uttar Pradesh", "1500"),
      row("Indore", "Indore", "Madhya Pradesh", "1600"), row("Surat", "Surat", "Gujarat", "1800")], "national", "median Rs1650"),
])
def test_daily_resolution(records, level, expected):
    with patch("urllib.request.urlopen", return_value=response({"records": records})) as opened:
        result = applets.fetch_live_agmarknet("kanda", "LASALGAON")
    assert result["resolution"] == level
    if level != "national":
        assert result["market"] == expected
    assert opened.call_count == 1
    assert opened.call_args.kwargs["timeout"] == 4
    if level == "national":
        assert [r["market"] for r in result["alternatives"]] == ["Agra", "Indore", "Delhi"]
        assert (result["national_count"], result["national_min"], result["national_max"]) == (4, "1500", "1800")
    text = sms(applets.build_deterministic_fallback_reply("MANDI", result, "en"))
    assert expected in text and "16/12/2026" in text and "AGMARKNET" in text


def test_history_capitalized_dated_and_bounded():
    old = {k.title(): v for k, v in row(day="03/11/2025").items()}
    with patch("urllib.request.urlopen", side_effect=[response({"records": [row(day="15/12/2026")]}),
                                                     response({"records": [old]})]) as opened:
        result = applets.fetch_live_agmarknet("Onion", "Lasalgaon")
    assert opened.call_count == 2
    assert all(c.kwargs["timeout"] == 4 for c in opened.call_args_list)
    query = parse_qs(urlsplit(opened.call_args.args[0].full_url).query)
    assert query["sort[Arrival_Date]"] == ["desc"]
    text = sms(applets.build_deterministic_fallback_reply("MANDI", result, "en"))
    assert "Historical" in text and "03/11/2025" in text


@pytest.mark.parametrize("bad", [[], [row(price="NaN")], [row(price="-1")], [row(day="bad")],
                                  [row(day="17/12/2026")], [row(commodity_override="unused", price=None)], [None]])
def test_invalid_records_unavailable(bad):
    with patch("urllib.request.urlopen", side_effect=[response({"records": bad}), response({"records": []})]):
        data = applets.resolve_applet_data(applets.classify_intent("KANDA LASALGAON"))
    assert data["source"] == "UNAVAILABLE"
    assert "Price unavailable, try later" in sms(applets.build_deterministic_fallback_reply("MANDI", data, "en"))


def test_network_failures_no_secret_leak():
    with patch("urllib.request.urlopen", side_effect=URLError("test-key")) as opened:
        assert applets.fetch_live_agmarknet("Onion") is None
        assert opened.call_count == 2
        with pytest.raises(applets.AgmarknetError, match="AGMARKNET unavailable") as exc:
            applets.fetch_live_agmarknet("Onion", diagnose=True)
        assert "test-key" not in str(exc.value)


def test_missing_key_no_network(monkeypatch):
    monkeypatch.setenv("DATA_GOV_API_KEY", "")
    with patch("urllib.request.urlopen") as opened:
        assert applets.fetch_live_agmarknet("Onion") is None
    opened.assert_not_called()


@pytest.mark.parametrize("alias,commodity", list(applets.COMMODITIES.items()))
@pytest.mark.parametrize("market", list(applets.MARKETS))
def test_aliases(alias, commodity, market):
    route = applets.classify_intent(f"{alias.lower()} {market.lower()}")
    assert route["intent"] == "MANDI"
    assert route["params"] == {"commodity": commodity, "market": market}
    assert route["ttl_seconds"] == 21600


def test_routing_and_unicode_cache():
    for command in ("mausam pune", "HAVAMAN PUNE", "WEATHER   pune", " weather pune? "):
        route = applets.classify_intent(command)
        assert route["intent"] == "WEATHER"
        assert route["ttl_seconds"] == 10800
        assert route["cache_pk"] == applets.classify_intent("WEATHER PUNE")["cache_pk"]
    assert applets.classify_intent("2")["intent"] == "WEATHER"
    assert applets.classify_intent("3")["intent"] == "ASK"
    assert applets.classify_intent("rail vashi")["intent"] == "RAIL"
    assert applets.classify_intent("weather nashik")["intent"] == "WEATHER"
    assert applets.classify_intent("scholarships in Pune")["intent"] == "ASK"
    assert applets.classify_intent("काय")["cache_pk"] != applets.classify_intent("कसे")["cache_pk"]
    assert applets.classify_intent("a" * 100 + "b")["cache_pk"] != applets.classify_intent("a" * 100 + "c")["cache_pk"]
    help_text = applets.resolve_applet_data(applets.classify_intent("HELP"))["reply"]
    assert "RAIL" not in help_text and "PANI" not in help_text
    for command in ("RAIL CENTRAL", "PANI WARD 4"):
        data = applets.resolve_applet_data(applets.classify_intent(command))
        assert data["source"] == "UNAVAILABLE"
        sms(data["reply"])


def test_apmc_alias_and_midnight_cache(monkeypatch):
    assert applets.canonical_market("Lasalgaon APMC") == "Lasalgaon"
    before = applets.classify_intent("WEATHER PUNE")["cache_pk"]
    monkeypatch.setattr(applets, "india_today", lambda: date(2026, 12, 17))
    assert before != applets.classify_intent("WEATHER PUNE")["cache_pk"]


def forecast(prob=70):
    return {"daily": {"time": ["2026-12-16", "2026-12-17", "2026-12-18"],
        "precipitation_probability_max": [0, prob, 10], "precipitation_sum": [0, 12, 0],
        "temperature_2m_max": [30, 29, 30], "temperature_2m_min": [15, 15, 16]}}


@pytest.mark.parametrize("prob,avoid", [(70, True), (60, True), (59, False)])
def test_weather(prob, avoid):
    geo = {"results": [{"name": "Lasalgaon", "country_code": "IN", "latitude": 20.1, "longitude": 74.2}]}
    with patch("urllib.request.urlopen", side_effect=[response(geo), response(forecast(prob))]) as opened:
        result = applets.get_weather("Lasalgaon")
    assert opened.call_count == 2
    assert all(c.kwargs["timeout"] == 4 for c in opened.call_args_list)
    assert ("Avoid spraying" in result["reply"]) == avoid
    assert "Open-Meteo" in sms(result["reply"])


@pytest.mark.parametrize("bad", [{}, {"results": []}, {"results": [{"country_code": "US"}]}])
def test_weather_missing_location(bad):
    with patch("urllib.request.urlopen", return_value=response(bad)):
        assert applets.get_weather("unknown")["source"] == "UNAVAILABLE"


@pytest.mark.parametrize("value", [None, "NaN", -1, 101])
def test_weather_invalid_probability(value):
    geo = {"results": [{"name": "Pune", "country_code": "IN", "latitude": 18, "longitude": 73}]}
    with patch("urllib.request.urlopen", side_effect=[response(geo), response(forecast(value))]):
        assert applets.get_weather("Pune")["source"] == "UNAVAILABLE"


def test_data_entry_errors_are_ignored():
    records = [row("Pune(Pimpri)", "Pune", price="8"), row("Agra", "Agra", "Uttar Pradesh", "4000"),
               row("Indore", "Indore", "Madhya Pradesh", "4200"), row("Surat", "Surat", "Gujarat", "3900")]
    with patch("urllib.request.urlopen", return_value=response({"records": records})):
        result = applets.fetch_live_agmarknet("kanda", "LASALGAON")
    assert result["resolution"] == "national" and result["national_min"] == "3900"
