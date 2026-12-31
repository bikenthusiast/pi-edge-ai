# Agent evaluation: Mistral-Large-3, 2026-12-31

10 of 10 (100 %) of the runs passed: right tool, right period, all expected facts, no known mistake.

| Figure | Value |
|---|---|
| Right tool and period | 10 of 10 (100 %) |
| Facts in the answers | 10 of 10 (100 %) |
| Latency, median | 2.3 s |
| Latency, p95 | 2.9 s |
| Cost per question | 0.0042 USD |
| Tokens in total | 71637 in, 1658 out |
| Runs without an answer | 0 |
| Repeated requests | 0 |

## Conditions

| | |
|---|---|
| date | 2026-12-31T11:08+01:00 |
| provider | azure |
| model | Mistral-Large-3 |
| commit | 058af3f |
| machine | Raspberry Pi 5 Model B Rev 1.1 |
| load before | 0.00 / 0.02 / 0.00 |
| load after | 0.00 / 0.03 / 0.00 |
| note | weekdays only |

## Questions

| Question | Tool | Facts | Latency | Tools used |
|---|---|---|---|---|
| Was war am letzten Sonntag los? | yes | 1/1 | 2.8 s | resolve_period, summarise_events, unusual_periods |
| Wie viele Ereignisse gab es letzten Freitag? | yes | 1/1 | 2.0 s | resolve_period, summarise_events |
| Was war am letzten Sonntag los? | yes | 1/1 | 2.9 s | resolve_period, summarise_events, unusual_periods |
| Wie viele Ereignisse gab es letzten Freitag? | yes | 1/1 | 2.1 s | resolve_period, resolve_period, summarise_events |
| Was war am letzten Sonntag los? | yes | 1/1 | 2.6 s | resolve_period, summarise_events, unusual_periods |
| Wie viele Ereignisse gab es letzten Freitag? | yes | 1/1 | 1.8 s | resolve_period, summarise_events |
| Was war am letzten Sonntag los? | yes | 1/1 | 2.4 s | resolve_period, summarise_events, unusual_periods |
| Wie viele Ereignisse gab es letzten Freitag? | yes | 1/1 | 2.0 s | resolve_period, summarise_events |
| Was war am letzten Sonntag los? | yes | 1/1 | 2.4 s | resolve_period, summarise_events, unusual_periods |
| Wie viele Ereignisse gab es letzten Freitag? | yes | 1/1 | 1.5 s | resolve_period, summarise_events |
