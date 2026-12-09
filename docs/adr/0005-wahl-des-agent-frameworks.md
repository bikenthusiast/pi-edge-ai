# ADR 0005 — OpenAI Agents SDK als Agent-Framework, Modell-Provider austauschbar

**Status:** vorgeschlagen · **Datum:** 2026-12

**Umsetzung:** geplant, noch nicht begonnen. Ersetzt die in ADR 0002
ursprünglich angenommene Festlegung auf Strands + Bedrock.

## Kontext
Der geplante Agent (ADR 0002) beantwortet Fragen über das Eventlog auf dem Pi.
Bisher war Strands mit AWS Bedrock als einzigem Modell-Provider angenommen;
Code dafür gibt es noch nicht. Neue Anforderung: Derselbe Agent soll gegen
**Azure AI Foundry** und **AWS Bedrock** laufen, umschaltbar per Konfiguration,
damit sich beide Provider unter gleichen Bedingungen evaluieren lassen.

Bewertungskriterien:

1. Läuft auf dem Pi 4 (aarch64, Python 3.13, 4 Kerne, die sich Vision-Pipeline
   und ggf. MagicMirror teilen).
2. Kann gegen Azure Foundry **und** Bedrock laufen, ohne den Agent-Code zu ändern.
3. Sauberes Tracing jedes Laufs (Modellaufruf, Tool-Aufruf, Tokens, Latenz),
   lokal speicherbar, ohne Pflicht-Upload zu einem Anbieter.
4. Verbreitung in Unternehmensprojekten.

Geprüft am 09.12.2026 gegen PyPI und die jeweilige Dokumentation:

| | OpenAI Agents SDK | Claude Agent SDK | Google ADK | Strands |
|---|---|---|---|---|
| Version | 0.26.2 | 0.2.190 | 2.16.0 | 1.69.0 |
| Paket | reines Python | Python + gebündelte Claude-Code-Runtime als Subprozess, Wheel für aarch64 | reines Python, zieht FastAPI/Uvicorn/Watchdog mit | reines Python, zieht boto3 mit |
| Azure Foundry | OpenAI-kompatibler Endpunkt, nativer Client | nativ (`CLAUDE_CODE_USE_FOUNDRY`), nur Claude-Modelle | über LiteLLM | über OpenAI- oder LiteLLM-Provider |
| Bedrock | OpenAI-kompatibler Endpunkt von Bedrock, nativer Client | nativ (`CLAUDE_CODE_USE_BEDROCK`), nur Claude-Modelle | über LiteLLM | nativ, Default |
| Tools | `@function_tool`, Schema aus Typen | In-Process-MCP-Server (`@tool`), eingebaute Datei-/Shell-Tools müssen abgeschaltet werden | Python-Funktionen | `@tool` |
| Tracing | eingebaut, eigene Trace-Prozessoren | Hooks, OpenTelemetry optional | OpenTelemetry | OpenTelemetry |

## Entscheidung
**OpenAI Agents SDK** (`openai-agents`) als Agent-Framework. Beide Provider
werden über ihren **OpenAI-kompatiblen Chat-Completions-Endpunkt** angebunden:

- Azure Foundry: Endpunkt `…/openai/v1` der Foundry-Ressource
- Bedrock: Endpunkt `bedrock-runtime.<region>.amazonaws.com/openai/v1` bzw. `bedrock-mantle`

Die Provider-Schicht ist damit eine kleine Fabrik, die aus Umgebungsvariablen
(`EDGE_AGENT_PROVIDER`, Endpunkt, Modell-ID) ein `OpenAIChatCompletionsModel`
baut. Kein LiteLLM, kein Proxy.

Tracing: Upload zu OpenAI wird abgeschaltet; ein eigener Trace-Prozessor schreibt
jeden Lauf als JSONL auf den Pi (Grundlage für die Evaluation).

## Begründung
- **Ein Client für beide Clouds.** Azure und Bedrock sprechen beide Chat
  Completions. Der Provider-Wechsel ändert Basis-URL, Schlüssel und Modell-ID,
  nicht den Code. Das erfüllt Kriterium 2 ohne zusätzliche Abhängigkeit.
- **Leicht auf dem Pi.** Reines Python, kein zweiter Prozess, keine
  Server-Abhängigkeiten. Die Vision-Pipeline behält ihre Kerne.
- **Tools passen zu den Leitplanken.** Der Agent hat nur die Tools, die wir
  registrieren; es gibt keine eingebauten Datei- oder Shell-Tools, die erst
  abgeschaltet werden müssen. Nur lesende Tools bleiben so der Normalfall.
- **Tracing ist Teil des Frameworks.** Modell- und Tool-Spans gibt es ohne
  Zusatzbibliothek; ein eigener Prozessor reicht für lokale Traces.
- **Freie Modellwahl** auf beiden Seiten, nicht nur eine Modellfamilie.

## Konsequenzen
- Nur Chat Completions, nicht die Responses API: Viele Nicht-OpenAI-Endpunkte
  unterstützen sie nicht. Responses-exklusive Funktionen (u. a. Tool-Suche,
  serverseitiger Gesprächszustand) entfallen. Das SDK ist so zu konfigurieren,
  dass ignorierte Features als Fehler auffallen.
- Welche Modelle auf welchem Endpunkt Tool-Use über Chat Completions können, ist
  vor dem Deployment je Provider live zu prüfen (Umsetzung in Etappe 0).
- Für einen fairen Provider-Vergleich nach Möglichkeit **dasselbe Modell** auf
  beiden Seiten deployen; wenn das nicht geht, den Unterschied in der
  Evaluation ausweisen.
- Bedrock über den OpenAI-kompatiblen Endpunkt authentifiziert sich mit einem
  Bedrock-API-Schlüssel. Er hängt am IAM-User des Pi und erbt dessen minimale
  Rechte; Laufzeit und Rotation werden mit der IAM-Aufgabe dokumentiert.
- Zwei Cloud-Konten: beide mit niedrigem Budget-Alarm, Ressourcen nach Tests
  wieder abbauen. Credentials nur auf dem Pi.
- `openai-agents` kommt in `requirements-pi.txt`; Imports im Agent-Modul bleiben
  lazy, `make test` auf dem Mac läuft ohne Cloud-Zugang.

## Verworfene Alternativen
- **Claude Agent SDK:** stärkste Alternative. Spricht Foundry und Bedrock nativ
  an und erlaubt so den Vergleich desselben Modells auf zwei Clouds. Dagegen:
  startet eine gebündelte Claude-Code-Runtime als Subprozess (Speicher und Kerne
  auf dem Pi), bringt einen Coding-Toolsatz mit, der für einen nur lesenden
  Agenten vollständig abgeschaltet werden muss, und bindet an Claude-Modelle.
  Claude in Foundry läuft zudem nur als Global Standard bzw. mit US-Datenzone,
  nicht mit EU-Datenzone. Neu bewerten, falls der Vergleich derselben
  Modellfamilie wichtiger wird als Footprint und Modellfreiheit.
- **Google ADK:** Azure und Bedrock nur über LiteLLM; schwerere
  Abhängigkeiten (FastAPI, Uvicorn, Watchdog), die der Pi nicht braucht.
- **Strands:** beste Bedrock-Anbindung und bisher angenommen, aber kein Vorteil
  gegenüber einem Client, der beide Clouds gleich behandelt; Azure wäre der
  Nebenpfad statt gleichwertig.
- **Microsoft Agent Framework:** starke Foundry-Anbindung, Bedrock-Unterstützung
  laut Dokumentation nur teilweise. Nicht weiter geprüft.
