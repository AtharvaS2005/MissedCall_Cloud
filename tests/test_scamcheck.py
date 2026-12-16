import itertools
import json

import pytest

from fakes import FakeTable, load

load("gsm_guard", "src/worker/gsm_guard.py")
load("community", "src/worker/community.py")
scamcheck = load("scamcheck", "src/worker/scamcheck.py")
rights = load("rights", "src/worker/rights.py")
worker = load("worker_app_s", "src/worker/app.py")
from gsm_guard import measure_raw_sms  # noqa: E402

PHONE = "+919876500001"


def one_sms(text):
    return measure_raw_sms(text + " -MCC")["segments"] == 1


# Real-world shapes of scam SMS seen in India, as a keypad phone forwards them (the ingest
# Lambda upper-cases real SMS, so both cases are covered).
SCAMS = [
    "Dear customer your KYC is pending. Account will be blocked today. Update now: http://sbi-kyc-update.xyz",
    "PM KISAN: Rs6000 instalment on hold. Complete eKYC within 24 hours at bit.ly/pmkisan-ekyc or lose benefit",
    "Congratulations! You WON Rs25 lakh in KBC lucky draw. Pay processing fee Rs4999 to claim. Call 9123456780",
    "Your electricity connection will be disconnected tonight at 9.30 PM. Call officer 9876543210 immediately",
    "Part time job, earn Rs3000 daily from home. Join t.me/earnfast now",
    "AAPKA BANK ACCOUNT BAND HO JAYEGA. TURANT KYC KAREIN WWW.KYC-ONLINE-SBI.CLICK",
    "Your parcel is held. Pay Rs25 redelivery fee: https://indiapost-redeliver.top/track",
    "Share the OTP sent to your phone to receive Rs5000 cashback reward urgently",
    "Install AnyDesk app so our bank officer can help you complete KYC immediately",
]


@pytest.mark.parametrize("text", SCAMS)
def test_forwarded_scams_are_flagged_without_a_prefix(text):
    for variant in (text, text.upper()):
        result = scamcheck.handle(variant)
        assert result and result["intent"] == "SCAM_CHECK", variant
        assert result["reply"].startswith("LIKELY SCAM"), (variant, result)


@pytest.mark.parametrize("text", [
    "KANDA LASALGAON", "pension kaise milega?", "FRAUD", "mere paise kat gaye OTP diya", "SCAM",
    "PIN 400601", "WAGLE PANI NAHI", "SOS", "ALERT ON THANE", "FAKE UNI RAJA ARABIC", "kal nashik mein baarish hogi kya",
    "CHECK PANI WAGLE", "CHECK AQI THANE", "HAVA THANE", "pm kisan ka paisa kab aayega", "MSP SOYABEAN",
    "ROJGAR MAHARASHTRA", "RATION PHH 4", "ration card online kaise banaye", "ALERT THANE",
])
def test_ordinary_messages_are_left_alone(text):
    assert scamcheck.handle(text) is None
    assert scamcheck.handle(text.upper()) is None


def test_explicit_check_answers_even_with_one_sign():
    r = scamcheck.handle("CHECK your account will be blocked, visit the branch")
    assert r["reply"].startswith("BE CAREFUL: block threat")


def test_explicit_check_with_no_signs_never_says_genuine():
    r = scamcheck.handle("CHECK meeting at the gram panchayat office on Monday at ten in the morning")
    assert r["reply"].startswith("No common scam sign found, but that doesn't mean it is genuine")


@pytest.mark.parametrize("word", ["JANCH", "TAPASA", "VERIFY", "जांच", "तपासा"])
def test_check_words_in_three_languages(word):
    r = scamcheck.handle(f"{word} lottery jeeti Rs10 lakh, fee bhejo bit.ly/abc")
    assert r and r["reply"].startswith("LIKELY SCAM")


def test_official_government_links_are_not_a_warning_sign():
    assert "link" not in scamcheck.find_signs("Apply at https://pmkisan.gov.in or www.maharashtra.gov.in")
    assert "link" not in scamcheck.find_signs("Details: https://www.india.gov.in/")


@pytest.mark.parametrize("text", [
    "https://pmkisan.gov.in.verify-kyc.xyz", "http://pmkisan-gov.in.click", "www.pmkisan.gov.in.kyc-help.online/x",
    "https://sbi.co.in.secure-login.com", "bit.ly/pmkisan",
])
def test_lookalike_links_still_count(text):
    assert "link" in scamcheck.find_signs(text)


def test_reply_names_the_signs():
    r = scamcheck.handle("KYC pending, account blocked today, click http://kyc-sbi.xyz")
    assert "link" in r["reply"] and "block threat" in r["reply"]
    assert "1930" in r["reply"]


def test_every_reply_fits_one_sms():
    labels = ["link"] + [label for label, _ in scamcheck.SIGNS]
    for n in range(0, 4):
        for combo in itertools.permutations(labels, n):
            reply = scamcheck.reply_for(list(combo))
            assert one_sms(reply), (combo, reply, len(reply))


def test_fraud_keyword_still_gives_after_loss_advice():
    """SCAM and FRAUD alone keep the RBI advice for people who already lost money."""
    assert scamcheck.handle("SCAM") is None
    assert rights.handle(FakeTable(), "SCAM")["intent"] == "FRAUD"


@pytest.fixture
def worker_env(monkeypatch):
    table, sent = FakeTable(), []
    monkeypatch.setattr(worker, "ddb", table)
    monkeypatch.setattr(worker, "dispatch_sms", lambda phone, msg, textbee_test=False: sent.append((phone, msg)) or "SENT")
    return table, sent


def run(job):
    worker.handler({"Records": [{"body": json.dumps(job)}]}, None)


def test_worker_checks_forwarded_sms_before_fraud_and_reports(worker_env):
    table, sent = worker_env
    forwarded = "YOUR KYC IS PENDING. ACCOUNT WILL BE BLOCKED TODAY. SHARE OTP OR UPDATE AT HTTP://KYC-SBI.XYZ"
    run({"trace_id": "s1", "phone": PHONE, "channel": "SMS", "text": forwarded, "textbee_sms_id": "s1"})
    run({"trace_id": "s2", "phone": PHONE, "channel": "SMS", "text": "FRAUD", "textbee_sms_id": "s2"})
    assert sent[0][1].startswith("LIKELY SCAM") and "1930" in sent[0][1]
    assert sent[1][1].startswith("Fraud debit?")
    trace = [i for k, i in table.items.items() if k[0].startswith("PRIVATE_TRACE#") and i["trace_id"] == "s1"][0]
    assert trace["intent"] == "SCAM_CHECK"
    assert "SCAM_CHECK" in trace["pipeline_steps"] and trace["segments"] == 1


def test_worker_answers_a_duplicate_delivery_once(worker_env):
    _, sent = worker_env
    job = {"trace_id": "d1", "phone": PHONE, "channel": "SMS", "textbee_sms_id": "d1",
           "text": "CHECK You won a lottery, pay fee at bit.ly/win"}
    run(job)
    run(job)
    assert len(sent) == 1


def test_browser_check_is_answered_and_traced_publicly(worker_env):
    table, sent = worker_env
    run({"trace_id": "e1", "phone": "+910000000000", "channel": "EMULATOR",
         "text": "CHECK Bank KYC pending, account blocked today. Click bit.ly/kyc-upd"})
    assert sent[0][1].startswith("LIKELY SCAM")
    assert any(k[0].startswith("TRACE#") and i["trace_id"] == "e1" for k, i in table.items.items())
