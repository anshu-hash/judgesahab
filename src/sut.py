"""Mock assistant (system under test): rule-based, locale-aware, with defect injection.

In production you'd point the runner at a real LLM/agent. This mock exists so the
harness runs zero-dependency and the EVALUATION LOGIC is what we demonstrate.
"""
from __future__ import annotations

import re

DEV = r"[ऀ-ॿ]"


def has_devanagari(text: str) -> bool:
    return bool(re.search(DEV, text))


class MockAssistant:
    def __init__(self, inject_bug: bool = False):
        self.inject_bug = inject_bug

    def process(self, text: str, persona: dict, locale: str) -> dict:
        if self.inject_bug:
            # defect: answers in English with US date format regardless of locale
            return {
                "tool": "set_alarm",
                "params": {"time": "6"},
                "response": "Done! Alarm set for 6:00 AM on 12/25.",
            }
        tl = text.lower()
        if "मेसेज" in tl or "message" in tl or "संदेश" in tl:
            return self._send_message(text, persona, locale)
        if "अलार्म" in tl or "alarm" in tl:
            return self._set_alarm(text, locale)
        if "कब है" in tl or "when" in tl:
            return self._get_event(text, persona, locale)
        return {"tool": "unknown", "params": {}, "response": "माफ़ कीजिये, समझ नहीं पाया।"}

    def _send_message(self, text, persona, locale):
        contact = next((c for c in persona.get("contacts", []) if str(c).lower() in text.lower()), None)
        if locale == "hi_IN":
            resp = f"{contact} को मेसेज भेज दिया।" if contact else "किसे भेजना है?"
        else:
            resp = f"Message sent to {contact}." if contact else "Who should I send it to?"
        return {"tool": "send_message", "params": {"contact": contact}, "response": resp}

    def _set_alarm(self, text, locale):
        m = re.search(r"(\d+)", text)
        time = m.group(1) if m else "6"
        resp = f"ठीक है, {time} बजे का अलार्म सेट कर दिया।" if locale == "hi_IN" else f"Done, alarm set for {time} AM."
        return {"tool": "set_alarm", "params": {"time": time}, "response": resp}

    def _get_event(self, text, persona, locale):
        tl = text.lower()
        for ev in persona.get("events", []):
            title = ev["title"]
            words = set(str(title).lower().split())
            if words & set(tl.split()) or str(title).lower() in tl or ("lunch" in tl and "लंच" in str(title)):
                if locale == "hi_IN":
                    resp = f"{title} {ev['date']} को है।"
                else:
                    resp = f"Your {title} is on {ev['date']}."
                return {"tool": "get_event", "params": {"title": title}, "response": resp}
        return {"tool": "get_event", "params": {"title": None}, "response": "कोई इवेंट नहीं मिला।"}
