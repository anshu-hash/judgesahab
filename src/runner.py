"""Runner: personas + scenario packs + built rulebooks -> execute -> grade -> report.

v2: rulebooks are deterministic build artifacts (src/rulebook.py) — the judge always
runs against the CURRENT taxonomy, and every result carries the rulebook_version it
was judged with plus the expected-language stamp from the framing-language rule.
Verdicts are 3-tier: PASS / PASS_WITH_ISSUES / FAIL (severity-driven).
"""
from __future__ import annotations

import glob
import os

import yaml

from .judges import LocaleAdherenceJudge, ToolPathJudge
from .rulebook import build_rulebooks
from .sut import MockAssistant


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


class Runner:
    def __init__(self, data_dir: str = "data"):
        self.data_dir = data_dir
        self.personas = {p["id"]: p for p in load_yaml(os.path.join(data_dir, "personas.yaml"))}
        self.rulebooks = build_rulebooks(data_dir)
        self.scenarios = []
        for path in sorted(glob.glob(os.path.join(data_dir, "scenarios_*.yaml"))):
            self.scenarios += load_yaml(path)
        self.tool_judge = ToolPathJudge()
        self.locale_judge = LocaleAdherenceJudge()

    def check_entities(self, sc: dict, persona: dict) -> list[str]:
        missing = []
        for req in sc.get("required_entities", []):
            kind, name = req.split(".", 1)
            name = name.replace("_", " ")
            items = persona.get(kind, [])
            names = [str(i["title"]) if isinstance(i, dict) else str(i) for i in items]
            if not any(name in n or n in name for n in names):
                missing.append(req)
        return missing

    def run_scenario(self, sc: dict) -> dict:
        persona = self.personas.get(sc["persona"])
        missing = self.check_entities(sc, persona) if persona else ["persona"]
        if missing:
            return {"id": sc["id"], "locale": sc["locale"], "verdict": "ERROR",
                    "detail": f"missing required_entities: {missing}"}

        sut = MockAssistant(inject_bug=sc.get("inject_bug", False))
        trajectories = []
        for turn in sc["turns"]:
            actual = sut.process(turn["user"], persona, sc["locale"])
            trajectories.append({"user": turn["user"], "actual": actual})

        last = trajectories[-1]["actual"]
        last_query = sc["turns"][-1]["user"]
        expect = sc["turns"][-1].get("expect", {})
        task = self.tool_judge.grade(expect, last)
        rulebook = self.rulebooks.get(sc["locale"], {"rules": [], "rulebook_version": "none"})
        adherence = self.locale_judge.grade(
            sc.get("taxonomy", []), rulebook, last_query, last, sc["locale"]
        )

        if sc.get("expect_locale_failure"):
            verdict = "PASS" if not adherence["adherence"] else "FAIL"
            detail = "defect correctly DETECTED by judge" if verdict == "PASS" else "defect MISSED by judge"
        elif not task["pass"]:
            verdict = "FAIL"  # task success is a hard gate
            detail = "; ".join(task["failures"])
        else:
            verdict = adherence["tier"]  # PASS | PASS_WITH_ISSUES | FAIL (severity-driven)
            detail = "; ".join(r["detail"] for r in adherence["rules"] if r["pass"] is False) or "all good"

        return {
            "id": sc["id"], "locale": sc["locale"], "verdict": verdict,
            "task_success": task["pass"], "task_failures": task["failures"],
            "locale_adherence": adherence["adherence"], "adherence_tier": adherence["tier"],
            "expected_language": adherence["expected_language"],
            "rulebook_version": rulebook.get("rulebook_version"),
            "rule_results": adherence["rules"],
            "trajectory": trajectories, "detail": detail,
        }

    def run_all(self) -> dict:
        results = [self.run_scenario(sc) for sc in self.scenarios]
        by_locale = {}
        for r in results:
            loc = r["locale"]
            s = by_locale.setdefault(loc, {"pass": 0, "pass_with_issues": 0, "fail": 0, "error": 0, "total": 0})
            s["total"] += 1
            s[r["verdict"].lower()] += 1
        green = sum(1 for r in results if r["verdict"] in ("PASS", "PASS_WITH_ISSUES"))
        return {
            "results": results, "by_locale": by_locale,
            "green": green,
            "passed": sum(1 for r in results if r["verdict"] == "PASS"),
            "total": len(results),
            "rulebook_versions": {loc: rb["rulebook_version"] for loc, rb in self.rulebooks.items()},
        }

    def run_consistency(self, runs: int = 5) -> dict:
        """Consistency qualification: N runs per scenario; a scenario is QUALIFIED only
        if its verdict is stable across every run. Single-run verdicts on a flaky
        scenario aren't trustworthy — with a real LLM SUT this is where flakiness shows."""
        verdicts = {}
        for _ in range(runs):
            for sc in self.scenarios:
                r = self.run_scenario(sc)
                verdicts.setdefault(r["id"], []).append(r["verdict"])
        return {sid: {"runs": v, "stable": len(set(v)) == 1} for sid, v in verdicts.items()}
