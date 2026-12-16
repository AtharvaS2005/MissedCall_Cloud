import json

import pytest

from fakes import FakeTable, load

load("gsm_guard", "src/worker/gsm_guard.py")
community = load("community", "src/worker/community.py")
understand = load("understand", "src/worker/understand.py")
worker = load("worker_app_c", "src/worker/app.py")
from gsm_guard import measure_raw_sms  # noqa: E402

A, B, C = "+919800000001", "+919800000002", "+919800000003"


@pytest.mark.parametrize("text,kind,mode,status,area", [
    ("wagle pani nahi aaya", "WATER", "REPORT", "NONE", "Wagle"),
    ("WAGLE PANI NAHI", "WATER", "REPORT", "NONE", "Wagle"),
    ("पाणी नाही वागळे", "WATER", "REPORT", "NONE", "Vagale"),
    ("no water in kopri since morning", "WATER", "REPORT", "NONE", "Kopri"),
    ("kopri me pani kam aa raha hai", "WATER", "REPORT", "LOW", "Kopri Aa Raha"),
    ("pani ganda aa raha naupada", "WATER", "REPORT", "DIRTY", "Aa Raha Naupada"),
    ("wagle pani aala", "WATER", "REPORT", "OK", "Wagle"),
    ("pani wagle?", "WATER", "QUERY", None, "Wagle"),
    ("wagle pani aaya kya", "WATER", "QUERY", "OK", "Wagle"),
    ("PANI WAGLE", "WATER", "QUERY", None, "Wagle"),
    ("central train late 20", "TRAIN", "REPORT", "LATE", "Central line"),
    ("लोकल १५ मिनिट उशीर सेंट्रल", "TRAIN", "REPORT", "LATE", "Central line"),
    ("harbour cancel", "TRAIN", "REPORT", "CANCEL", "Harbour line"),
    ("RAIL CENTRAL", "TRAIN", "QUERY", None, "Central line"),
    ("western local kaisa hai?", "TRAIN", "QUERY", None, "Western line"),
])
def test_parse_real_world_messages(text, kind, mode, status, area):
    p = community.parse(text)
    assert (p["kind"], p["mode"], p["area"]) == (kind, mode, area)
    if mode == "REPORT":
        assert p["status"] == status


@pytest.mark.parametrize("text", ["KANDA LASALGAON", "kanda bhav local market", "baarish ka pani kab", "pension kaise milega", "SOS"])
def test_not_reports(text):
    assert community.parse(text) is None


def test_spelling_and_script_share_one_area():
    assert community.skeleton("Wagle") == community.skeleton("wagale") == community.skeleton("वागळे")
    assert community.skeleton("Thane") == community.skeleton("ठाणे")
    assert community.skeleton("Kopri") == community.skeleton("कोपरी")
    assert community.skeleton("Wagle") == community.skeleton(community.to_latin("वागळे"))
    assert community.to_latin("वागळे") == "Vagale" and community.to_latin("ठाणे") == "Thane"


def test_corroboration_needs_two_different_people():
    t, now = FakeTable(), 1_800_000_000
    out = community.handle(t, A, "wagle pani nahi", now=now)
    assert "Recorded Wagle: no water. 1 report" in out["reply"]
    community.handle(t, A, "wagle pani nahi", now=now + 60)  # same person again does not count twice
    assert "1 person reported no water" in community.handle(t, C, "pani wagle?", now=now + 90)["reply"]
    community.handle(t, B, "पाणी नाही वागळे", now=now + 120)
    reply = community.handle(t, C, "PANI WAGLE", now=now + 180)["reply"]
    assert "no water, reported by 2 people" in reply and "Unverified" in reply


def test_reports_expire():
    t, now = FakeTable(), 1_800_000_000
    community.handle(t, A, "wagle pani nahi", now=now)
    community.handle(t, B, "wagle pani nahi", now=now)
    assert "no reports in the last 3h" in community.handle(t, C, "pani wagle", now=now + 4 * 3600)["reply"]


def test_train_delay_uses_median_minutes():
    t, now = FakeTable(), 1_800_000_000
    for who, mins in ((A, 10), (B, 20), (C, 40)):
        community.handle(t, who, f"central train late {mins}", now=now)
    assert "running ~20 min late, reported by 3 people" in community.handle(t, A, "RAIL CENTRAL", now=now)["reply"]


def test_browser_reports_never_mix_with_real_phones():
    t, now = FakeTable(), 1_800_000_000
    community.handle(t, "+910000000000", "wagle pani nahi", session="x", now=now)
    community.handle(t, "+910000000000", "wagle pani nahi", session="y", now=now)
    assert "no reports" in community.handle(t, A, "pani wagle", now=now)["reply"]


def test_every_reply_fits_one_sms():
    t, now = FakeTable(), 1_800_000_000
    for text in ("kalwa naka ganesh nagar pani nahi aaya", "PANI KALWA NAKA GANESH", "trans harbour train late 45",
                 "पाणी नाही वागळे इस्टेट किसन नगर", "लोकल उशीर ठाणे"):
        reply = community.handle(t, A, text, now=now)["reply"]
        assert measure_raw_sms(reply + " -MCC")["segments"] == 1, reply


@pytest.mark.parametrize("text,expected", [
    ("कांदा भाव लासलगाव", "KANDA LASALGAON"),
    ("pyaz ka bhav nashik", "KANDA NASHIK"),
    ("aaj tamatar ka rate pune mein", "TOMATO PUNE"),
    ("kanda", "KANDA"),
    ("kal nashik mein baarish hogi kya", "MAUSAM NASHIK"),
    ("नाशिक हवामान", "MAUSAM NASHIK"),
    ("पाऊस लातूर", "MAUSAM LATUR"),
    ("mausam niphad", "MAUSAM NIPHAD"),
    ("Will it rain?", "Will it rain?"),
    ("pension kaise milega?", "pension kaise milega?"),
])
def test_normalize(text, expected):
    assert understand.normalize(text) == expected


@pytest.mark.parametrize("text", ["help", "HELP", "menu", "madad", "मदत", "मदद", "hi", "Namaste", "?", "0", "०"])
def test_menu_words(text):
    assert understand.menu_reply(text) == understand.MENU


def test_menu_and_submenus_fit_one_sms():
    assert understand.menu_reply("३") == understand.SUBMENU["3"]
    for text in [understand.MENU, *understand.SUBMENU.values()]:
        assert measure_raw_sms(text + " -MCC")["segments"] == 1, text


@pytest.fixture
def worker_env(monkeypatch):
    table, sent = FakeTable(), []
    monkeypatch.setattr(worker, "ddb", table)
    monkeypatch.setattr(worker, "dispatch_sms", lambda phone, msg, textbee_test=False: sent.append((phone, msg)) or "SENT")
    return table, sent


def run(job):
    worker.handler({"Records": [{"body": json.dumps(job)}]}, None)


def test_worker_routes_reports_menu_and_bachao(worker_env):
    table, sent = worker_env
    run({"trace_id": "r1", "phone": A, "channel": "SMS", "text": "WAGLE PANI NAHI", "textbee_sms_id": "r1"})
    run({"trace_id": "r2", "phone": B, "channel": "SMS", "text": "पाणी नाही वागळे", "textbee_sms_id": "r2"})
    run({"trace_id": "r3", "phone": C, "channel": "SMS", "text": "pani wagle?", "textbee_sms_id": "r3"})
    run({"trace_id": "r4", "phone": C, "channel": "SMS", "text": "मदत", "textbee_sms_id": "r4"})
    run({"trace_id": "r5", "phone": C, "channel": "SMS", "text": "bachao", "textbee_sms_id": "r5"})
    replies = [m for _, m in sent]
    assert "reported by 2 people" in replies[2]
    assert "1 Bhav/MSP" in replies[3]
    assert "Koi bharosemand number save nahi" in replies[4]  # "bachao" is Hindi, so the reply is too
    trace = [i for k, i in table.items.items() if k[0].startswith("PRIVATE_TRACE#") and i["trace_id"] == "r3"][0]
    assert trace["intent"] == "WATER_STATUS" and "DDB_REPORTS" in trace["pipeline_steps"]
