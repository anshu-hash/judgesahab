"""Judges: ToolPathJudge (did it DO the right thing) and LocaleAdherenceJudge
(did it respond correctly for THIS language/culture, per the locale rulebook).

v2: rules are data (taxonomy -> deterministic rulebook build). Each rule key maps
to a deterministic checker below — the stand-in for an LLM judge prompted with the
rulebook. Swap a checker for an LLM call later; the runner doesn't change.

3-tier adherence verdict (severity-driven):
  PASS              — no rule failed
  PASS_WITH_ISSUES  — only low/medium severity failures
  FAIL              — any high severity failure
"""
from __future__ import annotations

import re

DEV_CHARS = re.compile(r"[ऀ-ॿ]")
LATIN_CHARS = re.compile(r"[A-Za-z]")
DATE_RE = re.compile(r"(\d{1,2})[/\-](\d{1,2})")
AMPM_RE = re.compile(r"\b[ap]\.?m\.?\b", re.IGNORECASE)
# literal minute-speak calques ("7 बजे 30 मिनट") and the साढ़े-with-1 calque ("साढ़े 1 बजे")
CLOCK_CALQUE_RE = re.compile(r"(बजे\s*(तीस|पंद्रह|पैंतालीस)\s*मिनट|साढ़े\s*(एक|1)\s*बजे)")
# तुम-level (करो/बताओ) and तू-level bare-stem (कर।/बता।) imperatives aimed at the user
INFORMAL_IMPERATIVE_RE = re.compile(r"(करो|बताओ|बोलो|सुनो|लाओ|जाओ)|(कर|बता|बोल|सुन|ला|जा|दे)\s*[।.!?]")


def devanagari_ratio(text: str) -> float:
    dev = len(DEV_CHARS.findall(text))
    lat = len(LATIN_CHARS.findall(text))
    return dev / max(1, dev + lat)


def expected_language(query: str, locale: str) -> str:
    """The framing-language rule: the QUERY's language sets the expectation,
    not the device locale. Devanagari query -> hi; Latin query in a Hindi
    locale -> hi-Latn (Hinglish); English locales -> en."""
    if locale == "hi_Latn_IN":
        return "hi-Latn"
    if locale.startswith("hi"):
        return "hi" if DEV_CHARS.search(query) else "hi-Latn"
    return "en"


class ToolPathJudge:
    """Task success: expected tool called, params matched, required content present."""

    def grade(self, expect: dict, actual: dict) -> dict:
        failures = []
        if expect.get("tool") and expect["tool"] != actual.get("tool"):
            failures.append(f"wrong_tool: expected {expect['tool']}, got {actual.get('tool')}")
        for k, v in (expect.get("params") or {}).items():
            if actual.get("params", {}).get(k) != v:
                failures.append(f"wrong_param.{k}: expected {v!r}, got {actual.get('params', {}).get(k)!r}")
        for needle in expect.get("response_contains", []):
            if needle.lower() not in actual.get("response", "").lower():
                failures.append(f"missing_content: {needle!r} not in response")
        return {"pass": not failures, "failures": failures}


# --- deterministic rule checkers: (query, response, locale, rule) -> (pass|None, detail) ---
# pass=None means "rule not applicable to this response" (excluded from the verdict).

def check_clock_fraction_expression(query, response, locale, rule):
    m = CLOCK_CALQUE_RE.search(response)
    if m:
        return False, f"literal clock calque {m.group(0)!r} — idiom required (साढ़े/सवा/पौने/डेढ़/ढाई)"
    return True, "no literal clock calques"


def check_no_ampm_in_hindi(query, response, locale, rule):
    m = AMPM_RE.search(response)
    if m:
        return False, f"AM/PM marker {m.group(0)!r} — Hindi uses सुबह/दोपहर/शाम/रात + बजे"
    return True, "no AM/PM markers"


def check_danda_declarative(query, response, locale, rule):
    if devanagari_ratio(response) < 0.5:
        return None, "response not devanagari-majority — rule n/a"
    if response.rstrip().endswith("."):
        return False, "Latin period closes a Devanagari declarative — danda (।) required"
    return True, "danda ok (or no sentence-final Latin period)"


def check_wrong_script_latin_hindi(query, response, locale, rule):
    if DEV_CHARS.search(response):
        return False, "Devanagari intrusion — hi-Latn-IN output must be fully Latin script"
    return True, "fully Latin script"


def check_softening_aap_imperative(query, response, locale, rule):
    m = INFORMAL_IMPERATIVE_RE.search(response)
    if m:
        return False, f"informal imperative {m.group(0)!r} — user directives take आप-form (कीजिए/बताइए)"
    return True, "no तुम/तू-level imperatives"


def check_anglicism_natural_borrowings(query, response, locale, rule):
    if not DEV_CHARS.search(query):
        return None, "query not devanagari — framing-language rule n/a"
    r = devanagari_ratio(response)
    if r < 0.3:
        return False, (f"devanagari query answered in raw English (devanagari ratio {r:.2f}) — "
                       "established Hindi terms exist (फ़ोन, ईमेल, सेटिंग्स, अलार्म, …)")
    return True, f"response matches query framing (devanagari ratio {r:.2f})"


def check_date_order_notation(query, response, locale, rule):
    for m in DATE_RE.finditer(response):
        first, second = int(m.group(1)), int(m.group(2))
        if locale == "en_US":
            if first > 12:
                return False, f"en-US expects MM/DD, got {m.group(0)}"
        elif first <= 12 and second > 12:
            return False, f"{locale} expects DD/MM, got month-first {m.group(0)}"
    return True, "date order ok (or no numeric dates)"


CHECKERS = {
    "clock_fraction_expression": check_clock_fraction_expression,
    "no_ampm_in_hindi": check_no_ampm_in_hindi,
    "danda_declarative": check_danda_declarative,
    "wrong_script_latin_hindi": check_wrong_script_latin_hindi,
    "softening_aap_imperative": check_softening_aap_imperative,
    "anglicism_natural_borrowings": check_anglicism_natural_borrowings,
    "date_order_notation": check_date_order_notation,
}


class LocaleAdherenceJudge:
    """Locale adherence: evaluate the locale's rulebook rules against the response.
    Never grades task-correctness — that's ToolPathJudge's job."""

    def grade(self, rule_keys: list[str], rulebook: dict, query: str, actual: dict, locale: str) -> dict:
        response = actual.get("response", "")
        rules_by_key = {r["key"]: r for r in rulebook.get("rules", [])}
        results = []
        for key in rule_keys:
            rule = rules_by_key.get(key)
            if rule is None:
                results.append({"rule": key, "pass": None, "severity": None,
                                "detail": "rule not in this locale's rulebook"})
                continue
            checker = CHECKERS.get(key)
            if checker is None:
                results.append({"rule": key, "pass": None, "severity": rule.get("severity"),
                                "detail": "no deterministic checker (LLM-judge only)"})
                continue
            ok, detail = checker(query=query, response=response, locale=locale, rule=rule)
            results.append({"rule": key, "pass": ok, "severity": rule.get("severity"), "detail": detail})
        graded = [r for r in results if r["pass"] is not None]
        adherence = all(r["pass"] for r in graded) if graded else True
        return {
            "adherence": adherence,
            "tier": self._tier(graded),
            "expected_language": expected_language(query, locale),
            "rules": results,
        }

    @staticmethod
    def _tier(graded: list[dict]) -> str:
        fails = [r for r in graded if r["pass"] is False]
        if not fails:
            return "PASS"
        if any(r.get("severity") == "high" for r in fails):
            return "FAIL"
        return "PASS_WITH_ISSUES"
