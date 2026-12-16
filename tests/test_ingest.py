import json
import time

import pytest

from fakes import FakeSqs, FakeTable, load

ingest = load("ingest_app", "src/ingest/app.py")


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    table, queue = FakeTable(), FakeSqs()
    monkeypatch.setattr(ingest, "ddb", table)
    monkeypatch.setattr(ingest, "sqs", queue)
    monkeypatch.setenv("MISSEDCALL_SECRET", "s3cret")
    monkeypatch.setenv("TEXTBEE_TEST_PHONE", "+919800000001")
    monkeypatch.setenv("DEMO_OPEN_UNTIL", "0")
    return table, queue


def call(route, body, headers=None, ip="1.2.3.4"):
    return ingest.handler({
        "routeKey": route, "body": json.dumps(body), "headers": headers or {},
        "requestContext": {"http": {"method": "POST", "sourceIp": ip}},
    }, None)


def test_browser_cannot_choose_the_recipient(fakes):
    _, queue = fakes
    resp = call("POST /webhook", {"phone": "+919876543210", "text": "KANDA LASALGAON"})
    assert resp["statusCode"] == 202
    assert json.loads(queue.messages[0])["phone"] == ingest.DEMO_EMULATOR_PHONE


def test_browser_limit_is_per_ip_not_shared(fakes):
    for _ in range(ingest.EMULATOR_IP_DAILY_LIMIT):
        assert call("POST /webhook", {"text": "HELP"}, ip="9.9.9.9")["statusCode"] == 202
    assert call("POST /webhook", {"text": "HELP"}, ip="9.9.9.9")["statusCode"] == 429
    assert call("POST /webhook", {"text": "HELP"}, ip="8.8.8.8")["statusCode"] == 202


def test_missed_call_needs_secret(fakes):
    assert call("POST /webhook/missedcall", {"caller": "9800000001"})["statusCode"] == 401
    assert call("POST /webhook/missedcall", {"caller": "9800000001"}, {"x-missedcall-secret": "nope"})["statusCode"] == 401


def test_missed_call_from_test_phone_is_queued(fakes):
    _, queue = fakes
    resp = call("POST /webhook/missedcall", {"caller": "09800000001"}, {"x-missedcall-secret": "s3cret"})
    assert resp["statusCode"] == 202
    job = json.loads(queue.messages[0])
    assert job["channel"] == "MISSED_CALL" and job["phone"] == "+919800000001" and job["missedcall_id"]


def test_unknown_number_ignored_until_demo_window_opens(fakes, monkeypatch):
    _, queue = fakes
    headers = {"x-missedcall-secret": "s3cret"}
    assert json.loads(call("POST /webhook/missedcall", {"caller": "9123456789"}, headers)["body"])["status"] == "IGNORED"
    monkeypatch.setenv("DEMO_OPEN_UNTIL", str(int(time.time()) + 600))
    assert call("POST /webhook/missedcall", {"caller": "9123456789"}, headers)["statusCode"] == 202
    assert len(queue.messages) == 1


def test_demo_window_rejects_non_indian_numbers(fakes, monkeypatch):
    monkeypatch.setenv("DEMO_OPEN_UNTIL", str(int(time.time()) + 600))
    body = call("POST /webhook/missedcall", {"caller": "+14155550100"}, {"x-missedcall-secret": "s3cret"})["body"]
    assert json.loads(body)["status"] == "IGNORED"


def test_sos_has_its_own_bucket(monkeypatch):
    monkeypatch.setenv("DEMO_OPEN_UNTIL", str(int(time.time()) + 600))
    assert ingest.real_number_policy("+919123456789", "SOS near bus stand")[0] == "RATE#SOS"
    assert ingest.real_number_policy("+919123456789", "KANDA LASALGAON")[0] == "RATE#OPEN"
    assert ingest.real_number_policy("+919800000001", "HELP")[0] == "RATE#TEXTBEE_TEST"
