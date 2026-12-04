# SimpleDesign

Einfaches parametrisches CAD-Tool für Holzmöbel ("Fusion lite").
Plan: [docs/PLAN.md](docs/PLAN.md) · Spike-Ergebnisse: [docs/spike-results.md](docs/spike-results.md)

## Start

```bash
uv sync
uv run python -m simpledesign
```

## Entwicklung

```bash
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest
```

## Bedienung

Ein Vergleich mit Fusion, SketchUp, Shapr3D und Onshape und was daraus
übernommen wurde: [docs/UX-REVIEW.md](docs/UX-REVIEW.md).

### Maus in der 3D-Ansicht

| Aktion | Maus |
|---|---|
| Drehen | linke Taste auf leerer Fläche ziehen (oder Umschalt + mittlere Taste) |
| Verschieben | rechte oder mittlere Taste ziehen |
| Zoomen | Mausrad (zum Cursor hin) |
| Auswählen | Klick auf ein Teil; Strg + Klick fügt hinzu / nimmt weg |
| Rechteckauswahl | Umschalt + auf leerer Fläche ziehen: nach rechts ganz umschlossene Teile (blau), nach links auch angeschnittene (grün) |
| Gruppe auswählen | Doppelklick auf ein Teil, jeder weitere Doppelklick eine Ebene höher |
| Alles zeigen | Doppelklick auf leere Fläche (oder F6) |
| Teil verschieben / Maß ziehen | an Pfeil oder Griff ziehen |
| Kontextmenü | Rechtsklick |

Das Teil unter dem Cursor wird vorab hervorgehoben, damit man sieht, was ein
Klick treffen würde.

### Tastatur

| Taste | Wirkung |
|---|---|
| Strg+K | Befehl suchen: jeden Befehl über seinen Namen finden und ausführen |
| Esc | laufende Eingabe/Rechteck verwerfen, sonst Auswahl aufheben |
| Strg+A | alles auswählen |
| Enter / Leertaste | letztes Werkzeug wiederholen |
| Zahl tippen | beim Ziehen oder direkt danach: exakter Wert, z. B. `250`, `600/2`, `60cm`, `0,5m`, `2in`; Enter übernimmt |
| B, R, M, E, Z, … | Werkzeuge (Tooltip und Menü zeigen das Kürzel; änderbar unter Extras › Tastenkürzel) |
