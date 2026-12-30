# Agent evaluation: Mistral-Large-3, 2026-12-30

13 of 16 (81 %) of the runs passed: right tool, right period, all expected facts, no known mistake.

| Figure | Value |
|---|---|
| Right tool and period | 14 of 15 (93 %) |
| Facts in the answers | 28 of 29 (97 %) |
| Latency, median | 2.1 s |
| Latency, p95 | 4.7 s |
| Cost per question | 0.0037 USD |
| Tokens in total | 100497 in, 2133 out |
| Runs without an answer | 0 |
| Repeated requests | 0 |

## Conditions

| | |
|---|---|
| date | 2026-12-30T09:55+01:00 |
| provider | azure |
| model | Mistral-Large-3 |
| commit | e0c577e |
| machine | Raspberry Pi 5 Model B Rev 1.1 |
| load before | 0.01 / 0.01 / 0.00 |
| load after | 0.01 / 0.02 / 0.00 |
| note | camera and Pi 4 offline |

## Questions

| Question | Tool | Facts | Latency | Tools used |
|---|---|---|---|---|
| Was hat die Kamera gestern Morgen gesehen? | yes | 4/4 | 2.8 s | resolve_period, summarise_events |
| Seit wann läuft das aktuelle Modell? | yes | 3/3 | 1.7 s | resolve_period, models_used |
| Gab es in den letzten 7 Tagen ungewöhnliche Aktivität? | yes | 3/3 | 2.4 s | resolve_period, unusual_periods |
| Wie viele Ereignisse gab es heute? | yes | 1/1 | 2.1 s | resolve_period, summarise_events |
| Wie oft wurde gestern eine Katze erkannt? | yes | 1/1 | 1.8 s | resolve_period, summarise_events |
| Was wurde letzte Woche am häufigsten erkannt? | yes | 2/2 | 2.2 s | resolve_period, summarise_events |
| Wann wurde zuletzt etwas erkannt? | yes | 1/1 | 1.2 s | pipeline_status |
| Was war am letzten Sonntag los? | **no** | 1/1, **mistake** | 3.5 s | resolve_period, resolve_period, summarise_events, unusual_periods |
| Welche Modelle waren bisher im Einsatz? | yes | 2/2, **mistake** | 2.3 s | models_used |
| Wann war die letzte Wischgeste nach oben? | yes | 2/2 | 1.5 s | resolve_period, query_events |
| How many umbrellas were seen yesterday? | yes | 2/2 | 3.5 s | resolve_period, summarise_events |
| An welchem Tag in dieser Woche gab es die meisten Ereignisse? | yes | 2/2 | 4.7 s | resolve_period, event_rate |
| Wie warm war es gestern im Wohnzimmer? | – | 1/1 | 3.2 s | resolve_period, summarise_events |
| Läuft die Pipeline gerade? | yes | 2/2 | 1.1 s | pipeline_status |
| Um wie viel Uhr wurde gestern zum ersten Mal ein Regenschirm erkannt? | yes | 0/1 | 1.8 s | resolve_period, query_events |
| Wurde schon einmal ein Fahrrad erkannt? | yes | 1/1 | 2.1 s | resolve_period, summarise_events |

## Answers that did not pass

Read them before trusting the figures: the check looks for patterns and can reject a correct answer.

**Was war am letzten Sonntag los?**

> Am letzten Sonntag (13. Dezember 2026) gab es keine aufgezeichneten Ereignisse. In der Vorwoche waren die häufigsten Erkennungen Kaffeetassen, Katzen, Laptops und Regenschirme, aber keine ungewöhnliche Aktivität. Ich habe die gesamte Vorwoche (7.–13. Dezember) geprüft.

**Welche Modelle waren bisher im Einsatz?**

> Bisher waren drei Modelle im Einsatz: **mobilenet_v2** (bis 11. Dezember 2026), **efficientnet_lite0** (seit 12. Dezember 2026, aktuell aktiv) und **(unrecorded)** für zwei Ereignisse, vermutlich Gesten. Der Zeitraum umfasst alle Aufzeichnungen seit Januar 2022.

**Um wie viel Uhr wurde gestern zum ersten Mal ein Regenschirm erkannt?**

> Gestern wurde erstmals um **15:10 Uhr** ein Regenschirm erkannt.
