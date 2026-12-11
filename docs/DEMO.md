# Demo

How to record a short terminal demo (GIF) of CoachCrew for the README. No output is faked: record the real
commands, and only with the fake provider (no keys, no network).

## Suggested commands

```bash
COLUMNS=100 NO_COLOR=1 uv run coachcrew plan examples/profiles/beginner.json --no-save
AGENT_TIMEOUT_SECONDS=1 COLUMNS=100 NO_COLOR=1 uv run coachcrew plan examples/profiles/beginner.json --chaos examples/chaos/nutrition_down.yaml --no-save
```

Use `--no-save` so the recording does not write into `runs/`. The README shows the same output as text
(see the "Demo" section).

## Option 1: asciinema and agg

1. Install [asciinema](https://asciinema.org/) and [agg](https://github.com/asciinema/agg) (both are separate tools, not Python dependencies of this repo).
2. Record: `asciinema rec demo.cast`, run the two commands above, then exit the shell with `Ctrl+D`.
3. Convert: `agg demo.cast docs/demo.gif`.
4. Replace the line `Demo GIF: coming soon (see docs/DEMO.md)` in `README.md` with `![CoachCrew demo](docs/demo.gif)`.

## Option 2: screen recorder

Use any screen recorder that exports GIF or MP4, record a terminal window about 100 columns wide, and run the same two
commands. Keep the GIF small (a few MB) so GitHub shows it quickly.

## Tips

- Set `COLUMNS=100` and `NO_COLOR=1` so the tables do not wrap oddly and the colors do not show as escape codes.
- Run the commands once before recording so the terminal is ready. The first run may be slower.
- Do not commit a recording that shows personal data, your shell prompt or API keys (the demo uses none).
