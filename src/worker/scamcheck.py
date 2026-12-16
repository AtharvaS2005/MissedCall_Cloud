"""Check a suspicious SMS before acting on it, in one SMS.

A person forwards a message they received (a fake KYC warning, a lottery win, a fake PM-KISAN
link) and gets back what looks wrong with it and what to do. It works two ways:
- Explicitly: CHECK <message>, JANCH <message>, तपासा <message> and similar.
- Automatically: a forwarded message that carries strong scam signs, such as a link plus a request
  for an OTP, is checked even without a prefix, because a keypad-phone user often just forwards it.

The check is deterministic: named warning signs from common fraud patterns, never a guess about
who sent it. It never says a message is safe, only that no common warning sign was found. Every
reply points to 1930, the national cyber fraud helpline.
"""

from __future__ import annotations

import re
from typing import Any

from community import INDIC_DIGITS

# First word that asks for a check. Words that already mean something else are left out:
# FAKE (FAKE UNI), SCAM and FRAUD (what to do after losing money).
CHECK_WORDS = {"CHECK", "CHEK", "JANCH", "JAANCH", "TAPAS", "TAPASA", "TAPASUN", "VERIFY", "SPAM",
               "जांच", "जाँच", "तपासा", "तपास", "चेक"}

# Links: anything with a scheme or www, URL shorteners, and cheap top-level domains scammers favour.
FULL_LINK = re.compile(r"(?:HTTPS?://|WWW\.)([A-Z0-9.-]+)")
OTHER_LINK = re.compile(r"\b(?:BIT\.LY|TINYURL|CUTT\.LY|T\.LY|IS\.GD|RB\.GY|WA\.ME|T\.ME)\b|"
                        r"\b[A-Z0-9-]{2,}\.(?:XYZ|TOP|CLICK|LINK|ONLINE|SITE|SHOP|LIVE|ICU|INFO|BUZZ|APK)\b")
OFFICIAL_HOST = re.compile(r"(?:^|\.)(?:GOV\.IN|NIC\.IN)$")

# Each sign: (short label used in the reply, pattern over the upper-cased message).
SIGNS: list[tuple[str, re.Pattern[str]]] = [
    ("app download", re.compile(r"\.APK\b|DOWNLOAD (?:THE )?APP|INSTALL (?:THE )?APP|ANYDESK|TEAMVIEWER|QUICKSUPPORT")),
    ("asks OTP/PIN", re.compile(r"\bOTP\b|\bCVV\b|\bUPI PIN\b|\bATM PIN\b|\bPIN\b.*\b(?:SHARE|SEND|BATA|SANGA)|"
                                r"PASSWORD|ओटीपी|पिन बता")),
    ("block threat", re.compile(r"\bKYC\b|BLOCK|SUSPEND|DEACTIVAT|DISCONNECT|EXPIR|BAND HO|BAND KEL|"
                                r"\bCUT\b.*(?:TONIGHT|TODAY)|ब्लॉक|बंद हो|बंद केल")),
    ("prize/lottery", re.compile(r"LOTTERY|LOTERY|JACKPOT|\bPRIZE|\bWON\b|\bWIN\b|WINNER|LUCKY DRAW|\bKBC\b|INAAM|"
                                 r"INAM\b|CASHBACK|REWARD|GIFT|लॉटरी|इनाम|बक्षीस")),
    ("asks payment", re.compile(r"PROCESSING FEE|REGISTRATION FEE|\bFEE\b|\bPAY\b|PAYMENT|SCAN (?:THE )?QR|"
                                r"\bQR\b|SEND RS|BHEJO|PAISE BHEJ|TRANSFER|शुल्क|फी भर")),
    ("urgency", re.compile(r"URGENT|IMMEDIATELY|WITHIN 24|24 HOURS|24 HRS|TODAY ONLY|LAST CHANCE|TONIGHT|"
                           r"TURANT|ABHI|LAGECH|AAJCH|तुरंत|लगेच|आज रात")),
    ("call a number", re.compile(r"\b(?:CALL|CONTACT|WHATSAPP|PHONE KARO|PHONE KARA|CALL KARO|CALL KARA)\b"
                                 r"\D{0,25}(?:\+?91[\s-]?)?[6-9]\d{9}\b")),
    ("job/loan offer", re.compile(r"WORK FROM HOME|PART TIME|PART-TIME|EARN RS|DAILY INCOME|INSTANT LOAN|"
                                  r"PRE-?APPROVED|LOAN APPROVED|घर बैठे")),
]

STRONG = {"link", "app download", "asks OTP/PIN"}


def words_of(text: str) -> list[str]:
    return [w for w in re.split(r"[\s,;:!/()]+", (text or "").translate(INDIC_DIGITS).upper()) if w]


def has_risky_link(upper: str) -> bool:
    """True for a link that isn't to an official .gov.in / .nic.in site. Look-alikes such as
    PMKISAN.GOV.IN.XYZ or PMKISAN-GOV.IN.CLICK still count."""
    if OTHER_LINK.search(upper):
        return True
    return any(not OFFICIAL_HOST.search(host.rstrip(".")) for host in FULL_LINK.findall(upper))


def find_signs(text: str) -> list[str]:
    upper = (text or "").translate(INDIC_DIGITS).upper()
    signs = ["link"] if has_risky_link(upper) else []
    return signs + [label for label, pattern in SIGNS if pattern.search(upper)]


def verdict(signs: list[str]) -> str:
    """LIKELY_SCAM, CAREFUL or NO_SIGNS."""
    strong = STRONG & set(signs)
    if len(signs) >= 3 or (strong and len(signs) >= 2):
        return "LIKELY_SCAM"
    if signs:
        return "CAREFUL"
    return "NO_SIGNS"


def reply_for(signs: list[str]) -> str:
    level = verdict(signs)
    shown = " + ".join(signs[:3])
    if level == "LIKELY_SCAM":
        return (f"LIKELY SCAM: {shown}. Don't click, reply, pay or share OTP. Banks & govt never ask OTP. "
                "Lost money? Call 1930")
    if level == "CAREFUL":
        return (f"BE CAREFUL: {shown}. Don't click links or pay. Check with your bank or office directly. "
                "Never share OTP. Fraud? 1930")
    return ("No common scam sign found, but that doesn't mean it is genuine. Never share OTP/PIN or pay "
            "to claim money. Fraud? Call 1930")


def handle(text: str) -> dict[str, Any] | None:
    """Return a scam-check reply, or None if this message is not a check request."""
    words = words_of(text)
    if not words:
        return None
    explicit = words[0] in CHECK_WORDS and len(words) >= 3
    body = text.split(None, 1)[1] if explicit else text
    signs = find_signs(body)
    # "CHECK PANI WAGLE" and "CHECK AQI THANE" are other commands: a short check with no warning
    # sign is left for them. A forwarded message is long, so it still gets an answer.
    if explicit and (signs or len(words) >= 7):
        return {"intent": "SCAM_CHECK", "reply": reply_for(signs), "signs": signs}
    # Without a prefix, only step in when the message itself clearly looks like a scam SMS, so that
    # ordinary questions ("mere paise kat gaye", "KANDA LASALGAON") keep their own answers.
    strong = STRONG & set(signs)
    if len(signs) >= 3 or ("link" in strong and len(signs) >= 2):
        return {"intent": "SCAM_CHECK", "reply": reply_for(signs), "signs": signs}
    return None
