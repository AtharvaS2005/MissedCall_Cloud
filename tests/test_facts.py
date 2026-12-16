import json
from unittest.mock import patch

import pytest

from fakes import FakeTable, load

load("gsm_guard", "src/worker/gsm_guard.py")
load("community", "src/worker/community.py")
facts = load("facts", "src/worker/facts.py")
understand = load("understand", "src/worker/understand.py")
from gsm_guard import measure_raw_sms  # noqa: E402


def one_sms(text):
    return measure_raw_sms(text + " -MCC")["segments"] == 1


def aqi_row(city, station, pollutant, value, state="Maharashtra"):
    return {"city": city, "state": state, "station": station, "pollutant_id": pollutant,
            "avg_value": str(value), "last_update": "16-12-2026 11:00:00"}


THANE = [aqi_row("Thane", "Upvan", p, v) for p, v in (("PM2.5", 78), ("PM10", 92), ("NO2", 16), ("OZONE", 26))] + \
        [aqi_row("Thane", "Kasarvadavali", p, v) for p, v in (("PM2.5", 140), ("PM10", 118), ("SO2", 5))] + \
        [aqi_row("Thane", "Broken", p, v) for p, v in (("PM2.5", "NA"), ("NO2", 900))]


def fake_fetch(filters, fields=None, limit=200):
    if fields == "city":
        return [{"city": c} for c in ("Thane", "Nashik", "Mira-Bhayandar")]
    return THANE if filters.get("city") == "Thane" else []


def test_city_aqi_uses_cpcb_method():
    info = facts.city_aqi(THANE)
    # Upvan AQI 92 (PM10), Kasarvadavali 140 (PM2.5); Broken has <3 valid pollutants and is ignored.
    assert info["stations"] == 2 and info["aqi"] == 140 and info["category"] == "Moderate"


@pytest.mark.parametrize("text", ["hava thane", "HAVA THANE", "ठाणे हवा कशी आहे", "thane aqi", "pradushan thane", "hava thaane"])
def test_air_quality_any_wording(text):
    with patch.object(facts, "fetch_aqi_rows", side_effect=fake_fetch):
        out = facts.handle(FakeTable(), text)
    assert out["intent"] == "AIR" and out["reply"].startswith("Thane air 16-12 11:00: Moderate (AQI 140, PM2.5)")
    assert one_sms(out["reply"]), out["reply"]


def test_air_quality_cached_and_unknown_city():
    t = FakeTable()
    with patch.object(facts, "fetch_aqi_rows", side_effect=fake_fetch) as fetch:
        facts.handle(t, "hava thane")
        calls = fetch.call_count
        facts.handle(t, "HAVA THANE")
        assert fetch.call_count == calls  # second answer from the 30-minute cache
        assert "No govt air monitor found for Wagholi" in facts.handle(t, "hava wagholi")["reply"]


@pytest.mark.parametrize("text,expected", [
    ("soyabean msp", "MSP 2026-27 Soybean: Rs5708/qtl"),
    ("MSP KAPUS", "MSP 2026-27 Cotton: Medium staple Rs8267, Long staple Rs8667/qtl"),
    ("हमीभाव तूर", "MSP 2026-27 Tur: Rs8450/qtl"),
    ("gehu ka msp kitna hai", "MSP RMS 2027-28 Wheat: Rs2610/qtl"),
    ("msp harbhara", "MSP RMS 2027-28 Gram: Rs5958/qtl"),
    ("MSP", "MSP: send crop name"),
])
def test_msp(text, expected):
    out = facts.handle(FakeTable(), text)
    assert out["intent"] == "MSP" and out["reply"].startswith(expected), out["reply"]
    assert one_sms(out["reply"]), out["reply"]


@pytest.mark.parametrize("text,expected", [
    ("utpanna dakhla", "Income certificate"),
    ("उत्पन्नाचा दाखला कसा काढायचा", "Income certificate"),
    ("income certificate kaise banaye", "Income certificate"),
    ("जातीचा दाखला", "Caste cert"),
    ("caste certificate", "Caste cert"),
    ("rahivasi dakhla", "Domicile certificate"),
    ("non creamy layer certificate", "Non-creamy layer"),
    ("jeshtha nagrik dakhla", "Senior citizen cert"),
    ("janma dakhla", "Birth cert"),
    ("naya ration card kaise banaye", "New ration card"),
    ("ration card me naam jodna hai", "Add a name to ration card"),
    ("dakhla", "Which certificate?"),
])
def test_certificates(text, expected):
    out = facts.handle(FakeTable(), text)
    assert out["intent"] == "CERTIFICATE" and out["reply"].startswith(expected), (text, out["reply"])


def test_every_fixed_reply_fits_one_sms():
    replies = [c["reply"] for c in facts.CERTS["services"]] + [facts.CERTS["menu"], understand.MENU,
                                                                  *understand.SUBMENU.values()]
    replies += [facts.msp_reply([a]) for c in facts.MSP["crops"] for a in c["aliases"][:1]]
    for r in replies:
        assert one_sms(r), r


@pytest.mark.parametrize("text", ["KANDA LASALGAON", "MAUSAM NASHIK", "pension kaise milega", "ration card kaise milega",
                                  "wagle pani nahi", "SOS", "hawaman nashik"])
def test_leaves_other_questions_alone(text):
    assert facts.handle(FakeTable(), text) is None


def test_locality_uses_city_monitors():
    with patch.object(facts, "fetch_aqi_rows", side_effect=fake_fetch):
        reply = facts.handle(FakeTable(), "hava wagle")["reply"]
    assert reply.startswith("Wagle (Thane) air 16-12 11:00: Moderate") and one_sms(reply)
    with patch.object(facts, "fetch_aqi_rows", side_effect=fake_fetch):
        assert facts.handle(FakeTable(), "वागळे हवा")["reply"].startswith("Wagle (Thane) air")


def test_missed_call_repeats_air_quality(monkeypatch):
    import json as _json
    worker = load("worker_app_f", "src/worker/app.py")
    table, sent = FakeTable(), []
    monkeypatch.setattr(worker, "ddb", table)
    monkeypatch.setattr(worker, "dispatch_sms", lambda p, m, textbee_test=False: sent.append(m) or "SENT")
    monkeypatch.setattr(worker.facts, "fetch_aqi_rows", fake_fetch)
    phone = "+919811111111"
    for i, job in enumerate([{"text": "hava thane", "channel": "SMS"}, {"text": "", "channel": "MISSED_CALL", "missedcall_id": "mc1"}]):
        job.update({"trace_id": f"t{i}", "phone": phone, "textbee_sms_id": f"s{i}"} if "missedcall_id" not in job else {"trace_id": f"t{i}", "phone": phone})
        worker.handler({"Records": [{"body": _json.dumps(job)}]}, None)
    assert len(sent) == 2 and sent[1].startswith("Thane air")
