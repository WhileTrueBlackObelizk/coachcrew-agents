# Learning notes

Plain-language notes on what was built and why. Written in German.

## M0 — Setup

- **uv und pyproject.toml:** Alle Abhängigkeiten, die Python-Version (3.12) und das Build-System stehen in einer Datei. `uv` erstellt daraus eine reproduzierbare Umgebung über `uv.lock`.
- **ruff, mypy und pytest als Qualitätstore:** Jeder Commit muss Formatierung, Lint, Typprüfung und Tests bestehen. So bleibt der Stand im Repository immer lauffähig.
- **CI mit GitHub Actions:** Dieselben Checks laufen bei jedem Push automatisch. Lokale und entfernte Ergebnisse sind dadurch gleich.
- **Konfiguration über `.env`:** Einstellungen kommen aus Umgebungsvariablen und werden typgeprüft. Geheimnisse sind `SecretStr`, und `.env` wird nicht committet; `.env.example` enthält nur die Namen.
- **Strukturierte Logs mit `run_id`:** Jede Logzeile ist ein JSON-Objekt mit der `run_id` des Laufs. Sensible Felder wie API-Keys oder Profilnotizen werden vor der Ausgabe geschwärzt.

## M1 — Domain models

- **Pydantic-Modelle als Vertrag:** Jede Datenstruktur (Klientenprofil, Trainingsplan, Ernährungsplan, Laufbericht) ist ein Pydantic-Modell mit festen Grenzen wie `age` 16–90. Ungültige Eingaben scheitern sofort mit einer klaren Fehlermeldung, nicht erst tief in einem Agenten.
- **`extra="forbid"` gegen stille Fehler:** Unbekannte Felder werden abgelehnt. Ein Tippfehler im JSON fällt so sofort auf, statt still ignoriert zu werden.
- **Beispielprofile als Testdaten:** Die fiktiven Profile in `examples/profiles/` sind gleichzeitig Testdaten und später Demo-Eingaben für die CLI, die bei jedem Testlauf validiert werden.
- **Regeln als reine Funktionen:** Jede Regel bekommt einen Plan und ein Profil und gibt eine Liste von Verstößen zurück. Bei fehlerhaften Plänen wirft sie keine Ausnahme, sondern meldet das Problem. So lassen sich die Regeln ohne LLM und ohne Netz testen.
- **Konfigurierbare Ernährungsgrenzen:** Kalorien- und Proteingrenzen stehen in `NutritionRanges` mit allgemeinen Standardwerten. Die Regeln prüfen nur Rechnung und Bereiche und machen keine medizinischen Aussagen.

## M2 — LLM layer

- **Schnittstelle statt konkreter Clients:** Agenten sprechen nur mit dem Protokoll `LLMClient` (Name und `complete`). Fake-, Ollama- und API-Client sind dadurch austauschbar, und die Tests laufen ohne Netz.
- **Fake-Client mit festen Antworten:** Pro Agent steht eine Liste von Antworten fest, Fehler sind als Ausnahmen eingeplant. So lassen sich Erfolg, Fehler und Wiederholungen reproduzierbar testen, ohne echtes Modell und ohne Kosten.
- **Einmal reparieren statt endlos fragen:** Ungültiges JSON bekommt genau einen Reparaturversuch mit der Fehlermeldung. Danach wird der Fehler gemeldet. So bleibt die Zahl der Aufrufe begrenzt und nachvollziehbar.
- **Direkt per HTTP statt Anbieter-SDKs:** Die API-Clients rufen Anthropic und OpenAI direkt mit `httpx` auf. Das braucht weniger Abhängigkeiten, alle Fehler landen über dieselbe Zuordnung in unseren Fehlerklassen, und die Tests laufen ohne Netz mit `httpx.MockTransport`.
- **Schlüssel bleibt aus Fehlermeldungen:** Der API-Schlüssel wird nur im Header gesendet. Fehlermeldungen nennen den Anbieter und den HTTP-Status, aber nie den Schlüssel oder den Antworttext des Anbieters. Ein Test prüft das.

## M3 — Agents

- **Planer und drei Worker:** Der Planer teilt die Aufgabe in Teilaufgaben für Training, Ernährung und Erholung. Die drei Worker laufen parallel und schreiben je einen Abschnitt des Plans, sodass die Schritte klar voneinander getrennt sind.
- **Aggregator ohne Modell:** Der Aggregator fügt die Ergebnisse nur zusammen. Fehlt ein Abschnitt, wird er als `unavailable` markiert und der Gesamtplan als degradiert gekennzeichnet, statt still unvollständig zu wirken.
- **Evaluator als festes Prüftor:** Die deterministischen Regeln entscheiden, ob ein Plan angenommen, zur Überarbeitung zurückgeschickt oder mit Warnungen akzeptiert wird. Nur Abschnitte aus einer Modellantwort bekommen Feedback, Vorlagen nicht.
- **Begrenzte Überarbeitungsrunden:** Nach der letzten erlaubten Runde wird nicht mehr zurückgeschickt, sondern mit Warnungen akzeptiert. So endet die Schleife immer.
- **Judge nur als Hinweis:** Der LLM-Judge bewertet Stimmigkeit und Verlauf, beeinflusst aber die Entscheidung nicht (siehe D-010). Die Regeln bleiben die einzige Torwache.

## M4 — LangGraph

- **Typisierter Zustand mit Reducern:** Der Graph-Zustand ist ein `TypedDict`. Parallele Worker schreiben in dieselben Felder, und Reducer (`merge_dicts`, `merge_records`) führen die Ergebnisse zusammen, statt sich gegenseitig zu überschreiben.
- **Send für parallele Worker:** Der Router schickt pro Abschnitt ein `Send`-Paket. Training, Ernährung und Erholung laufen gleichzeitig, und der Aggregator wartet, bis alle fertig sind.
- **Bedingte Kanten für Entscheidungen:** Nach dem Planer und nach dem Evaluator entscheidet eine Routing-Funktion, wohin es geht. Ein Fehler im Planer beendet den Lauf, und der Evaluator schickt nur die markierten Abschnitte zurück.
- **Schleife mit fester Obergrenze:** Die Überarbeitung läuft höchstens zweimal. Danach wird mit Warnungen akzeptiert, sodass der Graph immer endet.
- **Diagramm aus dem Code:** Das Mermaid-Diagramm wird aus dem kompilierten Graphen exportiert und nicht von Hand gezeichnet. So zeigt es immer den tatsächlich gebauten Ablauf.

## M5 — Resilience

- **Fallback-Kette statt harter Fehler:** Scheitert das Hauptmodell, probiert der Agent zuerst ein kleineres Modell und danach eine feste Vorlage. Jeder Fehler wird gesammelt, sodass im Laufbericht sichtbar bleibt, welche Stufe gegriffen hat.
- **Regelbasierte Vorlagen als letzte Stufe:** Die Vorlagen entstehen aus dem Profil ohne LLM und halten dieselben Regeln ein wie die Modelle. Auch ohne Modell kommt so ein geprüfter Plan heraus. Sie sind allgemeine Bildungsbeispiele und keine Ernährungs- oder Trainingsberatung.
- **Circuit Breaker gegen wiederholte Fehler:** Nach einer Reihe von Fehlern lässt der Breaker keine Aufrufe mehr durch, damit ein ausgefallener Anbieter nicht bei jedem Lauf wartet. Nach einer Pause wird genau ein Versuch erlaubt. Gelingt er, schließt sich der Breaker wieder, sonst wartet er erneut.
- **Ein Wrapper für alle Agenten:** `run_agent` führt jeden Agenten gleich aus: Breaker, Timeout, Retry, dann Modellstufen und Vorlage. Der Graph ruft nur diesen einen Einstieg auf, und der Laufbericht bekommt für jeden Agenten denselben Status.
- **Degradierung mit klarer Regel:** Der Planer ist Pflicht: Scheitert er ganz, endet der Lauf mit einer Fehlermeldung. Workers sind ersetzbar: Ein Abschnitt kommt dann aus der Vorlage oder fehlt, der Plan wird als degradiert markiert und die übrigen Abschnitte bleiben erhalten.

## M6 — Chaos

- **Fehler als Dekorator:** `ChaosLLMClient` umhüllt einen beliebigen `LLMClient`. Agenten und Graph bemerken die eingespielten Fehler nicht und bleiben im Code unverändert. Fehler werden also nur an einer Stelle eingeschaltet, nämlich in der LLM-Schicht.
- **Deterministisch oder mit Seed:** `fail_first_n` lässt genau die ersten Aufrufe scheitern, das eignet sich für Tests. Der Zufallsmodus nutzt pro Agent einen eigenen Generator mit Seed. Derselbe Seed erzeugt dieselben Fehler, auch wenn die Worker parallel laufen.
- **Kaputte Antworten gehen durch dieselbe Prüfung:** Ungültiges JSON, falsches Schema und leere Antworten laufen durch die normale Strukturprüfung. So werden Reparatur und Fallback getestet, ohne dass ein echtes Modell nötig ist.
- **Fehlermatrix statt Einzelfälle:** Jeder Worker wird mit jeder Fehlerart geprüft, einmal nur beim ersten Aufruf und einmal dauerhaft. Das Skript `scripts/run_failure_matrix.py` lässt die echte Pipeline laufen und schreibt die Ergebnisse in `results/failure_matrix.md`, so dass man sieht, welche Stufe (Wiederholung, Ersatzmodell oder Vorlage) bei welchem Fehler greift.
- **Keine stillen leeren Pläne:** Fällt der Planer ganz aus, endet der Lauf mit einer klaren Meldung, und kein Worker wird gestartet. Fallen alle Worker aus und scheitern auch die Vorlagen, meldet der Lauf ebenfalls einen Fehler, statt einen Plan ohne Abschnitte zurückzugeben.

## M7 — Observability

- **Ein Lauf, eine Kennung:** Jede Log-Zeile trägt die `run_id` des Laufs über structlog-Kontextvariablen. So lässt sich ein Fehler im Log genau einem Lauf zuordnen, auch wenn mehrere Agenten parallel laufen.
- **Ereignisse mit fester Liste:** Alle Ereignisnamen stehen in einer Liste, und `log_event` lehnt unbekannte Namen ab. Tippfehler fallen in den Tests auf und nicht erst in einem Dashboard.
- **Ein Laufbericht als Datei:** Jeder Lauf schreibt Plan und Bericht als JSON in `runs/`, ohne das Kundenprofil. So bleibt ein Lauf auch nach dem Ende nachvollziehbar, ohne dass Notizen des Kunden auf der Festplatte landen.
- **Tracing nur auf Wunsch:** LangSmith ist ein optionales Extra und wird nur über Umgebungsvariablen eingeschaltet. Ohne Schlüssel bleibt es aus, und der Schlüssel wird nie geloggt.

## M8 — API & Approval

- **Eine Route, ein Lauf:** `POST /plan` ruft dieselbe Pipeline wie die CLI auf. Die API hat keine eigene Logik, deshalb gibt es nur eine Stelle, an der Pläne entstehen.
- **Fehlgeschlagener Lauf ist kein Serverfehler:** Ein Lauf, der keinen Plan liefert, antwortet mit HTTP 200 und `report.success = false`. Der Grund steht im Bericht, und HTTP 500 bliebe für echte Programmfehler reserviert.
- **Pausieren statt Warten:** Die Freigabe läuft über `interrupt()`. Der Graph speichert seinen Zustand unter einer `thread_id`, hält an und setzt erst fort, wenn eine Entscheidung mit `Command(resume=...)` kommt. Die LLM-Aufrufe laufen dabei nicht noch einmal.
- **Gemessen statt geschätzt:** `scripts/benchmark_parallel.py` vergleicht die Wartezeit des parallelen Graphen mit einem sequentiellen Lauf derselben Aufrufe. Die Zahlen stammen aus einem Lauf mit simulierter Latenz (FakeLLM), nicht von einem echten Modell.

## M9 — Release

- **Eine Grenze mit Begründung:** Die Coverage-Grenze liegt bei 85 Prozent, gemessen wurden 97,4 Prozent. Die Grenze liegt darunter, damit kleine Änderungen nicht daran scheitern. Sie steht im CI-Schritt und nicht in `addopts`, damit lokale Läufe schnell bleiben.
- **Fehlermatrix als Artefakt:** Der `failure-matrix`-Job läuft nach den Checks und lädt die Tabelle als Datei hoch. So ist sichtbar, wie die Pipeline auf Fehler reagiert, ohne echte API-Kosten.
- **Kosten als Formel:** `docs/COSTS.md` nennt keine Preise, weil sie sich ändern. Stattdessen zeigt die Formel, wie viele Anfragen ein Lauf höchstens macht, und die Einstellungen, mit denen man sie begrenzt.
