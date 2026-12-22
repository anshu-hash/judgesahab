"""Deterministic rulebook build: taxonomy.yaml -> per-locale rulebook artifacts.

Mirrors the real system: the taxonomy is the source of truth, rulebooks are
BUILD ARTIFACTS (never hand-edited). Deterministic = same taxonomy in, same
rulebook out: rules sorted by key, content-hash version, no timestamps.
Every judge result carries rulebook_version so stale-rulebook results are detectable.
"""
from __future__ import annotations

import hashlib
import os
import re

import yaml

# scenario locale id -> taxonomy applicable_locale_descriptor token
LOCALE_TO_DESCRIPTOR = {
    "hi_IN": "hi-IN",
    "hi_Latn_IN": "hi-Latn-IN",
    "en_US": "en-US",
    "en_IN": "en-IN",
}


def rulebook_version(rules: list[dict]) -> str:
    """Content hash of the exact rule set — changes iff any rule changes."""
    h = hashlib.sha256()
    for rule in sorted(rules, key=lambda r: r["key"]):
        h.update(yaml.safe_dump(rule, sort_keys=True, allow_unicode=True).encode("utf-8"))
    return h.hexdigest()[:8]


def rules_for_locale(taxonomy: list[dict], locale: str) -> list[dict]:
    """Filter taxonomy rules whose descriptor lists this locale (token-exact)."""
    descriptor = LOCALE_TO_DESCRIPTOR.get(locale)
    if descriptor is None:
        return []
    token = re.escape(descriptor)
    return [r for r in taxonomy
            if re.search(rf"(^|\|){token}($|\|)", r.get("applicable_locale_descriptor", ""))]


def build_rulebooks(data_dir: str = "data", locales: list[str] | None = None) -> dict:
    """Build data/rulebooks/<locale>.yaml from taxonomy.yaml. Returns {locale: doc}."""
    with open(os.path.join(data_dir, "taxonomy.yaml"), encoding="utf-8") as f:
        taxonomy = yaml.safe_load(f)
    out_dir = os.path.join(data_dir, "rulebooks")
    os.makedirs(out_dir, exist_ok=True)
    built = {}
    for locale in (locales or sorted(LOCALE_TO_DESCRIPTOR)):
        rules = rules_for_locale(taxonomy, locale)
        doc = {
            "rulebook_version": rulebook_version(rules),
            "locale": locale,
            "source": "taxonomy.yaml (deterministic build — do not hand-edit)",
            "rules": rules,
        }
        with open(os.path.join(out_dir, f"{locale}.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(doc, f, sort_keys=False, allow_unicode=True)
        built[locale] = doc
    return built
