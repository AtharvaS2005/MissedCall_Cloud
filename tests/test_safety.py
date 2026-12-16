import json

import pytest

from fakes import FakeTable, load

load("gsm_guard", "src/worker/gsm_guard.py")
safety = load("safety", "src/worker/safety.py")
worker = load("worker_app", "src/worker/app.py")
from gsm_guard import measure_raw_sms  # noqa: E402

USER = "+919800000001"


def test_add_list_remove_contacts():
    table = FakeTable()
    assert "Saved 98xxxxx210 (1/3)" in safety.handle(table, USER, "SAFE ADD 98765 43210")["reply"]
    assert "98xxxxx210" in safety.handle(table, USER, "SAFE LIST")["reply"]
    assert "own number" in safety.handle(table, USER, "SAFE ADD 9800000001")["reply"]
    assert "10-digit" in safety.handle(table, USER, "SAFE ADD 12345")["reply"]
    assert "Removed" in safety.handle(table, USER, "SAFE REMOVE 9876543210")["reply"]
    assert "none" in safety.handle(table, USER, "SAFE LIST")["reply"]


def test_max_three_contacts():
    table = FakeTable()
    for n in ("9876543210", "9876543211", "9876543212"):
        safety.handle(table, USER, f"SAFE ADD {n}")
    assert "already have 3" in safety.handle(table, USER, "SAFE ADD 9876543213")["reply"]


def test_sos_without_contacts_points_to_112():
    out = safety.handle(FakeTable(), USER, "SOS")
    assert out["fanout"] == [] and "112" in out["reply"]


def test_sos_alerts_every_contact_and_fits_one_sms():
    table = FakeTable()
    safety.handle(table, USER, "SAFE ADD 9876543210")
    safety.handle(table, USER, "SAFE ADD 9876543211")
    out = safety.handle(table, USER, "SOS near Nashik bus stand platform 4", via_missed_calls=True)
    assert [n for n, _ in out["fanout"]] == ["+919876543210", "+919876543211"]
    alert = out["fanout"][0][1]
    assert "112" in alert and "+919800000001" in alert and "3 missed calls" in alert
    assert measure_raw_sms(alert + " -MCC")["segments"] == 1
    assert "2 trusted contacts" in out["reply"]


def test_three_missed_calls_in_a_minute_trigger_sos():
    table = FakeTable()
    assert safety.record_missed_call(table, USER, now=1000) == 1
    assert safety.record_missed_call(table, USER, now=1020) == 2
    assert safety.record_missed_call(table, USER, now=1040) == 3
    assert safety.record_missed_call(table, USER, now=1050) == 1  # window resets after a trigger


def test_slow_missed_calls_do_not_trigger():
    table = FakeTable()
    for t in (0, 70, 140):
        assert safety.record_missed_call(table, USER, now=1000 + t) == 1


def test_browser_sessions_keep_separate_contacts():
    table = FakeTable()
    safety.handle(table, worker.DEMO_PHONE if hasattr(worker, "DEMO_PHONE") else "+910000000000", "SAFE ADD 9876543210", session="a")
    assert "none" in safety.handle(table, "+910000000000", "SAFE LIST", session="b")["reply"]


@pytest.fixture
def worker_env(monkeypatch):
    table, sent = FakeTable(), []
    monkeypatch.setattr(worker, "ddb", table)
    monkeypatch.setattr(worker, "dispatch_sms", lambda phone, msg, textbee_test=False: sent.append((phone, msg, textbee_test)) or "SENT")
    return table, sent


def run(job):
    worker.handler({"Records": [{"body": json.dumps(job)}]}, None)


def test_worker_sos_from_real_phone_texts_contacts(worker_env):
    table, sent = worker_env
    run({"trace_id": "t1", "phone": USER, "channel": "SMS", "text": "SAFE ADD 9876543210", "textbee_sms_id": "a1"})
    run({"trace_id": "t2", "phone": USER, "channel": "SMS", "text": "SOS", "textbee_sms_id": "a2"})
    run({"trace_id": "t2", "phone": USER, "channel": "SMS", "text": "SOS", "textbee_sms_id": "a2"})  # duplicate delivery
    recipients = [p for p, _, _ in sent]
    assert recipients == [USER, "+919876543210", USER]
    assert all(real for _, _, real in sent)


def test_worker_browser_sos_never_texts_real_numbers(worker_env):
    table, sent = worker_env
    run({"trace_id": "b1", "phone": "+910000000000", "channel": "EMULATOR", "text": "SAFE ADD 9876543210", "session": "x"})
    run({"trace_id": "b2", "phone": "+910000000000", "channel": "EMULATOR", "text": "sos", "session": "x"})
    assert [p for p, _, _ in sent] == ["+910000000000", "+910000000000"]
    trace = [i for k, i in table.items.items() if k[0].startswith("TRACE#") and i["trace_id"] == "b2"][0]
    assert trace["sos_alerts"] == 1 and trace["sos_alert_status"] == ["EMULATOR_ONLY"]
    assert "SOS_FANOUT" in trace["pipeline_steps"]


def test_worker_three_missed_calls_send_sos(worker_env):
    table, sent = worker_env
    run({"trace_id": "c0", "phone": USER, "channel": "SMS", "text": "SAFE ADD 9876543210", "textbee_sms_id": "s0"})
    sent.clear()
    for i in range(3):
        run({"trace_id": f"c{i+1}", "phone": USER, "channel": "MISSED_CALL", "text": "", "missedcall_id": f"m{i}"})
    # call 1 refreshes (HELP for this caller), call 2 is silent, call 3 is the SOS
    assert [p for p, _, _ in sent] == [USER, "+919876543210", USER]
    assert "Alert sent" in sent[-1][1]


def test_missed_call_repeats_last_price_query(worker_env):
    table, sent = worker_env
    run({"trace_id": "p1", "phone": USER, "channel": "SMS", "text": "TOMATO PUNE", "textbee_sms_id": "p1"})
    run({"trace_id": "p2", "phone": USER, "channel": "MISSED_CALL", "text": "", "missedcall_id": "pm1"})
    assert table.items[(f"PROFILE#{USER}", "LAST")]["command"] == "TOMATO PUNE"
    assert "Tomato" in sent[-1][1] and sent[-1][2] is True


def test_first_missed_call_gets_help(worker_env):
    table, sent = worker_env
    run({"trace_id": "h1", "phone": "+919123456789", "channel": "MISSED_CALL", "text": "", "missedcall_id": "hm1"})
    assert sent[-1][0] == "+919123456789" and "1 MANDI BHAV" in sent[-1][1].upper()
