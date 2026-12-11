# Learning notes

Plain-language notes on what was built and why. Written in German.

## M0 — Setup

- **uv und pyproject.toml:** Alle Abhängigkeiten, die Python-Version (3.12) und das Build-System stehen in einer Datei. `uv` erstellt daraus eine reproduzierbare Umgebung über `uv.lock`.
- **ruff, mypy und pytest als Qualitätstore:** Jeder Commit muss Formatierung, Lint, Typprüfung und Tests bestehen. So bleibt der Stand im Repository immer lauffähig.
- **CI mit GitHub Actions:** Dieselben Checks laufen bei jedem Push automatisch. Lokale und entfernte Ergebnisse sind dadurch gleich.
- **Konfiguration über `.env`:** Einstellungen kommen aus Umgebungsvariablen und werden typgeprüft. Geheimnisse sind `SecretStr`, und `.env` wird nicht committet; `.env.example` enthält nur die Namen.
- **Strukturierte Logs mit `run_id`:** Jede Logzeile ist ein JSON-Objekt mit der `run_id` des Laufs. Sensible Felder wie API-Keys oder Profilnotizen werden vor der Ausgabe geschwärzt.
