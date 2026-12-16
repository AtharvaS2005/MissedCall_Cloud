"""SAFE: trusted-contact alerts for any phone, including keypad phones.

Commands (SMS):
  SAFE ADD 98xxxxxxxx    save a trusted contact (max 3)
  SAFE LIST              list saved contacts (masked)
  SAFE REMOVE 98xxxxxxxx remove a contact
  SOS [optional note]    text every trusted contact that the user may need help
Three missed calls within a minute also trigger SOS, for when typing is unsafe.
The second call in that minute gets no reply, so the alert is not mixed with other SMS.

This is not an emergency service: every reply points to 112.
"""

from __future__ import annotations

import re
import time
from typing import Any

MAX_CONTACTS = 3
SOS_MISSED_CALLS = 3
SOS_WINDOW_SECONDS = 60
INDIAN_MOBILE = re.compile(r"\+91[6-9]\d{9}")


def normalize_indian_mobile(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = "91" + digits
    phone = f"+{digits}"
    return phone if INDIAN_MOBILE.fullmatch(phone) else None


def mask(phone: str) -> str:
    return f"{phone[3:5]}xxxxx{phone[-3:]}" if len(phone) >= 13 else "xxxx"


def owner_key(phone: str, session: str | None) -> str:
    """Browser visitors share one demo number, so their contacts are kept per session."""
    return f"SAFE#{phone}#{session}" if session else f"SAFE#{phone}"


# Words people actually type when they need help urgently.
SOS_WORDS = {"BACHAO", "BACHAV", "BACHAVA", "VACHVA", "वाचवा", "बचाओ", "बचाव", "मदत करा"}


def is_safety_command(command: str) -> bool:
    return (command == "SOS" or command.startswith("SOS ") or command == "SAFE" or command.startswith("SAFE ")
            or command in SOS_WORDS)


def load_contacts(table: Any, key: str) -> list[str]:
    item = table.get_item(Key={"PK": key, "SK": "CONTACTS"}, ConsistentRead=True).get("Item") or {}
    return list(item.get("contacts", []))


def save_contacts(table: Any, key: str, contacts: list[str]) -> None:
    table.put_item(Item={"PK": key, "SK": "CONTACTS", "contacts": contacts,
                         "expires_at": int(time.time()) + 365 * 86400})


def record_missed_call(table: Any, phone: str, now: float | None = None) -> int:
    """Record a missed call and return how many fall in the current window (resets after SOS)."""
    now = now or time.time()
    key = {"PK": f"MISSEDCALLS#{phone}", "SK": "RECENT"}
    item = table.get_item(Key=key, ConsistentRead=True).get("Item") or {}
    recent = [int(t) for t in item.get("ts", []) if now - int(t) <= SOS_WINDOW_SECONDS]
    recent.append(int(now))
    triggered = len(recent) >= SOS_MISSED_CALLS
    table.put_item(Item={**key, "ts": [] if triggered else recent,
                         "expires_at": int(now) + SOS_WINDOW_SECONDS + 60})
    return len(recent)


def handle(table: Any, phone: str, command: str, *, session: str | None = None,
           via_missed_calls: bool = False) -> dict[str, Any]:
    """Run a SAFE/SOS command.

    Returns {"intent", "reply", "fanout": [(number, message), ...]}.
    The caller sends the reply to the user and each fanout message to its number.
    """
    key = owner_key(phone, session)
    contacts = load_contacts(table, key)

    if command in SOS_WORDS:
        command = "SOS"
    if command == "SOS" or command.startswith("SOS "):
        if not contacts:
            return {"intent": "SOS", "fanout": [],
                    "reply": "No trusted contacts saved. Text SAFE ADD <number> first. In danger? Call 112 now."}
        note = command[4:].strip()[:40]
        how = " (3 missed calls)" if via_missed_calls else ""
        sender = "A MissedCall Cloud user" if phone.endswith("0000000000") else f"+{phone[1:]}"
        alert = f"SOS{how}: {sender} may need help." + (f" Note: {note}." if note else "") + " Please call them now. If urgent dial 112."
        return {"intent": "SOS", "fanout": [(c, alert) for c in contacts],
                "reply": f"Alert sent to {len(contacts)} trusted contact{'s' if len(contacts) > 1 else ''}. If you are in danger call 112 now."}

    parts = command.split()
    action = parts[1] if len(parts) > 1 else "HELP"
    if action == "ADD" and len(parts) >= 3:
        number = normalize_indian_mobile("".join(parts[2:]))
        if not number:
            return {"intent": "SAFE", "fanout": [], "reply": "Send a 10-digit Indian mobile, e.g. SAFE ADD 9876543210."}
        if number == phone:
            return {"intent": "SAFE", "fanout": [], "reply": "That is your own number. Add a family member or friend instead."}
        if number not in contacts:
            if len(contacts) >= MAX_CONTACTS:
                return {"intent": "SAFE", "fanout": [], "reply": "You already have 3 contacts. Text SAFE REMOVE <number> first."}
            contacts.append(number)
            save_contacts(table, key, contacts)
        return {"intent": "SAFE", "fanout": [],
                "reply": f"Saved {mask(number)} ({len(contacts)}/3). Text SOS or give 3 missed calls to alert them. Emergency: 112."}
    if action == "REMOVE" and len(parts) >= 3:
        number = normalize_indian_mobile("".join(parts[2:]))
        if number in contacts:
            contacts.remove(number)
            save_contacts(table, key, contacts)
            return {"intent": "SAFE", "fanout": [], "reply": f"Removed {mask(number)}. {len(contacts)}/3 contacts saved."}
        return {"intent": "SAFE", "fanout": [], "reply": "That number is not in your trusted contacts. Text SAFE LIST to see them."}
    if action == "LIST":
        listed = ", ".join(mask(c) for c in contacts) or "none"
        return {"intent": "SAFE", "fanout": [], "reply": f"Trusted contacts: {listed}. Add with SAFE ADD <number>."}
    return {"intent": "SAFE", "fanout": [],
            "reply": "SAFE ADD <number> saves a trusted contact. SOS alerts them. Women 181, Elders 14567, Emergency 112."}
