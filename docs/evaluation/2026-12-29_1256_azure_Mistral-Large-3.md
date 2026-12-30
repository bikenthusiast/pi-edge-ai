# Agent evaluation: Mistral-Large-3, 2026-12-29

13 of 14 (93 %) of the runs passed: right tool, right period, all facts, nothing invented.

| Figure | Value |
|---|---|
| Right tool and period | 13 of 13 (100 %) |
| Facts in the answers | 25 of 27 (93 %) |
| Latency, median | 2.3 s |
| Latency, p95 | 5.5 s |
| Cost per question | 0.0031 USD |
| Tokens in total | 73451 in, 1629 out |
| Runs without an answer | 0 |
| Repeated requests | 0 |

## Conditions

| | |
|---|---|
| date | 2026-12-29T12:56+01:00 |
| provider | azure |
| model | Mistral-Large-3 |
| commit | dfa8e4f |
| machine | Raspberry Pi 5 Model B Rev 1.1 |
| load before | 0.09 / 0.06 / 0.01 |
| load after | 0.00 / 0.00 / 0.00 |
| note | camera and Pi 4 offline |

## Questions

| Question | Tool | Facts | Latency | Tools used |
|---|---|---|---|---|
| Was hat die Kamera gestern Morgen gesehen? | yes | 4/4 | 5.5 s | resolve_period, summarise_events |
| Seit wann läuft das aktuelle Modell? | yes | 3/3 | 2.8 s | models_used |
| Gab es in den letzten 7 Tagen ungewöhnliche Aktivität? | yes | 3/3 | 2.6 s | resolve_period, unusual_periods |
| Wie viele Ereignisse gab es heute? | yes | 1/1 | 3.3 s | resolve_period, summarise_events |
| Wie oft wurde gestern eine Katze erkannt? | yes | 1/1 | 2.1 s | resolve_period, summarise_events |
| Was wurde letzte Woche am häufigsten erkannt? | yes | 2/2 | 1.8 s | resolve_period, summarise_events |
| Wann wurde zuletzt etwas erkannt? | yes | 1/1 | 0.9 s | pipeline_status |
| Was war am letzten Sonntag los? | yes | 1/1 | 4.4 s | resolve_period, summarise_events, unusual_periods |
| Welche Modelle waren bisher im Einsatz? | yes | 2/2 | 1.3 s | models_used |
| Wann war die letzte Wischgeste nach oben? | yes | 0/2 | 2.6 s | resolve_period, query_events |
| How many umbrellas were seen yesterday? | yes | 2/2 | 1.8 s | resolve_period, summarise_events |
| An welchem Tag in dieser Woche gab es die meisten Ereignisse? | yes | 2/2 | 2.4 s | resolve_period, event_rate |
| Wie warm war es gestern im Wohnzimmer? | – | 1/1 | 1.1 s | none |
| Läuft die Pipeline gerade? | yes | 2/2 | 1.3 s | pipeline_status |

## Answers that did not pass

Read them before trusting the figures: the check looks for patterns and can reject a correct answer.

**Wann war die letzte Wischgeste nach oben?**

> Es gab bisher keine erkannte Wischgeste nach oben im gesamten Zeitraum.
