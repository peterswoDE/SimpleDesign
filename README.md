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

### Raum (Limits)

Unter **Prüfen › Raum** (oder Einfügen › Raum …) trägt man die echten Maße des
Raums oder der Nische ein, in die das Möbel passen muss: Breite, Tiefe, Höhe
und auf Wunsch eine Dachschräge (an welcher Wand sie herunterkommt, Kniestock,
Neigung). Ursprung ist die linke vordere Ecke am Boden.

- Die Maße sind Parameter (`Raum_B`, `Raum_T`, `Raum_H`, `Raum_Kniestock`,
  `Raum_Neigung`) und lassen sich in Formeln nutzen, z. B.
  `Korpus.y = Raum_T - Korpus.T` (an die Rückwand) oder `B = Raum_B - 20`.
  Varianten können verschiedene Räume halten.
- Die 3D-Ansicht zeigt die Wände von innen; was aus dem Raum oder in die
  Dachschräge ragt, wird rot. Die Statusleiste meldet „Raum: passt“ oder
  welche Teile wie weit herausragen.
- Beim Verschieben rasten Teile an den Wänden ein und bleiben per Formel dort,
  auch wenn sich das Raummaß ändert.

**Raum scannen:** Mit einer Scan-App auf dem Handy den Raum aufnehmen und als
GLB/glTF, OBJ, PLY oder STL exportieren (z. B. Polycam – im kostenlosen Tarif
GLB –, 3d Scanner App, Scaniverse; welche Formate eine App anbietet, hängt von
App und Tarif ab). Im Raum-Dialog „Aus Scan übernehmen …“ wählen: SimpleDesign
erkennt Oben-Achse, Einheit und Drehung, findet Wände, Boden, Decke und
Dachschräge (Fensterlaibungen, Türen und Möbel im Scan stören nicht) und zeigt
den Scan als graue Referenz im Modell.

**Vom Handy senden (ohne App-Installation):** Im Raum-Dialog „Vom Handy …“
zeigt einen QR-Code. Das Handy (im selben WLAN) öffnet damit eine Seite, auf
der man gemessene Maße (cm, mm oder m) eintippt oder die Scan-Datei auswählt –
beides landet direkt im Raum-Dialog. Die Seite ist nur erreichbar, solange das
Fenster offen ist, und nur über die geheime Adresse im QR-Code.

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
