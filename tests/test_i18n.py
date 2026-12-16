import itertools
import json

import pytest

from fakes import FakeTable, load

load("gsm_guard", "src/worker/gsm_guard.py")
i18n = load("i18n", "src/worker/i18n.py")
community = load("community", "src/worker/community.py")
scamcheck = load("scamcheck", "src/worker/scamcheck.py")
rights = load("rights", "src/worker/rights.py")
safety = load("safety", "src/worker/safety.py")
facts = load("facts", "src/worker/facts.py")
stats = load("stats", "src/worker/stats.py")
worker = load("worker_app_i", "src/worker/app.py")
from gsm_guard import measure_raw_sms, sanitize_and_fit_sms  # noqa: E402

PHONE = "+919876500002"


@pytest.mark.parametrize("text,hint,expected", [
    ("mere paise kat gaye", None, "hi-latn"),
    ("majhe paise gele", None, "mr-latn"),
    ("pani nahi aala wagle", None, "mr-latn"),
    ("wagle mein pani nahi aaya", None, "hi-latn"),
    ("bachao", None, "hi-latn"),
    ("vachva", None, "mr-latn"),
    ("माझे पैसे गेले", None, "mr-deva"),
    ("मेरे पैसे कट गए", None, "hi-deva"),
    ("फसवणूक", None, "mr-deva"),
    ("धोखा हुआ", None, "hi-deva"),
    ("वागळे", None, "mr-deva"),           # ळ is Marathi
    ("FRAUD", None, "en"),                 # commands carry no language
    ("SOS", "auto", "en"),
    ("KANDA LASALGAON", None, "en"),
    ("FRAUD", "mr-latn", "mr-latn"),       # the browser's picker decides when the text can't
    ("FRAUD", "hi-deva", "hi-deva"),
    ("सोयाबीन", "hi-latn", "hi-deva"),
    ("majhe paise gele", "hi-latn", "mr-latn"),  # words beat the picker
])
def test_detect(text, hint, expected):
    assert i18n.detect(text, hint) == expected


def test_every_template_has_english_and_keeps_numbers():
    for key, templates in i18n.TEXT.items():
        assert "en" in templates, key
        digits = set("".join(ch for ch in templates["en"] if ch.isdigit()))
        for code, text in templates.items():
            assert set(i18n.LANGS) >= {code}
            if key.startswith(("fraud", "sos", "safe", "scam")):
                # helplines and amounts survive translation (Devanagari may drop the RBI detail)
                for number in ("1930", "112"):
                    if number in templates["en"]:
                        assert number in text, (key, code)


def test_roman_templates_are_plain_gsm_text():
    for key, templates in i18n.TEXT.items():
        for code in ("mr-latn", "hi-latn"):
            if code in templates:
                assert measure_raw_sms(templates[code])["encoding"] == "GSM-7", (key, code)


def _every_reply(lang):
    labels = ["link"] + [label for label, _ in scamcheck.SIGNS]
    for n in range(0, 4):
        for combo in itertools.permutations(labels, n):
            yield scamcheck.reply_for(list(combo), lang)
    yield rights.fraud_reply(["FRAUD"], 1797000000, lang)
    yield rights.fraud_reply(["FRAUD", "2027"], 1797000000, lang)
    yield rights.fraud_reply(["FRAUD"], 1798900000, lang)
    for crop in facts.MSP["crops"]:
        yield facts.msp_reply([crop["aliases"][0]], lang)
    yield facts.msp_reply(["NOTHING"], lang)
    t = FakeTable()
    yield safety.handle(t, PHONE, "SOS", lang=lang)["reply"]
    yield safety.handle(t, PHONE, "SAFE ADD 9876543210", lang=lang)["reply"]
    yield safety.handle(t, PHONE, "SOS", lang=lang)["reply"]
    for text in ("THANE STATION PANI NAHI", "PANI THANE STATION", "CENTRAL TRAIN LATE 25", "TRAIN CENTRAL",
                 "PANI KALYAN WEST", "PANI NAHI"):
        r = community.handle(t, PHONE, text, now=1797000000, lang=lang)
        if r:
            yield r["reply"]


@pytest.mark.parametrize("lang", i18n.LANGS)
def test_every_reply_fits_one_sms_without_being_cut(lang):
    for reply in _every_reply(lang):
        deva = bool(i18n.DEVANAGARI.search(reply))
        assert measure_raw_sms(reply + " -MCC")["segments"] == 1, (lang, reply)
        assert sanitize_and_fit_sms(reply, allow_unicode=deva)["text"] == reply.rstrip(" ,.;:") + " -MCC", (lang, reply)


def test_replies_really_change_language():
    assert rights.fraud_reply(["FRAUD"], 1797000000, "mr-latn").startswith("Fasavnukicha debit?")
    assert rights.fraud_reply(["FRAUD"], 1797000000, "hi-latn").startswith("Dhokhe se paise kate?")
    assert rights.fraud_reply(["FRAUD"], 1797000000, "mr-deva").startswith("फसवणूक?")
    r = scamcheck.handle("CHECK KYC pending, account blocked today. Click bit.ly/kyc", "mr-latn")["reply"]
    assert r.startswith("SCAM ASU SHAKTE: sanshayaspad link + khate band chi dhamki")
    assert "1930" in r
    assert facts.msp_reply(["SOYABEAN"], "hi-latn").startswith("MSP 2026-27 Soybean: Rs5708/quintal")


def test_devanagari_falls_back_to_roman_when_too_long():
    # The 2027 fraud rule has no Devanagari template short enough: Roman Marathi is used, never a cut SMS.
    assert rights.fraud_reply(["FRAUD", "2027"], 1797000000, "mr-deva").startswith("1 Jan 2027 pasun: Fasavnuk?")


@pytest.fixture
def worker_env(monkeypatch):
    table, sent = FakeTable(), []
    monkeypatch.setattr(worker, "ddb", table)
    monkeypatch.setattr(worker, "dispatch_sms", lambda phone, msg, textbee_test=False: sent.append((phone, msg)) or "SENT")
    monkeypatch.setattr(worker.stats, "record", stats.record)
    return table, sent


def run(job):
    worker.handler({"Records": [{"body": json.dumps(job)}]}, None)


def test_worker_replies_in_the_language_typed(worker_env):
    _, sent = worker_env
    run({"trace_id": "l1", "phone": PHONE, "channel": "SMS", "text": "majhe paise gele fraud", "textbee_sms_id": "l1",
         "lang": "auto"})
    run({"trace_id": "l2", "phone": PHONE, "channel": "SMS", "text": "फसवणूक", "textbee_sms_id": "l2", "lang": "auto"})
    run({"trace_id": "l3", "phone": PHONE, "channel": "SMS", "text": "FRAUD", "textbee_sms_id": "l3", "lang": "auto"})
    assert sent[0][1].startswith("Fasavnukicha debit?")
    assert sent[1][1].startswith("फसवणूक?") and "1930" in sent[1][1]   # Devanagari is kept, not stripped
    assert sent[2][1].startswith("Fraud debit?")


def test_scams_flagged_counter(worker_env):
    table, _ = worker_env
    run({"trace_id": "c1", "phone": "+910000000000", "channel": "EMULATOR",
         "text": "CHECK Bank KYC pending, account blocked today. Click bit.ly/kyc-upd"})
    run({"trace_id": "c2", "phone": "+910000000000", "channel": "EMULATOR",
         "text": "CHECK meeting at the gram panchayat office on Monday at ten in the morning"})
    counts = table.items[("STATS#ALL", "COUNTS")]
    assert counts["scams_flagged"] == 1          # the second message had no warning sign
    assert counts["topic_scams"] == 2
