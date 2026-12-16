import json
import os

from fakes import FakeTable, load

stats = load("stats", "src/worker/stats.py")
os.environ.setdefault("DDB_TABLE_NAME", "test-table")
telemetry = load("telemetry_app", "src/telemetry/app.py")
NOW = 1_797_400_000  # 16 Dec 2026, IST afternoon


def trace(**kw):
    base = {"PK": "TRACE#x", "channel": "EMULATOR", "intent": "MANDI", "raw_query": "KANDA LASALGAON",
            "segments": 1, "latency_ms": 1200, "tokens": 0, "cache_hit": False, "cost_inr": "0.00008"}
    return {**base, **kw}


def test_counters_add_up_for_today_and_all_time(capsys):
    t = FakeTable()
    stats.record(t, trace(), now=NOW)
    stats.record(t, trace(PK="PRIVATE_TRACE#x", channel="MISSED_CALL", intent="ASK", raw_query="पेन्शन कशी मिळेल",
                          tokens=300, latency_ms=1800), now=NOW)
    stats.record(t, trace(intent="SOS", raw_query="SOS", sos_alerts=2, segments=2), now=NOW)
    day = t.items[("STATS#2026-12-16", "COUNTS")]
    assert day["answered"] == 3 and day["real_phone"] == 1 and day["missed_call"] == 1
    assert day["topic_prices"] == 1 and day["topic_schemes"] == 1 and day["topic_safety"] == 1
    assert day["script_devanagari"] == 1 and day["script_latin"] == 2
    assert day["one_sms"] == 2 and day["bedrock_answers"] == 1 and day["sos_alerts"] == 2
    assert day["expires_at"] > NOW
    assert t.items[("STATS#ALL", "COUNTS")]["answered"] == 3
    emf = [json.loads(l) for l in capsys.readouterr().out.splitlines() if "_aws" in l]
    assert len(emf) == 3 and emf[1]["BedrockTokens"] == 300


def test_counter_failure_never_raises():
    class Broken:
        def update_item(self, **_):
            raise RuntimeError("throttled")
    stats.record(Broken(), trace(), now=NOW)


def test_stats_endpoint_summarizes(monkeypatch):
    t = FakeTable()
    for i in range(4):
        stats.record(t, trace(latency_ms=1000 + 100 * i, segments=1 if i else 2), now=None)
    monkeypatch.setattr(telemetry, "ddb", t)
    body = json.loads(telemetry.handler({"rawPath": "/stats"}, None)["body"])
    today = body["today"]
    assert today["answered"] == 4 and today["one_sms_pct"] == 75.0 and today["avg_latency_ms"] == 1150
    assert today["topics"] == {"prices": 4} and len(body["last_7_days"]) == 7
    assert body["last_7_days"][-1]["answered"] == 4 and body["all_time"]["answered"] == 4
