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
