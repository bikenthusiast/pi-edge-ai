# ADR 0002 — Der Agent läuft auf dem Pi, nicht in der Cloud

**Status:** vorgeschlagen · **Datum:** 2026-08 · **Überarbeitet:** 2026-12

**Umsetzung:** geplant, noch nicht begonnen.

## Kontext
Der Agent des Edge Ops Copilot könnte auf dem Pi oder cloudseitig (Lambda,
Bedrock AgentCore Runtime, Foundry Agent Service) laufen.

Die erste Fassung nahm Strands mit AWS Bedrock als einzigem Modell-Provider an.
Seit 2026-12 soll derselbe Agent gegen Azure AI Foundry und AWS Bedrock laufen;
Framework und Provider-Anbindung regelt [ADR 0005](0005-wahl-des-agent-frameworks.md).

## Entscheidung
Agent-Loop auf dem Pi; nur die Modell-Inferenz (später auch das Retrieval)
geht in die Cloud, zu Azure Foundry oder Bedrock je nach Konfiguration.

## Begründung
- Tools brauchen lokalen Zugriff: GPIO, Kamera, SQLite-Eventlog.
- Ein cloudseitiger Agent müsste den Pi über eine eingehende Verbindung
  erreichen — zusätzliche Angriffsfläche, NAT-Probleme.
- Der Edge/Cloud-Split ist das eigentliche Architekturargument des Projekts.
- Liegt der Loop auf dem Pi, ist der Modell-Provider nur ein ausgehender
  HTTPS-Endpunkt und lässt sich austauschen, ohne die Tools anzufassen.

## Konsequenzen
- Der Pi braucht Credentials für jeden aktiven Provider: für Bedrock einen
  eigenen IAM-User mit minimalen Rechten, für Azure eine Foundry-Ressource mit
  minimaler Rolle. Beide nur auf dem Pi, nie im Repo; Rotation wird mit der
  Umsetzung dokumentiert.
- Zwei Cloud-Konten bedeuten doppeltes Kostenrisiko: Budget-Alarm in beiden.
- Bei Netzausfall bleibt die Vision-Pipeline funktionsfähig, nur die
  Reasoning-Ebene fällt aus. Das ist gewollt und soll mit der Umsetzung
  getestet werden.

## Verworfene Alternativen
- **Bedrock Agents Classic:** seit 30.07.2026 für Neukunden geschlossen.
- **Alles in Lambda:** verliert den Edge-Aspekt, erzwingt Frame-Upload.
- **Gehosteter Agent-Dienst (Foundry Agent Service, AgentCore Runtime):** gleiche
  Einwände wie Lambda, dazu Bindung an eine Cloud.
