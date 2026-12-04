# Bedienung im Vergleich: SimpleDesign, Fusion, SketchUp, Shapr3D, Onshape

Stand: Dezember 2026. Ziel war, SimpleDesign weniger „plump“ zu bedienen,
ohne den Funktionsumfang zu ändern: gleiche Ergebnisse, weniger Klicks und
weniger Suchen.

## 1. Code-Review: Logik und Struktur

| Bereich | Befund |
|---|---|
| Kern (Formel-Parser, Parameter-Graph, Zuschnitt-Optimierer, Controller/Undo) | keine Logikfehler gefunden; die Tests decken die Randfälle ab |
| Alle Menübefehle (~45) mit 0, 1, 2, Gruppe und gemischter Auswahl ausgelöst | keine Ausnahme |
| Fensteraufteilung | **Fehler:** Nach dem Schließen von Zuschnittliste/Schnittplan blieb die 3D-Ansicht zu klein, bis man das Fenster bewegte; das Verbindungs-Panel konnte das Eigenschaften-Panel zusammendrücken. Behoben. |
| Rückgängig | **Fehler:** Änderungen am selben Feld (z. B. Dübel-Durchmesser) wurden auch nach Minuten noch in *einen* Schritt zusammengelegt. Jetzt nur noch schnelle Folgen (< 2 s, Spinbox-Klicks). |
| README | Maustabelle stimmte nicht (links ziehen dreht, nicht mittlere Taste). Korrigiert und erweitert. |
| Struktur | `main_window.py` (~1600 Zeilen) und `scene.py` (~1750) sind sehr groß; siehe Vorschläge unten. Sonst saubere Schichten: `core` ohne Qt, `app` (Controller, Snapshot-Undo), `ui`. |

## 2. Vergleich der Steuerung

| Thema | Fusion | SketchUp | Shapr3D / Onshape | SimpleDesign vorher | SimpleDesign jetzt |
|---|---|---|---|---|---|
| Befehle finden | S-Taste: Toolbox mit Suche; Marking Menu (Rechtsklick) | Suche in der Werkzeugleiste | Suche in der Befehlsleiste | nur Menüs und 30+ Textknöpfe in zwei Zeilen | **Strg+K**: Befehlssuche (Name, Menüpfad, Beschreibung, ohne Umlaut-/Groß-Kleinprobleme), zuletzt benutzte oben, gesperrte mit Grund |
| Werkzeugleiste | Tabs je Arbeitsbereich, Icons mit kurzem Namen, Gruppen | Icon-Leisten | kontextabhängige Leiste | zwei Zeilen Text, Kürzel im Knopftext, Überlauf „»“ | **Tabs** Modell / Prüfen / Ansicht / Ausgabe, Icons mit kurzem Namen in Gruppen; Name, Kürzel und Erklärung im Tooltip; Schnellzugriff und Suche immer sichtbar |
| Vorauswahl | Teil unter dem Cursor wird hervorgehoben | ja | ja | nein | **ja**, Name in der Statusleiste |
| Rechteckauswahl | Fenster (→) / Kreuzen (←) | ebenso | ebenso | nein | **Umschalt+Ziehen**, Richtung entscheidet, blau/grün, Strg addiert |
| Esc / Strg+A | Auswahl aufheben / alles | ebenso | ebenso | nein | **ja**; Esc bricht zuerst eine laufende Eingabe ab |
| Doppelklick | wählt verbundene Elemente | öffnet Gruppe | – | nichts | **Gruppe**, mit jedem Doppelklick eine Ebene höher; auf leerer Fläche: alles zeigen |
| Exakte Werte | Eingabefeld am Manipulator, Formeln mit Einheiten | Messwertfeld: einfach tippen, auch *nach* der Aktion | Wert am Cursor | Zahl tippen während des Ziehens, Anzeige nur in der Statusleiste, nur reine Zahlen | Wert **am Cursor**, **Rechnen und Einheiten** (`600/2`, `60cm`, `0,5m`, `2in`), und wie SketchUp **nach dem Loslassen korrigieren** – ein Undo-Schritt |
| Befehl wiederholen | Rechtsklick → „Wiederholen“ | Leertaste | – | nein | **Enter/Leertaste** in der 3D-Ansicht, oben im Kontextmenü und im Menü Bearbeiten |
| Navigation | mittlere Taste, Umschalt dreht | mittlere Taste dreht | Touch/Trackpad | links dreht, rechts/mittlere schiebt (unverändert, war schon gut) | ergänzt: Doppelklick leer = alles zeigen |

Bewusst **nicht** nachgebaut: Fusions Zeitleiste (SimpleDesign ist über Parameter
statt über eine Feature-Historie parametrisch) und Shapr3Ds Touch-/Stiftbedienung
(Zielgruppe arbeitet mit Maus).

## 3. Umgesetzte Gestaltungsregeln

Aus den Best Practices der Tools oben abgeleitet:

1. **Sehen, was ein Klick tut** – Vorauswahl, Farbe der Rechteckauswahl, Wert am Cursor.
2. **Jeder Befehl in zwei Wegen** – sichtbar (Leiste, Menü) und per Name (Strg+K).
   Wenige Knöpfe sichtbar, der Rest über die Suche statt einer überfüllten Leiste.
3. **Ungefähr anfangen, exakt beenden** – ziehen, dann den genauen Wert tippen, ohne Dialog.
4. **Abbrechen ist immer sicher** – Esc verwirft genau die laufende Eingabe, dann erst die Auswahl.
5. **Wiederholung ist billig** – Enter/Leertaste startet das letzte Werkzeug.
6. **Kurze Beschriftung, ausführlicher Tooltip** – Knopf: „Abstand“; Tooltip: „Abstand setzen (E)“ und was es tut.
7. **Gleiche Gesten wie die Vorbilder** – Fensterrichtung, Doppelklick, Esc, Strg+A, Strg+K verhalten sich wie gewohnt.

## 4. Weitere Vorschläge (inzwischen umgesetzt)

| Vorschlag | Umsetzung |
|---|---|
| `main_window.py` aufteilen | Ansichtsmodi (`view_modes.py`), Menüs und Marking Menu (`window_menus.py`) und die Befehlsleiste aus einer Tabelle (`command_bar.py`) sind eigene Module |
| Achsensperre und Einrast-Hinweise | Pfeiltasten sperren beim Verschieben eine Achse (→ X, ← Y, ↑ Z, wie SketchUp), eine Linie in Achsfarbe zeigt sie; beim Einrasten zeigt eine farbige Ebene die Fläche, der Cursor „X bündig an …“ (`guides.py`) |
| Klickbarer Ansichtswürfel | Würfel unten links, beschriftet, dreht mit; Klick auf Fläche, Kante oder Ecke dreht die Kamera weich dorthin (`view_cube.py`) |
| Marking Menu | Rechtsklick öffnet acht Befehle im Kreis (mit Auswahl: Wiederholen, Duplizieren, Abstand, Isolieren, Löschen …; ohne: Brett, Messen, Alles zeigen …), Ziffernblock wählt, „Weitere …“ öffnet das volle Menü; abschaltbar (`marking_menu.py`) |
| Auswahlfilter | Modell › Auswahl: Teile oder ganze Möbel; Hover, Klick, Rechteck und Ziehen folgen dem Filter |
| Befehlssuche zeigt den Ort | jeder Treffer nennt Tab › Gruppe; nach dem Ausführen springt die Leiste dorthin und lässt den Knopf kurz aufleuchten |
| Dauerhafte Bemaßungen | Werkzeug Bemaßen (Umschalt+D) oder Enter nach dem Messen; die Bemaßung bezieht sich auf Flächen, folgt Parametern und Teilen, wird gespeichert (Dateiformat 7), Klick wählt, Entf löscht (`core/model/dimension.py`, `dimension_view.py`) |

## Quellen

- Autodesk Fusion – Auswahl: https://help.autodesk.com/view/fusion360/ENU/?guid=SLD-SELECTION
- Fusion – 3 Wege, einen Bereich auszuwählen: https://www.autodesk.com/products/fusion-360/blog/tip-tuesday-3-ways-to-select-an-area-in-fusion-360/
- Fusion – Vorauswahl-Hervorhebung: https://forums.autodesk.com/t5/fusion-design-validate-document/is-there-a-way-to-disable-preselection-highlighting/m-p/5928236
- Fusion – Marking Menu: https://www.autodesk.com/products/fusion-360/blog/quick-tip-marking-menu/
- Fusion – Marking Menu, Toolbox, Anpassung: https://blog.nobledesktop.com/learn/cad/efficient-tool-access-in-fusion-360-marking-menu-toolbox-and-customization
- SketchUp – Messwertfeld: https://help.sketchup.com/en/using-measurements-box
