"""Jan Report: community reports for water supply and local trains, from any phone.

There is no official live feed for ward water supply or Mumbai suburban delays, so
residents become the feed. People type however they like, in Hindi, Marathi or
English, in Latin or Devanagari script:

  "wagle pani nahi aaya"    "पाणी नाही वागळे"     "no water in kopri"
  "central train late 20"   "लोकल 15 मिनिट उशीर"   "harbour cancel"
  "pani wagle?"             "wagle pani aaya kya"  (questions)

A report is shown as corroborated only once two or more different phones agree.
Everything is labelled as unverified and from residents.
"""

from __future__ import annotations

import hashlib
import re
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

import i18n

IST = timezone(timedelta(hours=5, minutes=30))
WINDOW = {"WATER": 3 * 3600, "TRAIN": 3600}
CORROBORATE = 2

WATER_WORDS = {"PANI", "PAANI", "WATER", "JAL", "NAL", "TANKER", "पाणी", "पानी", "नळ", "नल", "जल"}
TRAIN_WORDS = {"TRAIN", "TRAINS", "LOCAL", "RAIL", "GAADI", "GADI", "ट्रेन", "लोकल", "रेल्वे", "रेल", "गाडी"}
LINES = {
    "CENTRAL": "Central line", "CR": "Central line", "सेंट्रल": "Central line", "मध्य": "Central line",
    "HARBOUR": "Harbour line", "HARBOR": "Harbour line", "HR": "Harbour line", "हार्बर": "Harbour line",
    "WESTERN": "Western line", "WR": "Western line", "वेस्टर्न": "Western line", "पश्चिम": "Western line",
    "TRANSHARBOUR": "Trans-Harbour line",
}

WATER_STATUS = {
    "NONE": {"NAHI", "NAHIN", "NAHEEN", "NAI", "NA", "NO", "NOT", "BAND", "BANDH", "NONE", "OFF",
             "नाही", "नहीं", "नही", "बंद", "ना"},
    "LOW": {"KAM", "KAMI", "LOW", "THODA", "THODE", "DHEERE", "SLOW", "PRESSURE", "कमी", "कम", "थोडा", "थोडे"},
    "DIRTY": {"GANDA", "GANDE", "GADHUL", "DIRTY", "MUDDY", "गढूळ", "गंदा", "गंदे", "खराब"},
    "OK": {"AAYA", "AYA", "AALA", "ALA", "AALE", "ALE", "AAGAYA", "YES", "OK", "CHALU", "AVAILABLE", "CAME",
           "आले", "आला", "आलं", "आया", "आ", "सुरू", "चालू"},
}
TRAIN_STATUS = {
    "CANCEL": {"CANCEL", "CANCELLED", "CANCELED", "RADD", "BAND", "BANDH", "STOP", "STOPPED", "रद्द", "बंद"},
    "LATE": {"LATE", "DER", "DERI", "USHIR", "DELAY", "DELAYED", "SLOW", "लेट", "उशीर", "उशिरा", "देर", "देरी"},
    "OK": {"ONTIME", "TIME", "VELEVAR", "THIK", "OK", "NORMAL", "वेळेवर", "ठीक", "सामान्य"},
}
QUESTION_WORDS = {"KYA", "KA", "KAY", "KAB", "KADHI", "KADHA", "STATUS", "KASA", "KASE", "KAISA", "KAISE",
                  "IS", "ANY", "CHECK", "WHAT", "क्या", "काय", "कधी", "कब", "कसे", "कैसा", "कैसे"}
FILLER = {"ME", "MEIN", "MAI", "MADHE", "MADHYE", "LA", "KO", "KI", "KE", "HAI", "HE", "AAHE", "AHE", "HOTA", "HOTE",
          "AAJ", "AJ", "TODAY", "IN", "AT", "THE", "OF", "FOR", "NE", "AREA", "MINUTE", "MINUTES", "MIN", "MINS",
          "REPORT", "SE", "SINCE", "MORNING", "SAKALI", "SAKALPASUN", "SUBAH", "SE", "HAMARE", "AMCHYA", "MERE", "MY",
          "मध्ये", "में", "मे", "ला", "को", "का", "की", "के", "है", "आहे", "आज", "मिनिट", "मिनट", "आमच्या", "हमारे",
          "सकाळी", "सुबह", "पासून", "से", "OUR", "WARD", "BHAG", "भाग", "परिसर", "इलाके", "इलाका"}

DEVANAGARI = {
    "क": "k", "ख": "k", "ग": "g", "घ": "g", "ङ": "n", "च": "c", "छ": "c", "ज": "j", "झ": "j", "ञ": "n",
    "ट": "t", "ठ": "t", "ड": "d", "ढ": "d", "ण": "n", "त": "t", "थ": "t", "द": "d", "ध": "d", "न": "n",
    "प": "p", "फ": "f", "ब": "b", "भ": "b", "म": "m", "र": "r", "ल": "l", "ळ": "l", "व": "v", "श": "s",
    "ष": "s", "स": "s", "ं": "n", "ँ": "n", "ड़": "d", "ढ़": "d", "फ़": "f", "ज़": "j", "क़": "k",
}
# Price and weather messages are not reports even if they say "local" or mention rain water.
NOT_ABOUT_US = {"BHAV", "MANDI", "KANDA", "ONION", "TOMATO", "MAUSAM", "WEATHER", "BAARISH", "BARISH", "RAIN", "PAUS",
                "भाव", "मंडी", "कांदा", "हवामान", "मौसम", "पाऊस", "बारिश"}
INDIC_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


_CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh",
         "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh",
         "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "ळ": "l",
         "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h"}
_MATRA = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ृ": "ru", "ॅ": "e", "ॉ": "o"}
_VOWEL = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऋ": "ru"}


def to_latin(text: str) -> str:
    """Rough Devanagari-to-Latin spelling for SMS display ('वागळे' -> 'Vagale'), so replies stay 1 cheap segment."""
    if not re.search(r"[\u0900-\u097f]", text):
        return text
    out, i = [], 0
    while i < len(text):
        ch = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if ch in _CONS:
            out.append(_CONS[ch])
            if nxt in _MATRA:
                out.append(_MATRA[nxt]); i += 1
            elif nxt == "्":
                i += 1
            elif nxt in _CONS or nxt in "ंँ":
                out.append("a")
        elif ch in _VOWEL:
            out.append(_VOWEL[ch])
        elif ch in "ंँ":
            out.append("n")
        elif ch.isascii():
            out.append(ch)
        i += 1
    return "".join(out).title()


def skeleton(text: str) -> str:
    """A spelling- and script-tolerant key: 'Wagle', 'wagale' and 'वागळे' all become 'vgl'."""
    out = []
    for ch in text.lower():
        if ch in DEVANAGARI:
            out.append(DEVANAGARI[ch])
        elif "a" <= ch <= "z":
            out.append(ch)
        elif ch.isspace():
            out.append(" ")
    s = "".join(out)
    for a, b in (("ph", "f"), ("sh", "s"), ("ch", "c"), ("th", "t"), ("dh", "d"), ("kh", "k"), ("gh", "g"),
                 ("bh", "b"), ("jh", "j"), ("w", "v"), ("z", "j"), ("q", "k"), ("x", "ks"), ("mb", "nb"), ("mp", "np")):
        s = s.replace(a, b)
    s = re.sub(r"[aeiouyh ]", "", s)
    return re.sub(r"(.)\1+", r"\1", s)


def tokens(text: str) -> list[str]:
    text = text.translate(INDIC_DIGITS)
    return [t for t in re.split(r"[\s,.;:!/\-]+", text.upper()) if t]


def parse(text: str) -> dict[str, Any] | None:
    """Return {"kind", "mode": REPORT|QUERY, "status", "minutes", "area"} or None if not about water/trains."""
    words = tokens(text.replace("?", " ? "))
    if any(w in NOT_ABOUT_US for w in words):
        return None
    kind = "WATER" if any(w in WATER_WORDS for w in words) else "TRAIN" if any(w in TRAIN_WORDS or w in LINES for w in words) else None
    if not kind:
        return None
    statuses = WATER_STATUS if kind == "WATER" else TRAIN_STATUS
    status = None
    for name in statuses:  # dict order puts negative statuses first: "nahi aaya" is NONE, not OK
        if any(w in statuses[name] for w in words):
            status = name
            break
    if kind == "TRAIN" and status is None and any(w.isdigit() for w in words):
        status = "LATE"
    asked = "?" in words or any(w in QUESTION_WORDS for w in words)
    minutes = next((int(w) for w in words if w.isdigit() and 0 < int(w) < 300), None)
    line = next((LINES[w] for w in words if w in LINES), None)
    skip = WATER_WORDS | TRAIN_WORDS | set(LINES) | QUESTION_WORDS | FILLER | {"?"} | set().union(*statuses.values())
    area_words = [w for w in words if w not in skip and not w.isdigit()]
    area = line if kind == "TRAIN" and line else to_latin(" ".join(area_words[:3])).title()
    if kind == "TRAIN" and not line and area_words:
        area = to_latin(" ".join(area_words[:3])).title()
    return {"kind": kind, "mode": "QUERY" if asked or status is None else "REPORT",
            "status": status, "minutes": minutes, "area": area}


def _key(kind: str, area: str, space: str) -> dict[str, str]:
    return {"PK": f"REPORTS#{space}#{kind}#{skeleton(area) or 'none'}", "SK": "RECENT"}


def _clock(ts: int) -> str:
    return datetime.fromtimestamp(ts, IST).strftime("%H:%M")


LABEL = {("WATER", "NONE"): "no water", ("WATER", "LOW"): "low water", ("WATER", "DIRTY"): "dirty water",
         ("WATER", "OK"): "water came", ("TRAIN", "CANCEL"): "trains cancelled", ("TRAIN", "LATE"): "running late",
         ("TRAIN", "OK"): "running normally"}
EXAMPLE = {"WATER": "WAGLE PANI NAHI", "TRAIN": "CENTRAL TRAIN LATE 20"}


def summarize(reports: list[dict[str, Any]], kind: str, area: str, now: int, lang: str = "en") -> str:
    latest_by_person: dict[str, dict[str, Any]] = {}
    for r in sorted(reports, key=lambda r: r["ts"]):
        latest_by_person[r["who"]] = r
    people = list(latest_by_person.values())
    hours = WINDOW[kind] // 3600
    if not people:
        example = f"{area.upper()} {'PANI NAHI' if kind == 'WATER' else 'TRAIN LATE 20'}"
        return i18n.say("status_none", lang, area=area, h=hours, example=example)
    status, count = Counter(p["status"] for p in people).most_common(1)[0]
    agreeing = [p for p in people if p["status"] == status]
    latest = max(p["ts"] for p in agreeing)
    label = lambda code: i18n.word(f"{kind}:{status}", code)  # noqa: E731
    if kind == "TRAIN" and status == "LATE":
        mins = sorted(p["minutes"] for p in agreeing if p.get("minutes"))
        if mins:
            median = mins[len(mins) // 2]
            label = lambda code: i18n.TEXT["late_about"][code].format(m=median)  # noqa: E731
    key = "status_confirmed" if count >= CORROBORATE else "status_single"
    return i18n.say(key, lang, area=area, label=label, count=count, time=_clock(latest))


def handle(table: Any, phone: str, text: str, *, session: str | None = None, now: int | None = None,
           lang: str = "en") -> dict[str, Any] | None:
    """Record a report or answer a question. Returns {"intent", "reply"} or None if the text is not about water/trains."""
    parsed = parse(text)
    if not parsed:
        return None
    now = now or int(time.time())
    kind, area = parsed["kind"], parsed["area"]
    if not area:
        return {"intent": f"{kind}_REPORT", "reply": i18n.say("report_which_area", lang, example=EXAMPLE[kind])}
    # Browser visitors are kept apart from real phones so the public demo never pollutes real reports.
    space = "WEB" if phone.endswith("0000000000") else "SMS"
    reporter = hashlib.sha256(f"{phone}#{session or ''}".encode()).hexdigest()[:16]
    key = _key(kind, area, space)
    item = table.get_item(Key=key, ConsistentRead=True).get("Item") or {}
    reports = [r for r in item.get("reports", []) if now - int(r["ts"]) <= WINDOW[kind]]
    for r in reports:
        r["ts"] = int(r["ts"])
        if r.get("minutes") is not None:
            r["minutes"] = int(r["minutes"])
    display = item.get("area") or area
    if parsed["mode"] == "REPORT":
        reports = [r for r in reports if r["who"] != reporter]
        reports.append({"ts": now, "who": reporter, "status": parsed["status"],
                        **({"minutes": parsed["minutes"]} if parsed["minutes"] else {})})
        table.put_item(Item={**key, "area": display, "kind": kind, "reports": reports[-50:],
                             "expires_at": now + WINDOW[kind] + 3600})
        same = sum(1 for r in reports if r["status"] == parsed["status"])
        label = lambda code: i18n.word(f"{kind}:{parsed['status']}", code)  # noqa: E731
        if kind == "TRAIN" and parsed["status"] == "LATE" and parsed["minutes"]:
            label = lambda code: i18n.TEXT["late_minutes"][code].format(m=parsed["minutes"])  # noqa: E731
        check = f"PANI {display.upper()}" if kind == "WATER" else f"TRAIN {display.upper().replace(' LINE', '')}"
        return {"intent": f"{kind}_REPORT",
                "reply": i18n.say("report_thanks", lang, area=display, label=label, same=same,
                                  plural="s" if same > 1 else "", h=WINDOW[kind] // 3600, check=check)}
    return {"intent": f"{kind}_STATUS", "reply": summarize(reports, kind, display, now, lang)}
