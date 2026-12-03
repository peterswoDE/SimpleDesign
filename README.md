# SimpleDesign

Einfaches parametrisches CAD-Tool für Holzmöbel ("Fusion lite").
Plan: [docs/PLAN.md](docs/PLAN.md) · Spike-Ergebnisse: [docs/spike-results.md](docs/spike-results.md)

## Start

```bash
uv sync
uv run python -m simpledesign
```

## Programm und Installer bauen (Windows)

```bash
uv run --group build python tools/build_app.py              # dist/SimpleDesign/SimpleDesign.exe
uv run --group build python tools/build_app.py --installer  # + dist/SimpleDesign-<Version>-Setup.exe
```

Der Installer braucht [Inno Setup 6](https://jrsoftware.org/isinfo.php)
(`winget install --id JRSoftware.InnoSetup -e`). Er installiert ohne Adminrechte
für den aktuellen Benutzer (oder wahlweise für alle), legt Startmenü- und auf
Wunsch Desktop-Verknüpfung an, ordnet `.sdz`-Dateien zu und lässt sich über
„Apps“ in den Windows-Einstellungen deinstallieren. Das App-Symbol erzeugt
`uv run python tools/make_icon.py`.

## Entwicklung

```bash
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest
```

## Maus (wie Fusion)

| Aktion | Maus |
|---|---|
| Verschieben | mittlere Taste ziehen |
| Drehen | Shift + mittlere Taste ziehen |
| Zoomen | Mausrad (zum Cursor hin) |
| Auswählen | linke Taste (ab Phase 1) |
