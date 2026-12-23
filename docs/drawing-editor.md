# Zeicheneditor (ReShiki in Elucida)

Der Editor ist [ReShiki](https://github.com/Ameyanagi/ReShiki) 0.18.0 (MIT oder Apache-2.0), eine Rust/WebAssembly-Anwendung.
Elucida bettet ihn in Qt WebEngine ein und verändert ihn nicht; alles Eigene steht in `frontend/reshiki/`.

## Dateien

| Datei | Aufgabe |
|---|---|
| `tools/build_drawing.py` | Lädt die zwei npm-Pakete (Editor, Umwandlung ohne Oberfläche), prüft SHA-512, legt sie mit unserer Seite nach `assets/reshiki` (nicht im Repo, ~97 MB). Braucht nur Python. |
| `frontend/reshiki/embedded.html` | Seite: blendet ReShikis Kopfzeile aus (Dateien, Reiter, Name gehören Elucida), runde Ecken. |
| `frontend/reshiki/smooth.js` | Doppelte Auflösung der Zeichenfläche auf Bildschirmen unter 200 %. |
| `frontend/reshiki/host.js` | Schnittstelle `window.elucida`: Laden, Speichern, SI-Ausschnitt, Bilder aus Daten, Zwischenablage, Lage, NMR-Vorhersage. |
| `elucida/app/drawing_editor.py` | Qt-Seite: Dateien, Sicherungen, Verlustprüfung, Befehlsleiste, Tasten. |
| `elucida/app/drawing_clipboard.py` | Zwischenablage für ChemDraw, Word und Elucida. |

`ELUCIDA_DRAWING=0` schaltet den Editor ab (Fehlersuche).

## Was garantiert wird

- **Laden:** CDXML → ReShikis offenes JSON-Format. Danach wird zurückgewandelt und gezählt: Fehlt etwas oder meldet der
  Umwandler eine Ersetzung, gilt die Datei als geschützt (`losses`), Elucida überschreibt sie nicht. Lehnt er die Datei
  ganz ab, bleibt die Fläche leer und die Datei ebenso geschützt; als Schema oder Struktur ist sie trotzdem wählbar.
- **Speichern:** CDXML, CDX, SVG und eine Begleitdatei (SI-Ausschnitt, Bilder aus Daten). Vor dem ersten Speichern über eine
  Datei aus einem anderen Programm bleibt eine Kopie dauerhaft in `.editor-backups/<Name>-original`.
- **Dunkle Zeichenfläche:** nur Anzeige, steht nie in der Datei. Der Wechsel lädt die Seite neu (vorher wird gespeichert,
  der Rückgängig-Verlauf beginnt neu).
- **Ohne WebGL 2:** Laden, Speichern, SI und Vorhersage gehen weiter, gezeichnet wird in ChemDraw (Hinweis im Editor).
- **Grafiktreiber startet neu:** Die Seite speichert und lädt sich neu.

## Auf eine neue Version umstellen

1. In `tools/build_drawing.py` `VERSION`, die zwei Adressen und die zwei Prüfsummen ändern (`npm view
   @ameyanagi/reshiki@X.Y.Z dist.integrity`, ebenso `reshiki-headless`; ohne `sha512-` davor).
2. `python tools/build_drawing.py`, dann den Selbsttest. Der Abschnitt „Drawing editor“ prüft, worauf sich `host.js`
   verlässt: Dateiformat, Objektzahl, Ladungen, Kopfzeilenknöpfe, Tasten, Zwischenablage, Bilder, dunkle Fläche.
3. Schlägt dort nur ein Knopf fehl, hat sich die verborgene Kopfzeile verschoben: Abstände in `host.js` (`buttons`) anpassen.

Der Editor hat keine Programmierschnittstelle für Knöpfe, Auswahl und Ausschnitt. Deshalb klickt `host.js` an feste Stellen der
verborgenen Kopfzeile und liest die Auswahl über „Kopieren“. Das ist die empfindlichste Stelle bei Updates.
