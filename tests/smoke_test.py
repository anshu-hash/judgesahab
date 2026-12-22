"""Smoke test: deterministic rulebook build + full fleet run + consistency qualification."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.runner import Runner

runner = Runner()
report = runner.run_all()

MARK = {"PASS": "✅", "PASS_WITH_ISSUES": "🔶", "FAIL": "❌", "ERROR": "⚠️ "}

print("=" * 84)
print("JUDGESAHAB v2 — eval fleet report")
print("rulebooks: " + ", ".join(f"{loc}@{ver}" for loc, ver in sorted(report["rulebook_versions"].items())))
print("=" * 84)
for r in report["results"]:
    print(f"{MARK[r['verdict']]} [{r['locale']}] {r['id']:16s} task={r.get('task_success')} "
          f"tier={r.get('adherence_tier', '-')} expected_lang={r.get('expected_language', '-')}")
    for rr in r.get("rule_results", []):
        sym = "✓" if rr["pass"] else ("·" if rr["pass"] is None else "✗")
        sev = f"[{rr['severity']}]" if rr.get("severity") else ""
        print(f"      {sym} {rr['rule']:34s} {sev:8s} {rr['detail']}")
    if r["verdict"] == "FAIL" and r.get("task_failures"):
        print(f"      ✗ task failures: {r['task_failures']}")
    if r["id"] == "hi_defect_01":
        print(f"      → {r['detail']}")

print("-" * 84)
for loc, s in report["by_locale"].items():
    print(f"  {loc:8s} pass={s['pass']} pass_with_issues={s['pass_with_issues']} fail={s['fail']} error={s['error']} (n={s['total']})")
print("-" * 84)
defects = [r for r in report["results"] if "defect" in r["id"]]
detected = sum(1 for r in defects if r["verdict"] == "PASS")
clean = report["passed"] - detected
print(f"FLEET: {report['green']}/{report['total']} scenarios green "
      f"({clean} clean PASS + {detected}/{len(defects)} planted defects detected)")

# consistency qualification: 5 runs per scenario, verdict must be stable
consistency = runner.run_consistency(runs=5)
unstable = {sid: c for sid, c in consistency.items() if not c["stable"]}
print("-" * 84)
if unstable:
    print(f"CONSISTENCY: {len(unstable)} UNSTABLE scenario(s) — not qualified:")
    for sid, c in unstable.items():
        print(f"  ✗ {sid}: {c['runs']}")
else:
    print(f"CONSISTENCY: all {len(consistency)} scenarios stable across 5 runs — QUALIFIED")

# markdown report artifact
lines = ["# JudgeSahab v2 — eval report\n",
         "Rulebooks: " + ", ".join(f"`{loc}@{ver}`" for loc, ver in sorted(report["rulebook_versions"].items())) + "\n",
         "| scenario | locale | task success | adherence tier | expected lang | verdict |",
         "|---|---|---|---|---|---|"]
for r in report["results"]:
    lines.append(f"| {r['id']} | {r['locale']} | {r.get('task_success')} | {r.get('adherence_tier', '-')} "
                 f"| {r.get('expected_language', '-')} | {r['verdict']} |")
cons_line = "all stable over 5 runs" if not unstable else f"{len(unstable)} unstable"
lines.append(f"\n**Fleet: {report['green']}/{report['total']} green ({clean} clean PASS + {detected}/{len(defects)} planted defects detected). "
             f"Consistency: {cons_line}.**\n")
Path("tests/report.md").write_text("\n".join(lines), encoding="utf-8")
print("report saved → tests/report.md")
