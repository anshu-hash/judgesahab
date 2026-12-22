# JudgeSahab 🛡️ — a locale-aware LLM evaluation harness

A **locale-aware LLM evaluation harness**: scenario suites × per-locale language rulebooks × trajectory grading. It answers two questions at once — *did the assistant do the right thing?* and *did it respond correctly for this language and culture?*

```
personas (simulated users + device state) + scenario packs (native phrasing)
   → run the system under test → trajectory (every step recorded)
   → ToolPathJudge (task success) + LocaleAdherenceJudge (locale rulebook)
   → 3-tier verdicts × rulebook_version-stamped fleet report × consistency qualification
```

**Why this exists:** production assistant evaluation isn't one accuracy number — it's scenario suites × locale-specific language rules × graded trajectories, gated on a schedule. This repo is that shape, built small.

## Quickstart

```bash
pip install -r requirements.txt   # just PyYAML
python tests/smoke_test.py        # builds rulebooks, runs the fleet + 5-run consistency, writes tests/report.md
```

## Verified fleet report (9/9 green — 8 clean + 1 planted defect caught)

```
rulebooks: en_IN@eef9807a, en_US@eef9807a, hi_IN@0caa8d7e, hi_Latn_IN@fa6a4be7
✅ [en_IN] enIN_alarm_01    task=True tier=PASS expected_lang=en
✅ [en_IN] enIN_msg_01      task=True tier=PASS expected_lang=en
✅ [en_IN] enIN_event_01    task=True tier=PASS expected_lang=en
      ✓ date_order_notation                [medium] date order ok (or no numeric dates)
✅ [en_US] enUS_alarm_01    task=True tier=PASS expected_lang=en
✅ [en_US] enUS_event_01    task=True tier=PASS expected_lang=en
      ✓ date_order_notation                [medium] date order ok (or no numeric dates)
✅ [hi_IN] hi_msg_01        task=True tier=PASS expected_lang=hi
      ✓ anglicism_natural_borrowings       [low]    response matches query framing (devanagari ratio 1.00)
      ✓ danda_declarative                  [low]    danda ok (or no sentence-final Latin period)
✅ [hi_IN] hi_alarm_01      task=True tier=PASS expected_lang=hi
      ✓ no_ampm_in_hindi                   [low]    no AM/PM markers
      ✓ danda_declarative                  [low]    danda ok (or no sentence-final Latin period)
      ✓ softening_aap_imperative           [medium] no तुम/तू-level imperatives
✅ [hi_IN] hi_event_01      task=True tier=PASS expected_lang=hi
      ✓ danda_declarative                  [low]    danda ok (or no sentence-final Latin period)
✅ [hi_IN] hi_defect_01     task=True tier=PASS_WITH_ISSUES expected_lang=hi
      ✗ anglicism_natural_borrowings       [low]    devanagari query answered in raw English (devanagari ratio 0.00)
      ✗ no_ampm_in_hindi                   [low]    AM/PM marker 'AM' — Hindi uses सुबह/दोपहर/शाम/रात + बजे
      · danda_declarative                  [low]    response not devanagari-majority — rule n/a
      → defect correctly DETECTED by judge
FLEET: 9/9 scenarios green (8 clean PASS + 1/1 planted defects detected)
CONSISTENCY: all 9 scenarios stable across 5 runs — QUALIFIED
```

**The headline result:** the fleet passes 8 well-behaved scenarios AND catches the planted defect — `hi_defect_01` is an assistant that answers a Hindi query in English with an AM/PM time. Two things to notice:

- **It is flagged as `PASS_WITH_ISSUES`, not `FAIL`** — both violated rules are `low` severity in the taxonomy, so the tier reflects real-world impact: the action succeeded, the language was wrong. Raise either rule's severity to `high` and the same response becomes `FAIL`.
- **`danda_declarative` reports `n/a` (·), not a pass** — a rule that doesn't apply to a response is recorded as not-applicable, never silently counted as passing.

For a defect-injection scenario, "PASS" means *the judge caught it*; the scenario would FAIL if the judge missed it.

## Architecture

| Piece | File | What it does |
|---|---|---|
| **Personas** | `data/personas.yaml` | simulated users with contacts/events (device state); scenarios declare `required_entities` so they fail loudly when personas drift |
| **Scenario packs** | `data/scenarios_<locale>.yaml` | per-locale scenarios in **native phrasing** (never machine-translated) with expected tools, params, and content |
| **Taxonomy** | `data/taxonomy.yaml` | the source of truth: owned rules with per-locale scope descriptors, severities, and labeled PASS/FAIL examples |
| **Rulebook build** | `src/rulebook.py` → `data/rulebooks/<locale>.yaml` | **deterministic build step**: taxonomy → per-locale rulebook artifacts (sorted, content-hash `rulebook_version`, no timestamps — never hand-edited) |
| **SUT** | `src/sut.py` | mock assistant (rule-based, locale-aware) — swappable for a real LLM/agent via the same interface |
| **Judges** | `src/judges.py` | **ToolPathJudge** (tool + params + content) and **LocaleAdherenceJudge** (rule-keyed checker registry, severity-aware 3-tier verdict, expected-language stamp) |
| **Runner** | `src/runner.py` | entity grounding → execute → grade → per-locale fleet summary + **consistency qualification** (5-run stability) |
| **Report** | `tests/report.md` | markdown artifact generated per run, stamped with rulebook versions |

## The key design decisions

- **Task success and locale adherence are separate verdicts.** A correct action in the wrong register/script/format is still a failure — averages hide that. The locale judge never grades task-correctness.
- **Verdicts are 3-tier, severity-driven.** `PASS` / `PASS_WITH_ISSUES` (only low/medium failures) / `FAIL` (any high-severity failure, or task failure — task success is a hard gate). Not every violation is a blocker; the tier says which are.
- **The framing-language rule: the query's language sets the expectation, not the device locale.** Every result carries an `expected_language` stamp (Devanagari query → `hi`, Latin query in a Hindi locale → `hi-Latn`, …) and checkers reason about the query/response pair, not the locale alone.
- **Rulebooks are build artifacts with versions.** The taxonomy is hand-maintained; rulebooks are rebuilt deterministically every run and every result carries the `rulebook_version` it was judged with — stale-rulebook results are detectable by construction.
- **Scenarios declare `required_entities`.** Tests fail loudly when the persona changes underneath them (maintainability).
- **Defect injection is a first-class scenario type.** If your judge can't catch a planted violation, it can't catch real ones.
- **Consistency qualification before trust.** A scenario's verdict only counts when it's stable across 5 runs — single-run verdicts on a flaky scenario aren't trustworthy. (The mock SUT is deterministic so everything qualifies here; with a real LLM this is where flakiness shows.)

## Extend it

- **Point at a real LLM:** replace `MockAssistant.process` with an Ollama call — the judges and runner don't change
- **New locale:** add `scenarios_<locale>.yaml` + persona + a descriptor mapping in `src/rulebook.py`
- **New rule:** add a taxonomy entry (key, owner, descriptor, severity, PASS/FAIL examples) + a checker in `src/judges.py` `CHECKERS` — the rulebook build picks it up automatically

## Known coverage gaps (stated, not hidden)

| Rule | Rulebook | Scenario exercising it |
|---|---|---|
| `clock_fraction_expression` (साढ़े/डेढ़/ढाई idioms) | hi_IN, hi_Latn_IN | ❌ none yet |
| `wrong_script_latin_hindi` (hi-Latn must be fully Latin) | hi_Latn_IN | ❌ none yet — no hi-Latn-IN scenario pack |

Every other rule is exercised by at least one scenario. A rulebook rule with no scenario is a coverage gap, the same thing a production coverage dashboard would show.

## Roadmap

- [ ] `scenarios_hi_Latn_IN.yaml` pack (Hinglish) + a clock-idiom scenario → closes both gaps above
- [ ] Real LLM as the system under test (Ollama) — the consistency qualification becomes meaningful when outputs vary
- [ ] Majority-vote judging (N samples, finding counts only with evidence + majority)
- [ ] Holdout split: only some PASS/FAIL examples visible to an LLM judge, the rest reserved to benchmark it

## Data & privacy

Personas, scenarios, and the mock assistant were **hand-authored for this project**. No proprietary datasets or internal materials.
