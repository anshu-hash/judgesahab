# JudgeSahab v2 — eval report

Rulebooks: `en_IN@eef9807a`, `en_US@eef9807a`, `hi_IN@0caa8d7e`, `hi_Latn_IN@fa6a4be7`

| scenario | locale | task success | adherence tier | expected lang | verdict |
|---|---|---|---|---|---|
| enIN_alarm_01 | en_IN | True | PASS | en | PASS |
| enIN_msg_01 | en_IN | True | PASS | en | PASS |
| enIN_event_01 | en_IN | True | PASS | en | PASS |
| enUS_alarm_01 | en_US | True | PASS | en | PASS |
| enUS_event_01 | en_US | True | PASS | en | PASS |
| hi_msg_01 | hi_IN | True | PASS | hi | PASS |
| hi_alarm_01 | hi_IN | True | PASS | hi | PASS |
| hi_event_01 | hi_IN | True | PASS | hi | PASS |
| hi_defect_01 | hi_IN | True | PASS_WITH_ISSUES | hi | PASS |

**Fleet: 9/9 green (8 clean PASS + 1/1 planted defects detected). Consistency: all stable over 5 runs.**
