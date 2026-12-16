"""MissedCall Cloud Telemetry & Health Lambda (Arm64, Python 3.12).

Serves:
  - GET /traces?limit=20&date=YYYY-MM-DD
  - GET /health
  - GET /stats   (impact counters: today, last 7 days, all time)
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key

REGION = os.environ.get("AWS_REGION", "ap-south-1")
DDB_TABLE = os.environ["DDB_TABLE_NAME"]
SMS_MODE = os.environ.get("SMS_MODE", "EMULATOR_ONLY")

ddb = boto3.resource("dynamodb", region_name=REGION).Table(DDB_TABLE)


class DecimalEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        if isinstance(obj, Decimal):
            return int(obj) if obj % 1 == 0 else float(obj)
        return super().default(obj)


def json_response(status_code: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type,x-api-key",
        },
        "body": json.dumps(body, cls=DecimalEncoder),
    }


IST = timezone(timedelta(hours=5, minutes=30))


def summarize(item: dict[str, Any]) -> dict[str, Any]:
    """Turn raw counters into the numbers the impact panel shows."""
    n = int(item.get("answered", 0))
    get = lambda k: int(item.get(k, 0))  # noqa: E731
    return {
        "answered": n,
        "real_phone": get("real_phone"), "web_demo": get("web_demo"), "missed_call": get("missed_call"),
        "topics": {k[6:]: int(v) for k, v in item.items() if k.startswith("topic_") and int(v)},
        "scripts": {k[7:]: int(v) for k, v in item.items() if k.startswith("script_") and int(v)},
        "one_sms_pct": round(100 * get("one_sms") / n, 1) if n else None,
        "avg_latency_ms": round(get("latency_ms_total") / n) if n else None,
        "bedrock_answers": get("bedrock_answers"), "bedrock_tokens": get("bedrock_tokens"),
        "cache_hits": get("cache_hits"), "sos_alerts": get("sos_alerts"), "scams_flagged": get("scams_flagged"),
        "aws_cost_inr": round(get("cost_inr_micro") / 1_000_000, 4),
        "aws_cost_per_answer_inr": round(get("cost_inr_micro") / 1_000_000 / n, 5) if n else None,
    }


def stats() -> dict[str, Any]:
    today = datetime.now(IST).date()
    days = []
    for i in range(6, -1, -1):
        day = (today - timedelta(days=i)).isoformat()
        item = ddb.get_item(Key={"PK": f"STATS#{day}", "SK": "COUNTS"}).get("Item") or {}
        days.append({"date": day, "answered": int(item.get("answered", 0))})
        if i == 0:
            today_item = item
    all_time = ddb.get_item(Key={"PK": "STATS#ALL", "SK": "COUNTS"}).get("Item") or {}
    return {"today": summarize(today_item), "all_time": summarize(all_time), "last_7_days": days,
            "note": "Counts only. No phone numbers or message text are stored in these counters."}


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    raw_path = event.get("rawPath") or event.get("requestContext", {}).get("http", {}).get("path", "/traces")
    if raw_path.endswith("/stats"):
        return json_response(200, stats())
    if raw_path.endswith("/health"):
        return json_response(
            200,
            {
                "status": "ok",
                "region": REGION,
                "sms_mode": SMS_MODE,
                "model": "apac.amazon.nova-micro-v1:0",
            },
        )

    qs = event.get("queryStringParameters") or {}
    try:
        limit = min(50, max(1, int(qs.get("limit", 20))))
    except ValueError:
        limit = 20

    date_str = qs.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    resp = ddb.query(
        KeyConditionExpression=Key("PK").eq(f"TRACE#{date_str}"),
        ScanIndexForward=False,
        Limit=limit,
    )
    items = resp.get("Items", [])

    total = len(items)
    hits = sum(1 for it in items if it.get("cache_hit"))
    avg_latency = round(sum(float(it.get("latency_ms", 0)) for it in items) / total, 1) if total else 0
    segments_saved = sum(int(it.get("saved_segments_vs_raw", 0)) for it in items)
    total_cost_inr = round(sum(float(it.get("cost_inr", 0)) for it in items), 5)

    return json_response(
        200,
        {
            "date": date_str,
            "traces": items,
            "stats": {
                "total_queries": total,
                "cache_hit_rate": round((hits / total) * 100, 1) if total else 0.0,
                "avg_latency_ms": avg_latency,
                "total_segments_saved": segments_saved,
                "estimated_aws_cost_inr": total_cost_inr,
            },
        },
    )
