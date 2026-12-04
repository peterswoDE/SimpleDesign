# SimpleDesign

Einfaches parametrisches CAD-Tool für Holzmöbel ("Fusion lite").
Plan: [docs/PLAN.md](docs/PLAN.md) · Spike-Ergebnisse: [docs/spike-results.md](docs/spike-results.md)

## Start

```bash
uv sync
uv run python -m simpledesign
```

## Installieren (Windows)

Den Installer `SimpleDesign-<Version>-Setup.exe` ausführen. Er installiert
ohne Administratorrechte für den aktuellen Benutzer (oder auf Wunsch für alle),
legt einen Startmenü-Eintrag und auf Wunsch ein Desktop-Symbol an und öffnet
`.sdz`-Dateien mit SimpleDesign. Eine neue Version wird einfach über die alte
installiert; Einstellungen und Projekte bleiben beim Deinstallieren erhalten.
Ohne Installation: das Archiv `SimpleDesign-<Version>-portable.zip` entpacken
und `SimpleDesign.exe` starten.

Installer bauen (unter Windows, mit [Inno Setup 6](https://jrsoftware.org/isinfo.php)):

```bash
uv run --group build python tools/build_installer.py --zip
```

Ergebnis in `dist/`. Ohne Windows-Rechner baut der GitHub-Workflow
„Windows installer“ (von Hand starten oder ein Tag `v*` pushen) Installer und
Zip und hängt sie bei einem Tag an das Release.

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
| Teil verschieben / Maß ziehen | an Pfeil oder Griff ziehen; beim Einrasten zeigt eine farbige Ebene die Fläche, an der es bündig steht |
| Ansicht wechseln | Klick auf den Ansichtswürfel unten links: Fläche, Kante oder Ecke (26 Richtungen) |
| Marking Menu | Rechtsklick: acht Befehle im Kreis, die Richtung merkt sich die Hand; „Weitere …“ öffnet das volle Kontextmenü (abschaltbar unter Einstellungen › Maus) |
| Bemaßung wählen | Klick auf das Maß; Entf löscht es |

Das Teil unter dem Cursor wird vorab hervorgehoben, damit man sieht, was ein
Klick treffen würde. Mit dem Auswahlfilter (Modell › Auswahl) wählt ein Klick
statt eines Teils das ganze Möbel (die äußerste Gruppe); Doppelklick geht dann
zum Teil hinunter.

### Tastatur

| Taste | Wirkung |
|---|---|
| Strg+K | Befehl suchen: jeden Befehl über seinen Namen finden und ausführen |
| Esc | laufende Eingabe/Rechteck verwerfen, sonst Auswahl aufheben |
| Strg+A | alles auswählen |
| Enter / Leertaste | letztes Werkzeug wiederholen |
| Zahl tippen | beim Ziehen oder direkt danach: exakter Wert, z. B. `250`, `600/2`, `60cm`, `0,5m`, `2in`; Enter übernimmt |
| Pfeiltasten beim Verschieben | → nur X, ← nur Y, ↑ nur Z (wie SketchUp); dieselbe Taste noch einmal oder ↓ gibt frei |
| Umschalt+D | Bemaßen: zwei parallele Flächen klicken, das Maß bleibt im Modell und folgt den Teilen |
| Enter nach dem Messen (M) | das gemessene Maß als Bemaßung behalten |
| B, R, M, E, Z, … | Werkzeuge (Tooltip und Menü zeigen das Kürzel; änderbar unter Extras › Tastenkürzel) |
