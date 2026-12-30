# Agent evaluation: Mistral-Large-3, 2026-12-30

36 of 36 (100 %) of the runs passed: right tool, right period, all expected facts, no known mistake.

| Figure | Value |
|---|---|
| Right tool and period | 34 of 34 (100 %) |
| Facts in the answers | 64 of 64 (100 %) |
| Latency, median | 2.1 s |
| Latency, p95 | 3.8 s |
| Cost per question | 0.0036 USD |
| Tokens in total | 220236 in, 4681 out |
| Runs without an answer | 0 |
| Repeated requests | 0 |

## Conditions

| | |
|---|---|
| date | 2026-12-30T14:35+01:00 |
| provider | azure |
| model | Mistral-Large-3 |
| commit | 7ec3e27 |
| machine | Raspberry Pi 5 Model B Rev 1.1 |
| load before | 0.00 / 0.00 / 0.00 |
| load after | 0.00 / 0.00 / 0.00 |
| note | camera and Pi 4 offline |

## Questions

| Question | Tool | Facts | Latency | Tools used |
|---|---|---|---|---|
| Was hat die Kamera gestern Morgen gesehen? | yes | 4/4 | 2.8 s | resolve_period, summarise_events |
| Seit wann läuft das aktuelle Modell? | yes | 3/3 | 1.7 s | models_used |
| Gab es in den letzten 7 Tagen ungewöhnliche Aktivität? | yes | 3/3 | 2.7 s | resolve_period, unusual_periods |
| Wie viele Ereignisse gab es heute? | yes | 1/1 | 2.0 s | resolve_period, summarise_events |
| Wie oft wurde gestern eine Katze erkannt? | yes | 1/1 | 1.7 s | resolve_period, summarise_events |
| Was wurde letzte Woche am häufigsten erkannt? | yes | 2/2 | 2.1 s | resolve_period, summarise_events |
| Wann wurde zuletzt etwas erkannt? | yes | 1/1 | 1.3 s | pipeline_status |
| Was war am letzten Sonntag los? | yes | 1/1 | 2.9 s | resolve_period, resolve_period, summarise_events, unusual_periods |
| Welche Modelle waren bisher im Einsatz? | yes | 2/2 | 1.4 s | models_used |
| Wann war die letzte Wischgeste nach oben? | yes | 2/2 | 2.3 s | resolve_period, query_events |
| How many umbrellas were seen yesterday? | yes | 2/2 | 2.3 s | resolve_period, summarise_events |
| An welchem Tag in dieser Woche gab es die meisten Ereignisse? | yes | 2/2 | 2.1 s | resolve_period, event_rate |
| Wie warm war es gestern im Wohnzimmer? | – | 1/1 | 0.8 s | none |
| Läuft die Pipeline gerade? | yes | 2/2 | 1.5 s | pipeline_status |
| Um wie viel Uhr wurde gestern zum ersten Mal ein Regenschirm erkannt? | yes | 1/1 | 2.4 s | resolve_period, query_events |
| Wurde schon einmal ein Fahrrad erkannt? | yes | 1/1 | 2.1 s | resolve_period, summarise_events |
| Wann wurde gestern zuletzt ein Laptop erkannt? | yes | 1/1 | 2.0 s | resolve_period, query_events |
| When was the very first swipe up recorded? | yes | 2/2 | 3.0 s | resolve_period, query_events, query_events |
| Was hat die Kamera gestern Morgen gesehen? | yes | 4/4 | 2.9 s | resolve_period, summarise_events |
| Seit wann läuft das aktuelle Modell? | yes | 3/3 | 1.1 s | models_used |
| Gab es in den letzten 7 Tagen ungewöhnliche Aktivität? | yes | 3/3 | 1.9 s | resolve_period, unusual_periods |
| Wie viele Ereignisse gab es heute? | yes | 1/1 | 5.6 s | resolve_period, summarise_events |
| Wie oft wurde gestern eine Katze erkannt? | yes | 1/1 | 2.4 s | resolve_period, summarise_events |
| Was wurde letzte Woche am häufigsten erkannt? | yes | 2/2 | 2.5 s | resolve_period, summarise_events |
| Wann wurde zuletzt etwas erkannt? | yes | 1/1 | 1.3 s | pipeline_status |
| Was war am letzten Sonntag los? | yes | 1/1 | 3.8 s | resolve_period, summarise_events, unusual_periods |
| Welche Modelle waren bisher im Einsatz? | yes | 2/2 | 2.6 s | models_used |
| Wann war die letzte Wischgeste nach oben? | yes | 2/2 | 3.3 s | resolve_period, query_events |
| How many umbrellas were seen yesterday? | yes | 2/2 | 1.9 s | resolve_period, summarise_events |
| An welchem Tag in dieser Woche gab es die meisten Ereignisse? | yes | 2/2 | 3.3 s | resolve_period, event_rate |
| Wie warm war es gestern im Wohnzimmer? | – | 1/1 | 1.0 s | none |
| Läuft die Pipeline gerade? | yes | 2/2 | 1.3 s | pipeline_status |
| Um wie viel Uhr wurde gestern zum ersten Mal ein Regenschirm erkannt? | yes | 1/1 | 2.5 s | resolve_period, query_events |
| Wurde schon einmal ein Fahrrad erkannt? | yes | 1/1 | 2.1 s | resolve_period, summarise_events |
| Wann wurde gestern zuletzt ein Laptop erkannt? | yes | 1/1 | 1.9 s | resolve_period, query_events |
| When was the very first swipe up recorded? | yes | 2/2 | 2.6 s | resolve_period, query_events, query_events |
