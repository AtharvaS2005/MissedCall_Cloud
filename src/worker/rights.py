"""Money and rights people are owed, from official rules, in one SMS.

- FRAUD: what to do after an unauthorised debit, and the deadline that protects you (RBI). The rule
  changes on 1 Jan 2027 (5 calendar days, plus compensation of up to Rs25,000); replies switch by date.
- Rural jobs wage: the notified daily wage by state under VB-G RAM G (which replaced MGNREGA) and
  the 125-day guarantee.
- Ration entitlement under NFSA: AAY 35 kg per family, priority households 5 kg per person, free.
- PIN code -> post offices and district (India Post directory on data.gov.in).
- Fake universities: UGC's state-wise list (February 2026).
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from community import INDIC_DIGITS

HERE = Path(__file__).parent
WAGES = json.loads((HERE / "rural_wages.json").read_text(encoding="utf-8"))
FAKE = json.loads((HERE / "fake_universities.json").read_text(encoding="utf-8"))
IST = timezone(timedelta(hours=5, minutes=30))
NEW_RBI_RULE_FROM = datetime(2027, 1, 1, tzinfo=IST)
PIN_RESOURCE_ID = "6176ee09-3d56-4a3b-8115-21841576b2f6"

FRAUD_WORDS = {"FRAUD", "FROD", "FRAUDS", "SCAM", "DHOKA", "DHOKHA", "THAGI", "THAG", "CYBER", "UNAUTHORISED",
               "UNAUTHORIZED", "HACK", "HACKED", "फसवणूक", "फसवणुक", "धोखा", "धोका", "ठगी", "फ्रॉड", "सायबर"}
FRAUD_MONEY = {"PAISE", "PAISA", "PAISE", "KAT", "KATE", "KATLE", "GAYE", "GELE", "DEBIT", "DEBITED", "UPI", "OTP"}
WAGE_WORDS = {"NREGA", "MNREGA", "MGNREGA", "NAREGA", "MANREGA", "ROJGAR", "ROZGAR", "ROHYO", "MAJURI", "MAJOORI",
              "MAZDOORI", "MAJDURI", "MAZDURI", "VBGRAMG", "RAMG", "रोजगार", "मजुरी", "मजदूरी", "मनरेगा", "नरेगा",
              "रोहयो"}
RATION_WORDS = {"RATION", "RASHAN", "RESHAN", "DHANYA", "ANAJ", "GRAIN", "NFSA", "रेशन", "राशन", "धान्य", "अनाज"}
RATION_ASK = {"AAY", "ANTYODAYA", "ANTODAYA", "PHH", "PRIORITY", "PRADHANYA", "KITNA", "KITNE", "KITI", "KILO", "KG",
              "HAQ", "HAKK", "ENTITLEMENT", "FREE", "MOFAT", "MUFT", "KOTA", "QUOTA", "अंत्योदय", "प्राधान्य", "किती",
              "कितना", "हक्क", "हक", "मोफत", "मुफ्त", "किलो"}
PIN_WORDS = {"PIN", "PINCODE", "PINKOD", "पिन", "पिनकोड"}
UGC_WORDS = {"UGC", "FAKE", "BOGUS", "FARZI", "NAKLI", "BOGAS", "नकली", "बोगस", "फर्जी"}
UNI_WORDS = {"UNI", "UNIVERSITY", "UNIVERSITIES", "COLLEGE", "VIDYAPEETH", "VISHWAVIDYALAYA", "INSTITUTE", "DEGREE",
             "विद्यापीठ", "विश्वविद्यालय", "कॉलेज", "युनिव्हर्सिटी"}
STATE_NAMES = {s.upper(): s for s in WAGES["states"]}
STATE_NAMES.update({"MAHARASHTRA": "Maharashtra", "महाराष्ट्र": "Maharashtra", "UP": "Uttar Pradesh",
                    "उत्तर": "Uttar Pradesh", "MP": "Madhya Pradesh", "बिहार": "Bihar", "गुजरात": "Gujarat",
                    "राजस्थान": "Rajasthan", "कर्नाटक": "Karnataka", "TN": "Tamil Nadu", "WB": "West Bengal",
                    "DELHI": "Delhi", "केरळ": "Kerala", "केरल": "Kerala", "मध्य प्रदेश": "Madhya Pradesh",
                    "तमिळनाडू": "Tamil Nadu", "तमिलनाडु": "Tamil Nadu", "पंजाब": "Punjab", "हरियाणा": "Haryana",
                    "गोवा": "Goa", "तेलंगणा": "Telangana", "तेलंगाना": "Telangana", "ओडिशा": "Odisha",
                    "आंध्र प्रदेश": "Andhra Pradesh", "पश्चिम बंगाल": "West Bengal", "झारखंड": "Jharkhand",
                    "छत्तीसगड": "Chhattisgarh", "छत्तीसगढ़": "Chhattisgarh", "उत्तराखंड": "Uttarakhand",
                    "आसाम": "Assam", "असम": "Assam", "हिमाचल": "Himachal Pradesh"})
COMMON = {"UNIVERSITY", "INSTITUTE", "OF", "AND", "THE", "INDIA", "INDIAN", "OPEN", "DEEMED", "NATIONAL",
          "COLLEGE", "EDUCATION", "UNI", "VIDYAPEETH", "VISHWAVIDYALAYA", "MANAGEMENT", "TECHNOLOGY", "SCIENCE",
          "HIGHER", "STATE", "GOVERNMENT", "LTD", "IS", "KYA", "HAI", "REAL", "CHECK", "VALID", "ALTERNATIVE"}


def words_of(text: str) -> list[str]:
    return [w for w in re.split(r"[\s,.;:!?/()\-]+", (text or "").translate(INDIC_DIGITS).upper()) if w]


# ---------------- Bank fraud ----------------

def fraud_reply(words: list[str], now: float) -> str:
    future = {"2027", "NEW", "NAYA", "NAVIN"} & set(words)
    if datetime.fromtimestamp(now, IST) >= NEW_RBI_RULE_FROM or future:
        prefix = "From 1 Jan 2027: " if datetime.fromtimestamp(now, IST) < NEW_RBI_RULE_FROM else ""
        return (f"{prefix}Fraud debit? Tell bank + call 1930 within 5 days & if not your fault: zero loss. "
                "Loss up to Rs50k: 85% back, max Rs25,000. Src RBI")
    return ("Fraud debit? Call 1930 + your bank NOW. Reported in 3 working days & not your fault (no OTP shared) "
            "= zero loss. Bank credits in 10 days. Src RBI")


# ---------------- Rural jobs wage ----------------

def wage_reply(words: list[str]) -> str:
    joined = " ".join(words)
    state = next((STATE_NAMES[k] for k in sorted(STATE_NAMES, key=len, reverse=True)
                  if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", joined)), "Maharashtra")
    row = WAGES["states"].get(state)
    if not row:
        return "Rural jobs wage: send ROJGAR + state, e.g. ROJGAR MAHARASHTRA. Src Gazette SO 3518(E)"
    note = f" ({row['note']}: more)" if row.get("note") else ""
    return (f"Rural jobs (VB-G RAM G, replaced MGNREGA) {state}: Rs{row['wage']}/day from 1 Jul 2026{note}. "
            f"Up to {WAGES['days_per_household']} days/household/yr. Src Gazette")[:158]


# ---------------- Ration entitlement ----------------

def ration_reply(words: list[str]) -> str:
    wordset = set(words)
    members = next((int(w) for w in words if w.isdigit() and 0 < int(w) < 30), None)
    if wordset & {"AAY", "ANTYODAYA", "ANTODAYA", "अंत्योदय"}:
        return ("Antyodaya (AAY) card: 35kg grain per family per month, free till Dec 2028. "
                "Shop gives less? Complain to District Grievance Officer. Src NFSA")
    if members:
        return (f"Priority (PHH) card: 5kg grain/person/month, free. {members} people = {members * 5}kg/month. "
                "AAY card: 35kg/family. Free till Dec 2028. Src NFSA")
    return ("Ration (NFSA): Priority card 5kg/person/month, AAY card 35kg/family, free till Dec 2028. "
            "For your family send RATION PHH 4. Src NFSA")


# ---------------- PIN code ----------------

def pin_rows(pin: str) -> list[dict[str, Any]]:
    params = {"api-key": os.environ.get("DATA_GOV_API_KEY", ""), "format": "json", "limit": "20",
              "filters[pincode]": pin}
    url = f"https://api.data.gov.in/resource/{PIN_RESOURCE_ID}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "MissedCallCloud/1.0"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r).get("records", [])


def pin_reply(table: Any, pin: str, now: float) -> str:
    key = {"PK": f"CACHE#PIN#{pin}", "SK": "INFO"}
    try:
        cached = table.get_item(Key=key).get("Item")
        if cached:
            return str(cached["reply"])
    except Exception:
        pass
    try:
        rows = pin_rows(pin)
    except Exception:
        return "PIN lookup is slow right now. Please try again in a few minutes. Src India Post"
    if not rows:
        return f"PIN {pin} not found in India Post directory. Check the number. Src India Post"
    r0 = rows[0]
    names = [r["officename"] for r in rows]
    shown = ", ".join(names[:2]) + (f" +{len(names) - 2}" if len(names) > 2 else "")
    reply = (f"PIN {pin}: {r0['districtname'].title()} district, {r0['statename'].title()}. "
             f"Post offices: {shown}. Src India Post")
    if len(reply) > 150:
        reply = (f"PIN {pin}: {r0['districtname'].title()} district, {r0['statename'].title()}. "
                 f"{len(names)} post offices, e.g. {names[0]}. Src India Post")[:150]
    try:
        table.put_item(Item={**key, "reply": reply, "expires_at": int(now) + 30 * 86400})
    except Exception:
        pass
    return reply


# ---------------- Fake universities ----------------

def fake_uni_reply(words: list[str]) -> str:
    query = [w for w in words if w not in UGC_WORDS | UNI_WORDS | {"LIST", "CHECK", "KYA", "HAI", "AAHE", "KA", "KI"}]
    joined = " ".join(query)
    state = next((s for s in sorted({u["state"] for u in FAKE["universities"]}, key=len, reverse=True)
                  if s.upper() == joined or (joined and joined in {s.upper()})), None)
    if not state and joined in STATE_NAMES:
        state = STATE_NAMES[joined]
    if state:
        names = [u["name"] for u in FAKE["universities"] if u["state"] == state]
        if not names:
            return f"UGC fake universities list (Feb 2026) has none in {state}. Still check recognition at ugc.gov.in"
        listing = "; ".join(names)
        reply = f"UGC fake list, {state} ({len(names)}): {listing}. Src ugc.gov.in"
        if len(reply) > 150:
            reply = f"UGC fake list has {len(names)} in {state}. Send FAKE UNI + name to check one. Src ugc.gov.in"
        return reply
    if not query:
        return ("UGC lists 32 fake universities (Feb 2026). Send FAKE UNI + name, e.g. FAKE UNI RAJA ARABIC, "
                "or FAKE UNI MAHARASHTRA")
    significant = {w for w in query if w not in COMMON and len(w) > 2}
    best, best_score = None, 0
    for u in FAKE["universities"]:
        tokens = set(words_of(u["entry"]))
        score = len(significant & tokens)
        if score > best_score:
            best, best_score = u, score
    needed = 1 if len(significant) == 1 else 2
    if best and best_score >= needed:
        place = ", ".join(p.strip() for p in best["entry"].split(",")[1:3] if p.strip())[:30]
        return (f"WARNING: {best['name'][:60]} ({place}) is on UGC's FAKE universities list. Its degrees are "
                "not valid. Src ugc.gov.in")[:158]
    return (f"{joined.title()[:40]} is not on UGC's fake list (32 names, Feb 2026). Still check it is recognised "
            "at ugc.gov.in before paying fees")


def handle(table: Any, text: str, now: float | None = None) -> dict[str, Any] | None:
    now = now or time.time()
    words = words_of(text)
    if not words:
        return None
    wordset = set(words)
    if wordset & FRAUD_WORDS or ({"OTP"} & wordset and wordset & FRAUD_MONEY - {"OTP"}):
        return {"intent": "FRAUD", "reply": fraud_reply(words, now)}
    if wordset & UGC_WORDS and (wordset & UNI_WORDS or "UGC" in wordset):
        return {"intent": "FAKE_UNI", "reply": fake_uni_reply(words)}
    if wordset & WAGE_WORDS or ("RAM" in wordset and "G" in wordset):
        return {"intent": "WAGE", "reply": wage_reply(words)}
    if wordset & RATION_WORDS and (wordset & RATION_ASK or any(w.isdigit() for w in words)):
        return {"intent": "RATION_HAQ", "reply": ration_reply(words)}
    pin = next((w for w in words if re.fullmatch(r"\d{6}", w)), None)
    if pin and (wordset & PIN_WORDS or len(words) == 1):
        return {"intent": "PIN", "reply": pin_reply(table, pin, now)}
    return None
