[English](manual.en.md) | **Deutsch** · [Übersicht](../README.de.md)

# Elucida-Handbuch

Hier steht, wie du Elucida bedienst. Formeln, Schwellen und Literatur findest du in [Wie Elucida rechnet](methods.de.md).

## Herunterladen und starten

Lade unter **Releases** (rechts auf der Repository-Seite) die Datei für dein System herunter. Entpacke sie (das AppImage nicht) und starte das Programm.

| System | Datei | Starten |
|---|---|---|
| Windows | `Elucida-windows-x64.zip` | `Elucida\Elucida.exe` |
| macOS (Apple Silicon) | `Elucida-macos-arm64.zip` | `Elucida.app` |
| macOS (Intel, ab macOS 14) | `Elucida-macos-x64.zip` | `Elucida.app` |
| Linux (AppImage) | `Elucida-linux-x64.AppImage` | ausführbar machen, dann doppelklicken |
| Linux (Ordner) | `Elucida-linux-x64.tar.gz` | `Elucida/Elucida` |

Welcher Mac? Apple-Menü → Über diesen Mac: „Chip Apple M…“ ist Apple Silicon, „Prozessor Intel…“ ist Intel.

### Warnung beim ersten Start

Die App ist nicht signiert. Deshalb warnt das Betriebssystem.

- **Windows (SmartScreen):** „Weitere Informationen“ → „Trotzdem ausführen“.
- **macOS:** `Elucida.app` in „Programme“ ziehen und einmal doppelklicken (wird blockiert). Dann Systemeinstellungen → Datenschutz & Sicherheit → ganz unten „Dennoch öffnen“ → bestätigen.
- **macOS im Terminal (Alternative):** `xattr -dr com.apple.quarantine /Applications/Elucida.app`. Ab macOS 15 hilft „Rechtsklick → Öffnen“ nicht mehr.

### Hinweise für Windows und Linux

- **Windows:** Den Ordner `Elucida` zusammenlassen. Die `.exe` läuft nicht ohne den Ordner `_internal` daneben.
- **AppImage:** `chmod +x Elucida-linux-x64.AppImage` (oder Dateieigenschaften → „Als Programm ausführen“).
- **AppImage ohne FUSE:** Es braucht `fusermount` (Paket `fuse3`, meist vorinstalliert). Ohne startest du mit `./Elucida-linux-x64.AppImage --appimage-extract-and-run`.
- **Linux allgemein:** Die Distribution muss mindestens so neu wie Ubuntu 22.04 sein.

### Aktualisieren

Elucida sucht beim Start einmal am Tag nach einer neuen Version. Von Hand: **Hilfe → Nach Updates suchen …**. Abschalten: **Hilfe → Beim Start automatisch nach Updates suchen**.

1. In der Meldung **Aktualisieren** klicken. Die neue Version wird geladen und geprüft.
2. **Neu starten** klicken. Elucida speichert, schließt sich und startet neu.

Deine Verbindungen, Projekte und Einstellungen bleiben erhalten. Außerdem stehen in der Meldung **Release-Seite öffnen**, **Diese Version überspringen** und **Später**.

| Wenn kein Aktualisieren angeboten wird | Was hilft |
|---|---|
| Weitere Dateien im Programmordner | eigene Dateien dort herausnehmen |
| Keine Schreibrechte, zu wenig Speicherplatz | Rechte oder Platz schaffen |
| macOS startet aus einem geschützten Ordner | `Elucida.app` nach „Programme“ ziehen |
| Anderer Grund (steht in der Meldung) | neue Datei selbst laden und die alte App ersetzen |

*Ablauf im Detail und alte Versionen: [Wie Elucida rechnet](methods.de.md#herunterladen-und-starten).*

## Schnellstart: von der leeren Verbindung zur SI

Elucida hat zwei Ebenen. Eine **Verbindung** ist ein Ordner mit allen Daten einer Substanz. Ein **Projekt** ist der Ordner einer Veröffentlichung und enthält deren Verbindungen.

<p align="center"><img src="screenshots/welcome_dark_de.png" width="800" alt="Startbildschirm mit Filtern, Projekten und Verbindungen"></p>

Erst nur anschauen? Klick unten links auf **Beispielprojekt**. Beim ersten Mal wird es angelegt (Fortschritt unten), danach öffnet es sofort. Sonst:

1. **Verbindung anlegen.** **Neu → Neue Verbindung** oder die Karte **Neue Verbindung** auf der Startseite. Beim ersten Mal fragt ein Fenster nach dem Namen des Projekts, dem Namen der Verbindung (z. B. 3a) und dem Speicherort.
2. **Struktur eingeben.** Es öffnet sich der Tab **Verbindung**. Prüfe **Name / Probe** (die Nummer in der SI) und zeichne die Struktur. Summenformel und Molmasse erscheinen von selbst.
3. **Daten laden.** Zieh deine Messdateien ins Fenster. Elucida legt sie in den passenden Tab und fragt, wenn eine Datei nicht eindeutig ist. Ein leerer Tab zeigt, was er braucht, und lädt Dateien auch selbst.
4. **Auswerten.** Öffne den Tab. Die Abbildung steht in der Mitte, die Themen darunter, die Einstellungen rechts. Beschriftungen kannst du mit der Maus verschieben.
5. **Exportieren.** Oben rechts **Exportieren**, Formate ankreuzen, **Speichern**.
6. **SI erstellen.** **Datei → SI-Abschnitt exportieren …** schreibt sie als Word-Datei und PDF. Danach nennt Elucida, was noch fehlt.

Gespeichert wird automatisch. **Strg+Z** (macOS **⌘Z**) macht Änderungen rückgängig.

## Schnellstart: Projekt mit mehreren Verbindungen

1. **Projekt anlegen.** **Neu → Neues Projekt …**, Namen und Speicherort angeben. Mit **Vorhandenen Ordner verwenden …** wird ein vorhandener Ordner zum Projekt; Verbindungen darin werden aufgenommen.
2. **Angaben ausfüllen.** Reiter **Angaben**: Titel, Autoren, Adresse, DOI, Lizenz. Sie erscheinen auf dem Titelblatt der SI und in der README des Datensatzes.
3. **Verbindungen füllen.** Im Reiter **Verbindungen** auf **Neue Verbindung**. Gearbeitet wird wie oben. Zurück kommst du über den Pfad oben links.
4. **Gesamt-SI schreiben.** **Gesamt-SI** oben rechts. Word-Datei und PDF liegen im Ordner `SI/` des Projekts.
5. **Datensatz schreiben.** **Datenpakete (Zip)** oben rechts. Du bekommst je Verbindung ein Zip für ein Repositorium.

Vorlage, Kapitel und Inhalt der Pakete stellst du vorher im Reiter **Export** ein.

## Anleitungen

Schritt für Schritt durch einen Arbeitsablauf, mit Bildern:

- [Synthese und Charakterisierung bis zur SI](anleitungen/synthese-bis-si.de.md): Schema, Vorschrift, NMR, IR, HRMS, Elementaranalyse, SI-Abschnitt
- [UV-Vis: ε aus einer Verdünnungsreihe](anleitungen/uvvis-epsilon.de.md)
- [Elektrochemie: CV, SEC und H-Zelle](anleitungen/elektrochemie.de.md)
- [EPR: Spektren, Simulation und Fit](anleitungen/epr.de.md)
- [Kristallstruktur und DFT](anleitungen/struktur-dft.de.md)

Zum Ausprobieren ohne eigene Daten:

- **Hilfe → Beispielverbindung ansehen:** eine Verbindung mit künstlichen Daten für alle Tabs.
- **Hilfe → Beispielprojekt ansehen:** zwei erfundene Verbindungen (Vorstufe und Produkt). Es ist jedes Mal eine frische Kopie, deine Änderungen darin gehen verloren.

**Hilfe → Anleitung zu diesem Tab** (F1) öffnet den passenden Abschnitt dieses Handbuchs.

## Verbindungen, Projekte, Export

Alles zu einer Verbindung liegt in ihrem Ordner. Der Ordner-Knopf oben öffnet ihn im Explorer, Finder oder Dateimanager. Dateien, die du lädst, werden hineinkopiert. Deine Originale bleiben unverändert. Ein Rechtsklick auf einen Eintrag im Tab und **Im Ordner zeigen** führt zu seiner Datei. Der Pfeil neben dem Ordner-Knopf führt zu Messdaten, Abbildungen, Tabellen, SI oder Projekt.

Beim ersten Export schreibt Elucida eine `README.txt` in den Projektordner. Sie erklärt den Aufbau und benennt die Reaktionspfade. Eine eigene Datei dieses Namens bleibt, und gelöscht kommt sie nicht wieder.

### Dateien laden

- Du kannst Dateien ins Fenster oder auf das Programmsymbol ziehen.
- Der offene Tab wechselt dabei nie von selbst. Die Einblendung unten rechts nennt den Ziel-Tab und kann ihn anzeigen.

### Projekt aus einem Ordner

1. **Neu → Projekt aus einem Ordner …** wählen oder einen Ordner mit gemischten Messdaten ins Fenster ziehen. Ist ein Projekt offen, kommen die Daten auch dort hinein (**Ziel**: Dieses Projekt).
2. Die Liste zeigt je Verbindung ihre Messungen, den Reiter und den Grund der Zuordnung. **Zu klären** sammelt, was Elucida nicht sicher weiß, **Nicht erkannt** nennt den Grund.
3. Dateien oder eine Verbindung anklicken, um umzubenennen, zu verschieben, zusammenzulegen, aufzuteilen oder auszulassen. Dateien lassen sich auch auf eine Verbindung ziehen.
4. **Projekt anlegen.** Die Dateien werden kopiert, der Ordner bleibt unverändert. Nach „Abbrechen“ oder einem Fehler ist nichts angelegt.

**Zuordnung:** zuerst Unterordner, dann der Dateiname, dann Titel, Probe oder Kommentar in der Datei. Gleiche Dateien werden nur einmal geladen. Ordner, die schon ein Projekt oder eine Verbindung sind, kommen mit allen Daten mit.

**Laborbuchnummern** bestehen aus dem Kürzel der Person, auf Wunsch der Buchnummer (arabisch oder römisch) und der Nummer des Experiments: „ABC-123“, „ABC-2-045“, „ABC-II-045“, mit Bindestrich, Unterstrich, Punkt, Leerzeichen oder ohne. Ansätze und Fraktionen („ABC-123A“, „ABC-123-F2“) bleiben eigene Verbindungen. Reine Zahlen („1234“) zählen nur, wenn verschiedene Messungen dieselbe tragen. Ist das Kürzel zugleich der Name einer Messart („MS-123“, „CV-12“), ordnest du die Dateien selbst zu.

**Ähnliche Nummern:** Steht in einer Zeile „Sieht aus wie ABC-123 …“, ist eine Nummer vermutlich vertippt oder anders geschrieben. **Zusammenlegen** vereint beide, **Getrennt lassen** blendet den Hinweis aus. Ohne Antwort bleiben sie getrennt.

**Später weitere Daten:** Nach dem Umbenennen oder Zusammenlegen stehen die Nummern im Feld **Laborbuch-Nr.** der Verbindung. Lädst du später einen Ordner in dasselbe Projekt, gehen Dateien mit diesem Namen oder dieser Nummer in die vorhandene Verbindung (Vermerk „vorhanden“). Mit einem anderen Namen entsteht eine neue.

### Mehrere Dateien auf einmal

In der offenen Verbindung **Datei → Mehrere Dateien laden …** oder mehrere Dateien ins Fenster ziehen. Gehören sie in verschiedene Reiter, kommt erst die Vorschau. **Rückgängig** nimmt alle zusammen zurück. Ist der Reiter „Weitere“ offen, gehören PDF, SVG und PNG diesem Reiter.

### Verbindungen und Projekte öffnen

- **Datei → Öffnen …**, **Datei → Zuletzt geöffnet** oder den Ordner ins Fenster ziehen.
- Der Pfad **Übersicht › Projekt › Verbindung** oben führt zurück und wechselt zwischen Verbindungen.
- **Strg+Umschalt+P** führt zum Projekt, **Strg+Umschalt+H** zur Übersicht.
- Links auf dem Startbildschirm filtern **Alle Verbindungen**, **Zuletzt**, **Unvollständig** und **Substanz übrig**. Rechts wählst du **Galerie** oder **Liste**.
- Das Suchfeld auf dem Startbildschirm findet Verbindungen in allen Projekten: Name, Laborkürzel wie AB-1-234, Summenformel, Notiz.
- **Strg+F** springt zur Suche. In einer Verbindung oder auf der Projektseite filtert sie die Verbindungen des Projekts.
- **Datei → Verbindung als Kopie speichern …** sichert einen Zwischenstand.

### Ohne Projekt auswerten

**Neu → Schnellauswertung** legt eine Verbindung im internen Projekt „Einzelauswertungen“ an. Exporte fragen nach dem Zielordner. Später kannst du sie in ein Projekt verschieben. **Neu → Schnellvergleich** vergleicht abgelegte Dateien sofort.

### Projekte

<p align="center"><img src="screenshots/project_dark_de.png" width="800" alt="Projektseite mit Verbindungen, Gruppen und Checklisten"></p>

Die Projektseite hat die Reiter **Verbindungen**, **Computerchemie**, **Vergleich**, **Angaben** und **Export**. Jede Verbindung bleibt ein eigener Ordner und lässt sich auch allein öffnen.

- **Ordnen:** Zeilen ziehen oder **Nach Name sortieren**. Die Reihenfolge gilt für Gesamt-SI und Datensatz.
- **Gruppieren:** **Neue Gruppe …**, dann die Verbindung hineinziehen. Gruppen werden in der Gesamt-SI zu Unterkapiteln.
- **Vorhandene aufnehmen:** **Verbindung hinzufügen …**. Liegt sie außerhalb, wählst du **Verschieben** oder **Kopieren**.
- **Verschieben oder kopieren:** Rechtsklick → **In anderes Projekt verschieben …** oder **In anderes Projekt kopieren …** (z. B. für ein zweites Paper).
- **Herausnehmen:** Rechtsklick → **Aus dem Projekt nehmen (Ordner bleibt)**.
- **Löschen:** Rechtsklick in der Übersicht → **In den Papierkorb verschieben …**, auch für ein ganzes Projekt. Vorher nennt Elucida Dateizahl und Größe.

### Checkliste

Jede Verbindung zeigt, was noch fehlt. Pflicht sind ¹H, ¹³C, 2D-NMR, HRMS, IR und Schmelzpunkt. Ist im Tab **Verbindung** der Schalter **Literaturbekannt** an, reichen ¹H und ¹³C.

### Computerchemie

Im Reiter **Computerchemie** baust du Energieprofile und IRCs über mehrere Verbindungen. Die Rechnungen werden kopiert, die Verbindungen bleiben unverändert. Mehr unter [Reaktionspfad](#reaktionspfad).

### Exportieren

1. Im Tab oben rechts **Exportieren** klicken (**Strg+E**).
2. **Diese Abbildung** oder **Alles in diesem Tab** wählen und Formate ankreuzen: SVG, PowerPoint, PDF, PNG, CSV, Excel, Word.
3. **Speichern**. **Im Ordner zeigen** öffnet den Zielordner. Während des Exports zeigt ein Fenster den aktuellen Schritt. Mit **Abbrechen** hörst du jederzeit auf, und die Dateien des vorigen Exports bleiben unverändert. Nur der Export von Synthese oder NMR allein lässt sich nicht abbrechen.

Die Dateien landen in `figures/`, `tables/` und `SI/` der Verbindung. Gleichnamige Dateien werden überschrieben. Eine Abbildung für PowerPoint kopierst du mit **Bearbeiten → Abbildung kopieren (SVG)** (**Strg+Umschalt+C**).

Im Tab **Export** wählst du Abbildungen aus mehreren Tabs auf einmal. Die Auswahl gilt für Bilder, Tabellen, Folien und SI. **SI-Aufbau** ordnet die SI.

### Tabellen: Dateien, Excel und Kopieren

- **Für Excel** öffne `<Verbindung>_<Tab>_tables.xlsx`. Die Zahlen sind dieselben wie am Bildschirm.
- **Für Origin oder Python** nimm die CSV-Dateien in `tables/`. Sie enthalten die vollen Rohwerte.
- **CSV trotzdem in Excel:** **Daten > Aus Text/CSV**. Per Doppelklick öffnet ein deutsches Excel nur eine Spalte.
- **Direkt nach Word oder Excel:** Tabelle kopieren (Knopf an der Karte, Rechtsklick oder **Strg+C**). Word bekommt eine Dreilinien-Tabelle, Excel Zahlen.

### Datensatz für ein Repositorium

- **Eine Verbindung:** **Datei → Datenpaket (Zip) exportieren …**. Über **Auswahl ändern …** in der Meldung wählst du einzelne Dateien ab.
- **Ganzes Projekt:** Reiter **Export** der Projektseite, Bereich **Datensätze (Zip)**. Dort schaltest du Verbindungen und Datenarten an oder ab.
- **Laborkürzel** wie `AB-1-234` werden durch die Verbindung ersetzt, Datum und Uhrzeit gelöscht. Deine Originale ändern sich nicht.
- **NMR-Rohdaten nach ACS:** dort **FID for Publication (ACS)** ankreuzen.

PDF, MNova und Bruker-.d lassen sich nicht bereinigen. Elucida nennt die betroffenen Dateien.

### Gesamt-SI und Angaben zum Manuskript

- **Vorlage, Kapitel, Verbindungen:** Reiter **Export** der Projektseite.
- **Abbildungen je Verbindung:** im Tab **Export** der jeweiligen Verbindung.
- **Methoden und Einleitungen:** **SI-Texte …** oben auf der Projektseite.
- **Data Availability Statement:** Reiter **Angaben**. Es gehört ins Manuskript, nicht in die SI. Kopiere es von dort.
- **„Figure S1“ oder „Supplementary Figure 1“:** Reiter **Angaben**, **Gesamt-SI: Bezeichner**.

### Entfernen und Rückgängig

Messungen, Rechnungen, Abbildungen, Struktur und Schema entfernst du am jeweiligen Eintrag. **Rückgängig** oder **Strg+Z** holt sie zurück, **Strg+Y** (macOS **⌘⇧Z**) wiederholt. Originale außerhalb des Verbindungsordners werden nie angefasst.

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| Blauer Punkt an einem Tab | dort ist etwas Neues angekommen | Tab öffnen |
| „⚠ ohne Projekt“ | die Verbindung gehört zu keinem Projekt | die Frage nach der Zuordnung bestätigen |
| Meldung mit „Erneut versuchen“ | Speichern ist nicht gelungen | Ursache beheben, erneut versuchen |
| Projektdatei außerhalb geändert | es gibt zwei Fassungen | eine wählen, die andere wird gesichert |
| „Nichts gespeichert“ beim Export | eine Zieldatei ist geöffnet oder schreibgeschützt | Programm schließen, neu exportieren |

*Ordneraufbau, Dateiformate und Datenpakete im Detail: [Wie Elucida rechnet](methods.de.md#verbindungen-projekte-export).*

## Reaktionspfad

Ein Reaktionspfad ist das Energieprofil aus deinen Rechnungen, mit Strukturen und Barrieren. Er ist eine Seite: oben die Stufen als Chips, in der Mitte das Diagramm, unten die Themen, rechts die Karte zum gewählten Thema.

<p align="center"><img src="screenshots/paths_dark_de.png" width="800" alt="Reaktionspfad mit Stufen, Diagramm und Karte Energie"></p>

**Dateien:** Ausgaben von ORCA und Gaussian, auch eine IRC. Du kannst sie auch ins Fenster ziehen.

### In sechs Schritten zum Diagramm

1. **Pfad anlegen.** Öffne auf der Projektseite den Reiter **Computerchemie** und klick unter **Reaktionspfade** auf **Neuer Pfad …**.
2. **Rechnungen laden.** Klick neben den Chips auf **Rechnungen**: **Rechnungen laden …** oder **Aus Verbindungen übernehmen …**. Der Pfad bekommt eigene Kopien, jede Rechnung wird eine Stufe.
3. **Stufen ordnen und verbinden.** Zieh die Chips um. Zieh vom Ende einer Stufe auf eine andere, um sie zu verbinden.
4. **Energie wählen.** Im Thema **Energie** stellst du **Größe**, **Bezug** und **Einheit** ein.
5. **Anpassen.** Klick im Bild auf Stufe, Verbinder, Pfeil, Beschriftung, Abschnitt oder Achse. Die Karte zeigt die passende Einstellung. Eine Stufe verschiebst du, indem du sie an ihrer Linie ziehst.
6. **Exportieren.** Oben rechts **Exportieren**, Formate wählen, **Speichern**.

### Eine Stufe einstellen

- **Beschriftung:** mit Tief- und Hochstellung, z. B. „H₂O“ oder „TS1‡“.
- **Rechnung der Stufe:** Eine Stufe kann die Summe mehrerer Rechnungen sein (A + B, 2 H₂O), siehe **Rechnung addieren**. Atome und Ladung müssen über den ganzen Pfad gleich sein.
- **Mehr:** Schritt, Pfade, Lage, Breite und Farbe.

### Einzelpunktenergien verwenden

Im Thema **Energie** lädst du mit **Einzelpunkte laden** Einzelpunktrechnungen derselben Geometrien.

### Konformere einer Spezies

Mit **Konformer hinzufügen** gibst du einer Stufe weitere Konformere. **Tiefstes G** (Vorgabe) nimmt nur das günstigste, **Boltzmann** bildet die Summe über alle. Für ein Spiegelbildpaar trägst du die Entartung g = 2 ein.

### Strukturen an die Stufen

Zeichne die Struktur, lies sie aus einer Datei oder übernimm sie von einer Verbindung. Sie wandert mit der Stufe. Passt eine Verbindung des Projekts zur Rechnung, schlägt Elucida ihre Struktur vor und sagt, ob die Bindungen stimmen. Die Größe aller Strukturen stellst du unter **Stil** ein.

**3D-Ansicht an die Stufe** nimmt Molekül oder Orbital so, wie es auf der Seite **3D** gedreht ist.

### Barrieren und Achsen

- **Barrieren:** Mit **Pfeil hinzufügen** setzt du einen Pfeil zwischen zwei Stufen. Du wählst Von, Nach und Zeichen (ΔG‡, ΔΔG‡, ΔG oder nur die Zahl). Der Wert folgt jeder Änderung.
- **Achsen:** Bereich beider Achsen, Teilstriche und Titel. Der Bereich gilt für die gewählte Einheit.

### Summen, Abschnitte, freies Zeichnen

Unter ⋯ findest du zusammengesetzte Energien, Abschnitte, Größe und **Frei zeichnen**. Letzteres ist eine Zeichenfläche mit dem Diagramm, für Pfeile, Formeln und weitere Bilder. Sie ist dann das Bild des Pfads in Export und SI; ihr Diagramm zieht nach. Mit gewähltem **Bildstil** bekommt dieses Bild in Export und SI Breite, Schriften und Linienstärken des Verlags; Strukturen und Bilder schrumpfen mit. CDXML und CDX bleiben, wie sie gezeichnet sind.

### Werte als Tabelle und in der SI

**Tabellen** oben rechts öffnet die Seiten, zu denen es Werte gibt: zusammengesetzte Energien, Ladungen, Energietabelle, Rechnung für die SI und Konformere.

Das Diagramm steht immer in der SI des Projekts. Auf der Seite **SI-Text** wählst du unter **In die SI** zusätzlich Methodentext, Energietabelle, Konformere und Koordinaten.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| ΔG je Stufe | Frequenzrechnungen |
| Summe aus mehreren Rechnungen | gleiche Atome und Ladung über den ganzen Pfad |
| Boltzmann-Summe | G aller Konformere, gleiche Methode, Temperatur und gleicher Druck |

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| „Kein Wert: Unter der Abbildung steht der Grund.“ | die Stufe lässt sich nicht rechnen | Grund unter dem Bild lesen |
| „Konformere ohne G (…): Frequenzrechnung nötig“ | es fehlt G | Frequenzrechnung laden |
| „Konformere mit verschiedenen Methoden (…), nicht vergleichbar“ | die Summe wäre falsch | alle mit derselben Methode rechnen |
| „Pfeile ohne Wert: n. Eine der beiden Stufen fehlt im Bild.“ | ein Pfeil hängt in der Luft | Stufe zurückholen oder Pfeil entfernen |

### Export

Das Diagramm gibt es als SVG, PowerPoint, PDF und PNG, die Werte als CSV und Excel. Mit SVG entsteht auch eine CDXML mit Linien, Texten und Strukturen als einzelnen Objekten. **Ganzer Reaktionspfad** schreibt zusätzlich die 3D-Bilder und mit CSV die Koordinaten (xyz).

*Formeln und Bedingungen: [Wie Elucida rechnet](methods.de.md#reaktionspfad).*

## Vergleich (Projekt)

Der Reiter **Vergleich** der Projektseite stellt Verbindungen nebeneinander. Du kannst beliebig viele benannte Vergleiche anlegen. Die Werte kommen aus den Tabs der Verbindungen, nichts wird neu ausgewertet.

<p align="center"><img src="screenshots/comparison_dark_de.png" width="800" alt="Offener Spektrenvergleich mit Strukturen in Kurvenfarbe"></p>

### In fünf Schritten zum Vergleich

1. **Anlegen.** Klick auf die Karte **Neuer Vergleich …** und wähle die Art.
2. **Verbindungen wählen.** Sie stehen als Chips oben. **+ Verbindung** holt weitere ins Bild, ein Klick auf einen Chip öffnet seine Karte. Ziehen ordnet um.
3. **Stand prüfen.** Ist eine Verbindung veraltet oder fehlt ihr Stand, klick auf **Aktualisieren**.
4. **Einstellen.** Unten in den Themen, z. B. **Kurven**, **Achsen** und **Texte**.
5. **Exportieren.** Oben rechts **Exportieren**.

Die Karten der Vergleiche zeigen Vorschau, Name und Stand. Ein Rechtsklick entfernt einen Vergleich, exportierte Dateien bleiben. Zurück geht es über die Pfadleiste oben; dort wechselst du auch zwischen Vergleichen. Der Name ist zugleich der Dateiname der Exporte und im Projekt eindeutig (Groß- und Kleinschreibung zählt nicht).

**Rückgängig/Wiederholen** (Strg+Z) gilt für den offenen Vergleich, nie für die Daten der Verbindungen.

### Was lässt sich vergleichen?

| Vergleich | Daten aus | Das ist nötig |
|---|---|---|
| CV-Stapel | CV-Tab | gleiche Referenzskala wie die erste Verbindung |
| Spektren: UV-Vis (ε) | UV-Vis (ε) | Konzentration und Molmasse |
| Spektren: UV-Vis, Emission | UV-Vis, Fluoreszenz | normierte Darstellung |
| Spektren: IR | IR + EA | gleiche Darstellung (Transmission oder Absorbanz) |
| Spektren: EPR (Feld) | EPR-Tab | gleiche Mikrowellenfrequenz oder **Frequenz angleichen** |
| Spektren: EPR (g) | EPR-Tab | Frequenz in der Datei |
| Spektren: SEC, Endspektrum | SEC-Tab | Absorbanz, kein Rohsignal |
| Spektren: TD-DFT | TD-DFT-Tab | eine Rechnung |
| NMR gestapelt | NMR-Tab | eigenes Spektrum aus FID oder .mnova, Phase und Referenz bestätigt, gleicher Kern |
| H-Zelle | H-Cell | Lade/Entlade-Messungen; Prozent nur, wenn alle ein Q_theo haben |
| UV-Vis-Kinetik | Kinetik | Kinetik-Reihen |
| Messkurven | HPLC/TGA/DSC, IR + EA (Raman), HRMS, Fluoreszenz, SEC, H-Cell, X-Ray (PXRD) | dieselbe Messart; gleiche Referenz, Ionisierung bzw. Strahlung wie die erste Kurve |
| Größe gegen Größe | alle Tabs oder eigene Werte | je Verbindung eine Zahl für beide Achsen, gleiche Einheit und Referenz |
| HOMO und LUMO | DFT-Tab | geschlossenschalige Rechnung mit Orbitalenergien |
| Strukturen überlagern | X-Ray, DFT | zwei Strukturen mit mindestens vier Nicht-H-Atomen und eindeutiger Zuordnung |
| Tabelle | alle Tabs | nichts weiter; du kannst Werte auch eintippen |
| Zusammenstellung | Vergleiche, SVG, PDF, PNG | mindestens ein Feld |

Der Vergleich H-Zelle zeigt die Kapazität je Zyklus. Potentialkurven gibt es unter **Messkurven**.

### CV stapeln

Je Verbindung ein Cyclovoltammogramm, oben in der Liste liegt oben im Bild. **Anordnung** wählt gestapelt oder **Überlagert**, **Abstand** den Abstand in Vielfachen der größten Kurvenhöhe.

- **Karte der Verbindung:** Messung, **Zyklus**, **Redoxpaar** und **Zahl am Peak** (Hinpeak, E_pa, E_pc, E½ oder keine).
- **Strukturen:** stehen neben ihrer Kurve, sind ziehbar und abschaltbar, alle im selben Maßstab. **Größe der Strukturen** ist die Breite der breitesten; „auto“ passt zur Schrift.
- **Normiert:** teilt jede Kurve durch ihren größten Betrag.
- **Faktor:** streckt nur die gewählte Kurve im Bild.
- **Maßstabsbalken:** ersetzt die Zahlen der y-Achse. Die **Balkenlänge** ist je Kurve frei, die Lage ziehbar.
- **Struktur des Standards:** zeigt den internen Standard über seiner Welle.

### Spektren übereinander

Wähle im Thema **Kurven** den **Inhalt** (siehe Tabelle) und schalte bei Bedarf **Gestapelt** ein. **Strukturen** zeigt je Verbindung ihre Struktur, mit **Struktur in Kurvenfarbe** gefärbt, sonst schwarz.

**Normierung [nm]** setzt bei normierter Absorption das Maximum in diesem Bereich auf 1, z. B. eine Bande über 400 nm. Ein leeres Feld heißt automatisch (Maximum der ganzen Messung). Bei mehreren ε-Serien wählst du die Serie je Verbindung.

### NMR gestapelt

1D-Spektren eines Kerns auf gemeinsamer ppm-Achse, von mehreren Verbindungen oder von einer bei verschiedenen Temperaturen oder Lösungsmitteln (**Weitere Messung**).

Du brauchst Messpunkte: ein Spektrum aus Bruker-FID oder .mnova, mit bestätigter Phase und Referenz im NMR-Tab. Ein MNova-Bild wird abgelehnt. Der Grund steht unter dem Bild; im Menü **+ Verbindung** blendest du ihn mit „… nicht mehr nennen“ aus.

- **Bild:** **Kern**, **Abstand** der Grundlinien (0 legt die Spektren übereinander), Name an jeder Kurve, auf Wunsch mit Lösungsmittel, Frequenz und Temperatur.
- **Achse unterbrechen** (Thema **Achsen**): blendet das breiteste Stück ohne Signal aus. Jeder weitere Klick unterbricht erneut. Die Bereiche kannst du ändern oder entfernen.
- **Auf höchstes Signal skalieren:** gibt allen Spektren dieselbe Höhe. **Signal aus [ppm]** legt den Bereich dafür fest.
- **Ohne Lösungsmittelsignal:** nimmt dessen Linien aus. Sind sie höher, laufen sie oben aus dem Bild.
- **Faktor:** streckt ein einzelnes Spektrum zusätzlich.

### H-Zelle und UV-Vis-Kinetik

- **H-Zelle:** Kapazität gegen Zyklus mehrerer Messungen, Coulomb-Effizienz an der rechten Achse.
- **UV-Vis-Kinetik:** Absorbanz gegen Zeit mehrerer Reihen. Wähle **Reihe**, **Zeiteinheit** und absolut oder relativ zum ersten Spektrum. **Fits zeigen** (Vorgabe aus) zeichnet den Fit erster Ordnung dazu.

### Messkurven

1. Wähle unter **Kurven** den **Inhalt**. In der Liste stehen die Messarten, von denen es im Projekt Kurven gibt.
2. Stelle **Anordnung** auf gestapelt oder überlagert, im Stapel auch den **Abstand**.
3. Klicke auf eine Verbindung und wähle Messung, Zyklus oder Wellenlänge. **Weitere Messung** fügt eine zweite Kurve derselben Verbindung hinzu.

- **Faktor** und **Versatz** ändern nur das Bild. Bildunterschrift und Methodentext nennen beide.
- **Normiert** teilt jede Kurve durch ihren höchsten Wert im gezeigten Bereich, bei Raman und PXRD nach Abzug des niedrigsten.
- **Maßstabsbalken** ersetzt die Zahlen der y-Achse. Kurven mit verschiedenen Faktoren bekommen je einen eigenen.
- **Logarithmische y-Achse** gibt es bei Abklingkurven.
- Verschiedene Bedingungen (Heizrate, Anregungswellenlänge, Laser …) stehen als Hinweis unter dem Bild.

### Größe gegen Größe

1. Wähle für **x-Achse** und **y-Achse** eine Größe aus den Tabs oder **Eigene Werte**.
2. Bei eigenen Werten: **Größe** und **Einheit** eintragen, dann je Verbindung die Zahl.
3. **Gerade → Lineare Regression** zeichnet die Ausgleichsgerade, ab drei Punkten mit verschiedenem x. Sie ist ungewichtet. Der Standardfehler kommt aus der Streuung der Punkte um die Gerade, Messunsicherheiten der einzelnen Werte gehen nicht ein.

Hat eine Verbindung mehrere Werte (etwa Banden), klickst du sie an und wählst einen. Andere Einheiten oder Referenzen werden nicht umgerechnet; der Punkt fehlt, und ein Hinweis nennt ihn.

Bildunterschrift und Methodentext nennen je Achse Verfahren und Bedingungen. Sind sie verschieden, steht ein Hinweis unter dem Bild.

### HOMO und LUMO

Die Energien kommen aus der Ausgabedatei der Rechnung. **Energien anschreiben**, **Abstand HOMO–LUMO** und **Orbitalbilder** sind einzeln schaltbar. Bilder gibt es für Orbitale, die im DFT-Tab der Verbindung geladen sind. Verschiedene Methoden, Basissätze oder Programme stehen als Warnung unter dem Bild. Offenschalige Rechnungen werden ausgelassen.

### Strukturen überlagern

Vorgabe ist Kristallstruktur gegen Rechnung der ersten Verbindung, die beides hat. Unter **Struktur** wählst du je Zeile eine andere.

- **Drehen:** mit der Maus im Bild; **Ansicht zurücksetzen** führt zurück.
- **Zuordnung:** nach Element und Verknüpfung, ohne Bindungsordnungen. Erlaubt die Symmetrie mehrere, gilt die mit der kleinsten RMSD.
- **Verschiedene Moleküle:** überlagert wird der größte gemeinsame Teil. Passt er an mehreren Stellen, gibt es kein Bild, sondern den Grund.
- **H-Atome einrechnen:** Vorgabe aus, weil X–H-Abstände in Kristallstrukturen systematisch zu kurz sind.
- **Spiegelbild überlagern:** für Racemate. Bildunterschrift und Methodentext nennen es.

Die CSV enthält alle Atompaare mit ihrem Abstand.

### Mehrere Messungen und eigene Beschriftung

**Weitere Messung** zeigt eine zweite Messung derselben Verbindung als eigene Kurve. Im Feld **Beschriftung** benennst du sie für Bild, Legende und Unterschrift. Leer heißt: Name der Verbindung, bei mehreren Messungen mit der Messung.

### Tabelle

Die Zeilen sind die Verbindungen in der Reihenfolge des Projekts. Du kannst einzelne aus der Tabelle nehmen.

- **Größen**, **Aus den Tabs:** ein Wert, den die Verbindungen liefern, z. B. Summenformel, Schmelzpunkt, λ_max, E½, g, HRMS-Δ oder Kristallparameter. Name und Einheit stehen fest.
- **IR: Bande** und **NMR: Verschiebung:** gib **Ziel** und **Toleranz** an. Die Zelle zeigt das nächste Signal aus der Liste des Tabs.
- **Eigene:** eine Größe zum Eintippen, z. B. „IR (CN2)“ mit Einheit „cm-1“.
- **Gruppenkopf:** zweiter Kopf über benachbarten Größen, z. B. „Experimental“.
- **Eigene Zeilen:** Verbindungen außerhalb des Projekts, etwa aus der Literatur.
- **Zellen und Anordnung:** **Verbindungen als Spalten** dreht die Tabelle. Doppelklick ändert eine Zelle. Überschriebene Tab-Werte sind orange, **Wert des Tabs** stellt sie zurück.
- **Herkunft als Fußnote** (Thema **Zellen und Anordnung**): nennt unter der Tabelle Verfahren, Bedingungen und von Hand eingetragene Werte. In neuen Tabellen an, in älteren aus. Verschiedene Bedingungen stehen am Bildschirm immer als Hinweis unter der Tabelle.

Export als Word (Dreilinien-Tabelle wie in der SI, Namen fett), Excel und CSV. **Kopieren** legt formatierten Text in die Zwischenablage.

### Zusammenstellung

Mehrere Vergleiche und fertige Abbildungen werden Felder (a), (b), (c) eines Bildes, z. B. ein CV-Stapel über einem Square-Wave-Voltammogramm.

1. **+ Feld** setzt ein Feld ein.
2. Je Feld **Höhe** und **Neben dem vorigen Feld** (dann auch **Breite**). Ziehen ordnet um.
3. Unter **Anordnung der Felder**: **Gesamtbreite**, **Abstand**, **Schriftgröße**, **Buchstaben**, **Achsen ausrichten**, **Gemeinsame x-Achse**.

Ein Klick ins Bild wählt das Feld, ein Doppelklick öffnet seinen Vergleich. Änderungen dort erscheinen hier von selbst. Eine Datei von außerhalb wird ins Projekt kopiert. Für sie schreibst du die Unterschrift selbst.

### Schnellvergleich ohne Projekt

1. Wähle **Neu → Schnellvergleich** im Startbildschirm oder im Menü der Karte **Neuer Vergleich …**.
2. Zieh Dateien oder Ordner auf die Fläche, oder nimm **Dateien hinzufügen**.
3. Doppelklick auf eine Datei öffnet ihre Einzelauswertung.

Elucida liest die Art aus der Datei (CV, H-Zelle, UV-Vis, IR, EPR, SEC, NMR, HRMS, X-Ray, DFT) und legt die Auswertung im internen Projekt „Einzelauswertungen“ an. Was nicht erkannt wird, steht mit **Grund** unter **Nicht erkannt**; **Liste leeren** räumt auf. Passen zwei Arten, wählst du selbst.

### Vergleich in die Gesamt-SI

Öffne unten ⋯ → **Vergleich**, schalte **Aufnehmen** ein (Vorgabe aus) und wähle das **Kapitel**. Bei eigener Überschrift heißt ein leeres Feld **Überschrift**: der Name des Vergleichs. Gezeichnet wird genau, was die Seite zeigt.

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| Veraltet | die Verbindung wurde seit ihrem Stand geändert | **Aktualisieren** |
| Fehlt | es gibt noch keinen Stand, die Werte bleiben leer | **Aktualisieren** |
| Frühere Regel | die Werte gelten, würden heute aber anders gerechnet | **Neu auswerten**, wenn du die neue Regel willst |
| „Ohne aktuellen Stand (nicht im Vergleich): …“ | diese Verbindungen fehlen im Bild | **Aktualisieren** |
| Hinweis unter dem Bild | eine Verbindung passt nicht (Skala, Frequenz, Darstellung, fehlende Daten) | den genannten Grund im Tab beheben |

### Export

Abbildungen landen als PDF, SVG und PNG in `comparisons/figures/`, Tabellen als Excel und CSV in `comparisons/tables/`, als Word in `comparisons/SI/` im Projektordner.

*Was im Stand steht und wie gerechnet wird: [Wie Elucida rechnet](methods.de.md#vergleich-projekt).*

## Verbindung

Der Tab **Verbindung** steht ganz links. Er legt Nummer und Struktur fest, alle anderen Tabs und die SI übernehmen sie. Der Tab selbst zeigt Nummer und Summenformel.

<p align="center"><img src="screenshots/compound_dark_de.png" width="800" alt="Tab Verbindung mit Zeicheneditor und Angaben"></p>

**Dateien:** ChemDraw (CDXML) oder ein Bild der Struktur (SVG, PDF, PNG).

1. **Name / Probe** ausfüllen: die Nummer aus der SI, z. B. 3a.
2. Struktur zeichnen oder mit **Strukturdatei …** laden.
3. Summenformel und Molmasse prüfen.
4. Unter **Für die SI** den **Schmelzpunkt** eintragen oder **Öl** einschalten.

Es gibt kein OK: Ein Feld gilt, sobald du es verlässt. Ein geleertes Feld für Formel oder Molmasse nimmt wieder den Wert der Zeichnung.

### In ChemDraw zeichnen

Menü **…** über der Zeichnung → **In ChemDraw bearbeiten**. Es öffnet sich die vorbereitete Datei der Verbindung. Speichere in ChemDraw, und Elucida übernimmt Struktur, Formel und Molmasse.

### Salze eingeben

Zeichne Kation und Anion als getrennte Teile. Gängige Gegenionen wie PF6 oder BF4 dürfen als Text stehen. Von Hand geht auch die Formel „[C10H16N]+ [PF6]-“.

### Reinheit belegen

Kreuze unter **Reinheit belegt durch** die Methoden an. Die SI bekommt dann den passenden Satz. Elucida kann aus den Daten einen Vorschlag machen. Eingetragen wird er erst mit **Vorschlag übernehmen**.

### Interne Angaben

**Laborbuch-Nr.**, **Notiz** und **Substanz übrig** (mit **Probennummer**) erscheinen nie in SI oder Datenpaket. Du findest die Verbindung damit auf dem Startbildschirm wieder.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| Struktur in Abbildungen und SI | Zeichnung oder Strukturdatei |
| Schmelzpunkt in der SI | **Schmelzpunkt** oder **Öl** |
| Satz zur Reinheit | mindestens eine Methode |

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| Molmasse passt nicht zur Formel | du hast sie selbst eingetragen | Feld leeren oder Wert prüfen |
| Zeichnung enthält mehrere Moleküle | Formel und Molmasse gelten für alle zusammen | nur ein Molekül zeichnen (Salze ausgenommen) |
| Gegenion fehlt? | die Ladungen ergeben nicht null | Gegenion ergänzen |
| Unbekannte Beschriftung | Formel und Molmasse bleiben leer | Gegenion zeichnen oder Formel eintippen |

*Regeln für Formel, Salze und Reinheit: [Wie Elucida rechnet](methods.de.md#verbindung).*

## SI-Abschnitt (Word)

Elucida schreibt die SI als Word-Datei und als PDF. Für eine Veröffentlichung nimmst du die **Gesamt-SI** des Projekts: ein Dokument mit allen Verbindungen. Eine einzelne Verbindung kannst du auch für sich exportieren.

<p align="center"><img src="screenshots/project_si_dark_de.png" width="800" alt="SI-Aufbau eines Projekts mit Kapiteln, Verbindungen und Seitenvorschau"></p>

### Word oder PDF

| Datei | Wofür | Bilder |
|---|---|---|
| **Word** | weiterschreiben und mit anderen bearbeiten | Diagramme als Vektorgrafik, 3D-Bilder und Fotos mit bis zu 400 dpi |
| **PDF** | einreichen und weitergeben | Diagramme als Vektorgrafik, 3D-Bilder und Fotos mit bis zu 600 dpi |

Vorgabe ist beides. Du wählst es unter **Datei**: im Tab **Export** bei **SI**, im Reiter **Export** des Projekts bei **Gesamt-SI** oder in der Karte **SI-Form**. Die Wahl gilt überall auf diesem Rechner.

Beide Dateien haben denselben Inhalt und dieselben Nummern. Im PDF springt ein Klick ins Inhaltsverzeichnis zum Kapitel. Text, den du später in Word änderst, steht nicht im PDF; speichere es dann aus Word neu.

### Gesamt-SI des Projekts

1. **Projektseite öffnen** (Strg+Umschalt+P) und dort den Reiter **Export**.
2. **Auf SI-Aufbau umschalten** (oben rechts). Links stehen die Kapitel mit allen Verbindungen, in der Mitte die Seitenvorschau, rechts die Einstellungen.
3. **Ordnen und abwählen.** Zieh Zeilen, Verbindungen oder Kapitel an ihren Platz. Das Häkchen nimmt sie heraus. Ohne Änderung gilt der übliche Aufbau.
4. **Gesamt-SI** oben rechts klicken. Die Dateien liegen im Ordner `SI/` des Projekts.

- Jede Verbindung steht zugeklappt unter ihrem Namen. Du kannst sie ganz verschieben und abwählen, aufgeklappt auch einzelne Elemente.
- Ein graues Häkchen heißt: in der Verbindung abgewählt. **… öffnen** führt dorthin.
- Kapiteltexte, allgemeine Vorschriften, Vergleiche und Reaktionspfade sind eigene Zeilen mit einem Knopf zu ihrer Seite.
- Echte Unterschriften und Nummern zeigt die Vorschau nach dem ersten Export von dieser Seite.

Aus dem Aufbau einer Verbindung übernimmt die Gesamt-SI Breiten, Unterschriften, eigene Texte und die Reihenfolge innerhalb eines Kapitels. Die Kapitel wählst du im Projekt. „Materials and Methods“ steht nur drin, wenn es einen eigenen Text oder Aufbau-Texte der Tabs gibt.

### Aufbau ändern

Das gilt für das Projekt und für eine einzelne Verbindung gleich.

- **Reihenfolge:** Zeile oder Kapitel ziehen oder mit Strg+Pfeil verschieben, auch in ein anderes Kapitel.
- **Abwählen:** Das Häkchen nimmt ein Element oder ein Kapitel heraus. Es ist dieselbe Auswahl wie bei den Kacheln unter **Dateien**.
- **Eigener Text:** **+ Text** fügt Text ein, auf Wunsch als Überschrift. **+ Kapitel** legt ein eigenes Kapitel an.
- **Abbildung:** **Breite** (2–16 cm), **Je Seite** und **Unterschrift**. Leer oder „automatisch“ übernimmt die Angabe aus dem Tab.
- **Vorschau:** Ein Klick wählt die Zeile. **Vorschau vervollständigen** (nur bei einer Verbindung) erzeugt alle Abbildungen; das dauert so lange wie ein Export.
- **Zurücksetzen:** **Zurück zum üblichen Aufbau** (Karte **Ganzes Dokument**, ohne gewählte Zeile) nimmt Reihenfolge, Texte, Breiten und Unterschriften zurück.

Tastatur: Pfeile wählen, Leertaste setzt das Häkchen, Eingabe geht in die Einstellungen, Entf entfernt eigenen Text, Doppelklick öffnet den Tab. Jeder Schritt lässt sich rückgängig machen.

### SI einer einzelnen Verbindung

Auf der Seite **SI-Aufbau** einer Verbindung sagt eine Zeile unter dem Titel, wo die Gesamt-SI ihres Projekts steht.

1. **Tab Export öffnen.** Du bist auf der Seite **Dateien**.
2. **Abbildungen wählen.** Klick auf die Kacheln. Die Auswahl gilt für Bilder, Tabellen, Folien und SI.
3. **Teile wählen.** Rechts unter **SI**: Charakterisierung, NMR-Spektren, Abbildungen, Methodik, Kristallstruktur, DFT.
4. **Datei und Schrift wählen.** Vorgabe Word und PDF, Arial, 11 pt.
5. Bei **SI** auf **Exportieren** klicken, oder **Datei → SI-Abschnitt exportieren …**.

Die Dateien heißen `SI/<Verbindung>_SI.docx` und `SI/<Verbindung>_SI.pdf`. So sind sie aufgebaut:

- **Anfang:** Inhaltsverzeichnis, dann Synthese und Charakterisierungsabsatz (m.p.; IR; HR-MS; UV-Vis; Elemental analysis).
- **Je Methode ein Kapitel** auf einer neuen Seite: erst der Methodentext, danach Abbildungen und Tabellen. NMR, Kristallstruktur und Rechnungen haben Unterkapitel wie 2.1 und 2.2.
- **Seitenzahlen** S1, S2 … Sie und das **Inhaltsverzeichnis** schaltest du in der Karte **SI-Form** aus.

Der Schmelzpunkt kommt aus dem Tab **Verbindung**, die UV-Vis-Zeile von der Seite **SI-Zeile** im UV-Vis-Tab.

Teile ohne Daten fallen weg, fehlende Angaben nennt die Meldung nach dem Export.

Den Aufbau änderst du auf derselben Seite **SI-Aufbau**, hier im Tab **Export** der Verbindung.

<p align="center"><img src="screenshots/si_dark_de.png" width="800" alt="SI-Aufbau einer einzelnen Verbindung"></p>

### Vorgaben der Verlage

Ist keine Zeile gewählt, stehen rechts die Karten **Bildstil**, **SI-Form** und **Datenregeln**, getrennt wählbar. Unter den Werten steht, woher sie stammen und ob die Quelle sie verlangt oder empfiehlt.

**Als eigene Vorgabe anlegen** kopiert die Werte in eine Vorgabe auf diesem Rechner, die du ändern und umbenennen kannst. Die Karte **Prüfung** zeigt, was erfüllt, nicht erfüllt oder nicht prüfbar ist, und führt mit **Zeigen** zur Stelle.

### Texte für das Manuskript

- **Kopieren:** steht in den Textkarten oben rechts, etwa bei Unterschrift, IR-, NMR-, EA- und HRMS-Zeile.
- **Methodentext:** UV-Vis (ε), CV, SEC und EPR haben ihn in der Karte **Methodentext** (Seite **SI-Text**). Häng ihn an den Aufbau-Absatz deines SI-Abschnitts an.
- **Aufbau-Text (SI) …:** dein Absatz zu Gerät und Aufbau. Er bleibt nur auf diesem Rechner und steht vor den Abbildungen des Tabs.

In der SI steht der Methodentext am Anfang seines Kapitels, wenn unter **SI** der Teil **Methodik** gewählt ist.

### Folien (PPTX)

**Folien (PPTX)** im Tab **Export** schreibt die gewählten Abbildungen als `figures/<Verbindung>_slides.pptx`: eine Folie je Abbildung, darunter die Unterschrift als bearbeitbares Textfeld. Mit dem Format PPTX kommt jede Abbildung auch beim **Exportieren** als eigene Folie mit. Das Reaktionsschema ist auf seiner Folie ein bearbeitbares ChemDraw-Objekt. Auch Packung, PXRD, Orbitalbilder, NTO und die Abbildungen aus „Weitere“ kommen auf Folien.

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| „neu“ | nach deiner ersten Änderung dazugekommen, steht am üblichen Platz | verschieben, falls nötig |
| „nicht mehr vorhanden“ | das Element gibt es nicht mehr, der Export nennt es | Zeile mit dem Papierkorb entfernen |
| „Lage geschätzt“ | wo eine Seite umbricht, entscheidet erst die fertige Datei | im PDF oder in Word prüfen |
| leerer Rahmen in der Vorschau | Abbildung noch nicht erzeugt | **Vorschau vervollständigen** |
| „Prüfung: n nicht erfüllt“ | eine Vorgabe ist verletzt | **Zeigen** |

### Meldung nach dem Export

Unten rechts stehen Ziel, Formate, benutzte Teile und abgewählte Abbildungen. Ein Klick führt zur Auswahl (**Formate ändern**, **Auswahl ändern**, **Ordner öffnen**). Konnte eine Datei nicht gelesen werden, erscheint zuerst eine Zeile wie „SI gespeichert – 2 Hinweise“; **Details** zeigt alles, **Schließen** nimmt sie weg.

*Seitenaufteilung, Unterschriften und Speicherorte der Auswahl: [Wie Elucida rechnet](methods.de.md#si-abschnitt-word).*

## Synthese-Tab

Hier entstehen „Synthesis of **Name**“, Reaktionsschema und Vorschrift, als eigene Word-Datei oder als Teil der SI. Den Namen vergibst du im Tab **Verbindung**, sonst gilt der Ordnername.

<p align="center"><img src="screenshots/synthesis_dark_de.png" width="800" alt="Synthese-Tab mit Reaktionsschema, Vorschrift und Mengen"></p>

**Dateien:** die Zeichnung aus dem eingebauten Editor oder eine CDXML. Daneben (gleicher Name, gleicher Ordner) optional SVG/PDF, .cdx und .emf aus ChemDraw.

### In vier Schritten zum Text

1. **Schema zeichnen.** Direkt im Tab mit ReShiki. Änderungen werden nach einer Sekunde gespeichert.
2. **Vorschrift schreiben.** Mit fett, kursiv, tief- und hochgestellt.
3. **Mengen prüfen.** **Aus dem Schema** füllt die Karte **Mengen**, du ergänzt die Werte. Das Ergebnis steht unter **Mengen im Text**.
4. **Exportieren.** Eigene Word-Datei über den Tab **Export**, oder mit dem SI-Abschnitt.

### Zeichnen

Über der Zeichenfläche stehen Rückgängig, **Prüfen**, **Aufräumen**, **Name → Struktur**, alles zeigen, Seitenleiste und ⋯ für Dateiaktionen. Alles arbeitet offline.

- Eine Taste ändert das angeklickte Atom (O, N, F …). F8 schaltet das Zeichnen nur mit der Tastatur ein.
- Kopieren und Einfügen geht mit ChemDraw, Word und SMILES.

Kann der Editor etwas nicht darstellen, sagt er das und überschreibt die Datei nicht. Ohne WebGL 2 bleibt die Zeichnung erhalten und lässt sich über ⋯ in ChemDraw bearbeiten. Frühere Stände liegen in `structures/.editor-backups/`, bei fremden Zeichnungen auch der letzte Originalstand als `…-original`.

### Schema aus ChemDraw

**In ChemDraw bearbeiten** (⋯ über der Zeichenfläche) öffnet die Schemadatei der Verbindung, Speichern übernimmt Elucida selbst. Eine vorhandene CDXML wählst du mit **Schema wählen …** (⋯ über der Vorschrift).

- **SVG/PDF:** das Bild wird unverändert übernommen. Ohne sie zeichnet Elucida das Schema aus der CDXML.
- **ChemDraw-Objekt:** In Word und PowerPoint ist das Schema ein ChemDraw-Objekt, das du per Doppelklick bearbeitest (Windows, mit ChemDraw). Liegt eine .cdx daneben, wird sie dafür genommen; sonst wandelt der Zeicheneditor die Datei um. Kann er nicht alles lesen, bleibt das Schema ein Bild.
- **.emf:** scharfe Vorschau dieses Objekts.

### Allgemeine Vorschrift verweisen

**GP** wählt eine allgemeine Vorschrift des Projekts und fügt „according to **GP A**“ ein. In der Gesamt-SI steht sie einmal vor der ersten Verbindung, die sie benutzt.

### Mengen rechnen und prüfen

- Mengen dürfen eine Einheit in der Zelle tragen („1.03 g“, „150 µL“, „800 mM“). n kannst du eintragen.
- **Bezugsstoff je Produktmolekül** ist meist 1. Entsteht aus zwei Molekülen eines (Dimer), trage 2 ein, sonst ist die Ausbeute nur halb so groß.
- **+ Zeile** legt eine Zeile an. Wähle sie aus für **Rolle**, **M / Formel**, Dichte und Konzentration.
- **Aus dem Schema** übernimmt Edukte (erstes = Bezug 1.0 eq.), Reagenzien am Pfeil, Lösungsmittel und Produkt, auch Werte einer ChemDraw-Reagenzientabelle.
- **In den Text** setzt die berechnete Klammer der gewählten Zeile an die Schreibmarke.
- Angaben wie „(1.03 g, 5.00 mmol, 1.0 eq.)“ oder „(99%)“ in der Vorschrift werden mit der Tabelle verglichen.

### Was in die SI kommt

In die SI kommt nur die **oberste Reaktion mit ihren Bedingungen**. Die ganze Zeichnung bleibt im Projekt. Word-Exporte schreiben dazu `<Name>_structures/` mit CDX/CDXML zum Öffnen in ChemDraw.

Der Tab **Verbindung** hat denselben Editor. Formel und Masse folgen der Zeichnung, solange du sie nicht von Hand geändert hast.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| Molmassen aus dem Schema | eine CDXML als Schema |
| Mengen prüfen | Reagenzientabelle und Mengen in Klammern im Text |
| bearbeitbares Objekt in Word und PowerPoint | eine CDXML, die der Zeicheneditor vollständig lesen kann, sonst eine .cdx daneben (Bearbeiten per Doppelklick nur unter Windows) |

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| „Keine Mengenangaben „(… mg, … mmol, … eq.)“ in der Vorschrift.“ | nichts zu vergleichen | Mengen in Klammern schreiben |
| „…: eq. passt nicht – …“ oder „…: Ausbeute passt nicht – …“ | Text und Rechnung weichen ab | Zahl oder Tabelle korrigieren |
| „…: Volumen ohne Konzentration oder Dichte – nicht prüfbar.“ | es fehlt eine Angabe | Konzentration oder Dichte ergänzen |
| „Molmasse nicht lesbar (Zahl oder Summenformel)“ | **M / Formel** ist unklar | Zahl oder Summenformel eintragen |

*Regeln der Mengenprüfung: [Wie Elucida rechnet](methods.de.md#synthese-tab).*

## NMR-Tab

Hier entstehen die NMR-Zeile, die Spektrenabbildungen und die Bildunterschriften für die SI. Du übernimmst Bilder und Text fertig aus MestReNova (MNova) oder wertest Bruker-Rohdaten selbst aus.

<p align="center"><img src="screenshots/nmr_dark_de.png" width="800" alt="NMR-Tab mit einem 1H-Spektrum, Struktur und der Karte Spektren"></p>

**Dateien:** SVG und EMF aus MNova, MNova-Dokumente (`.mnova`) und Bruker-Experimentordner. **Dateien** oder Ziehen ins Fenster fügt sie hinzu.

Jedes Spektrum steht oben als Eintrag. Oben rechts wechselst du zwischen **Abbildung** (so wie in der SI), **SI-Text** und, bei eigenen Spektren, **Auswertung**. Die Leiste unter dem Bild öffnet die Karten. Ein zweiter Klick auf den gewählten Eintrag zeigt Kern, Temperatur, Frequenz und Lösungsmittel.

### Zwei Wege

| | Fertig aus MNova | Aus Bruker-Rohdaten |
|---|---|---|
| Du gibst hinein | SVG, EMF oder `.mnova` | Experimentordner |
| Ausgewertet wird | in MNova | in Elucida |
| In der SI | ab dem Laden | erst nach Bestätigen und **In die SI** |

### Weg A: Bilder und Text aus MNova

1. Speichere jedes Spektrum in MNova als SVG (Datei → Speichern unter).
2. Zieh die Dateien ins Fenster. Der Kern kommt aus der Achsenbeschriftung („δ ¹H (ppm)“). Fehlt sie, trag ihn selbst ein.
3. Öffne **SI-Text** und dort **MNova-Text**. Füg den Multiplettbericht aus MNova ein („Multiplets → Copy“): alle Kerne in ein Feld, je Kern eine Zeile.
4. Ergänze unter **Zuordnung** die Signale. Schreibweise: *kursiv*, _{tief}, ^{hoch}.
5. Klick oben auf **Exportieren**.

Für ¹³C und andere Kerne baut **Zeile aus Peaklabels** die Zeile aus den beschrifteten Peaks des gewählten SVG. Ein mit Namen beschriftetes Lösungsmittelsignal („77.16 CDCl3“) fällt weg, unbeschriftete löschst du selbst. Das geht nur mit SVG.

EMF geht unverändert nach Word. Es hat keine Vorschau und keine eingesetzte Struktur.

### MNova-Dokumente

**Dateien** → **MNova-Dokument …** übernimmt eine `.mnova`-Datei. Sie bleibt unverändert.

- **Mit installiertem MNova** (Windows, macOS) wird jede Seite mit Spektrum ein Spektrum. Die NMR-Zeile kommt aus MNovas Berichten.
- **Ohne MNova** verarbeitet Elucida jedes lesbare 1D-Spektrum mit FID selbst, wie in Weg B.
- Steht schon Text im Feld, entscheidest du mit **Übernehmen** oder **Behalten**.
- Nach einer Änderung in MNova holt **Neu einlesen** (Karte **Spektren**) den neuen Stand. **In MNova öffnen** startet das Dokument.

Für ¹H braucht die Seite in MNova eine Multiplettanalyse, sonst ist sie nur Abbildung. Gibt es für einen anderen Kern Multipletts und Peaklabels, wählst du unter **SI-Zeile**.

### Weg B: Eigene Spektren aus Bruker-Rohdaten

1. **Laden.** Zieh ein Experiment, einen Datensatz oder einen Ordner mit mehreren Datensätzen ins Fenster. Elucida rechnet jedes 1D-Spektrum aus dem FID. Öffne **Auswertung**.
2. **Phase prüfen.** Stimmt sie nicht, nimm **Phase automatisch** oder **Von Hand**. Dann **Phase stimmt**.
3. **Referenz prüfen.** Elucida schlägt das Restsignal des Lösungsmittels vor. **Referenz stimmt** bestätigt, **Linie anklicken** wählt eine andere.
4. **Signale suchen.** Bei ¹H **Multipletts suchen**, bei anderen Kernen **Peaks suchen**.
5. **Skalieren (¹H).** Trag bei einem bekannten Signal die Zahl der H ein. Alle Integrale richten sich danach.
6. **Bestätigen.** Prüf Aufspaltung, J und Zuordnung und klick **Bestätigen und weiter**. Eine Peakliste bestätigst du mit **Peakliste stimmt**.
7. **In die SI.** Geh auf **Abbildung** und schalte in der Karte **Spektren** beim Spektrum **In die SI** ein.

In die SI kommen nur bestätigte Signale, und nur mit bestätigter Phase und Referenz. Je Kern steht ein eigenes Spektrum in der SI. Es ersetzt dort Zeile und Bild aus MNova.

Liegt zu einem MNova-Spektrum genau ein passendes Experiment vor, ordnet Elucida es zu. In der Karte des Spektrums wechselst du dann zwischen **MNova-Bild** und **Rohdaten**. Die Karte **Rohdaten** (unter **⋯**) listet alle Experimente.

### Signale von Hand bearbeiten

- **Multiplett aufziehen** (J): über alle Linien eines Signals ziehen. Bei Kernen außer ¹H ist das der Weg zu Multipletts.
- **Aufspaltung** und J kannst du selbst eintragen, Elucida passt das Muster an. **Muster** legt es grau über das Signal.
- Ist ein J nicht getrennt, wählst du **J so übernehmen** oder **Ohne dieses J**.
- **Peaks:** **In einem Bereich** (K) oder **Einzeln**.
- **Integral aufziehen** (I) legt ein zusätzliches Integral an.
- Ist die Struktur gezeichnet, klickst du ein H an und dann sein Signal.
- **Zeile kopieren** nimmt die fertige Zeile mit.

### Tasten in der Auswertung

| Taste | Wirkung |
|---|---|
| Z, Umschalt+Z | hinein- und herauszoomen |
| P | verschieben |
| F, H | ganzes Spektrum, Höhe einpassen |
| I, J, K | Integral, Multiplett, Peaks |
| L | Referenzlinie |
| Umschalt+P | Phase von Hand |
| +, − | Signale größer, kleiner |
| M | Bereich von Hand |
| C, Esc | Fadenkreuz, Werkzeug beenden |

Die Tasten wirken ohne Klick, sobald die Maus über der Ansicht steht und du nicht in einem Feld tippst.

### Verarbeitung ändern

- **Basislinie:** Voreingestellt ist **Automatisch, breite Signale bleiben** (¹H, ¹³C) bzw. **Automatisch, Breites bleibt** (andere Kerne).
- **Fenster und Punkte** erscheint, wenn die Messung in TopSpin nie verarbeitet wurde. Du änderst dort **Fenster (LB)** und **Punkte (SI)**; **Zurück zur Vorgabe** setzt beide zurück.
- **Stellen von δ** (0 bis 3) gilt je Spektrum für Zeile, Tabelle und Abbildung.

### Abbildung anpassen

- **Struktur:** Sie wird automatisch an eine freie Stelle gesetzt. Du kannst sie ziehen und mit dem Mausrad vergrößern; die Größe gilt für alle Spektren.
- **Nummer darunter** und **Messangaben** schalten Verbindungsnummer und Kern, Frequenz, Lösungsmittel darunter.
- **Achsen:** **Bereich** in ppm.
- **Darstellung** (eigene Spektren): Farben, Schrift, **Höhe**, **Nachkommastellen** der Zahlen über dem Spektrum. **Für alle Spektren übernehmen** überträgt das Aussehen.
- **Marken:** **Marken setzen** kennzeichnet Verunreinigungen; die **Bedeutung** steht in der Bildunterschrift.
- **⋯** → **Größe** ändert die Abbildung in cm.

**Ausschnitte** (eigene Spektren): **Ausschnitte vorschlagen** vergrößert enge bestätigte Multipletts. **Im Spektrum aufziehen** legt einen eigenen an. Dabei fügt Umschalt+Ziehen einen weiteren Bereich an, X und Ziehen im Ausschnitt schneidet einen Teil heraus. Ausschnitte verschiebst du mit der Maus und änderst dort ihre Größe; Entf löscht.

Zoomen ändert die Abbildung der SI nie.

### 2D-Spektren

2D-Bilder aus MNova lädst du wie 1D. Eigene 2D-Spektren wertest du unter **Auswertung** aus:

1. **Kreuzsignale suchen** oder einzeln anklicken (Rechtsklick entfernt).
2. **Kreuzsignale stimmen** übernimmt sie in die Abbildung.
3. **Ausschnitt nehmen** legt den gezeigten Bereich für die SI fest.

Die Achsen gelten erst als referenziert, wenn ein eigenes ¹H- bzw. ¹³C-Spektrum desselben Magneten eine bestätigte Referenz hat. Sonst wählst du ausdrücklich **Achsen trotzdem so verwenden**.

### Referenz bei ¹⁹F, ³¹P und anderen Kernen

- Ist das ¹H derselben Probe bestätigt, nimm **Über das ¹H-Spektrum**.
- Sonst klick eine bekannte Linie an oder bestätige die nominelle Achse.
- Bei ¹⁵N wählst du zuerst die Skala (MeNO₂ oder flüssiges NH₃).

### Spektren vergleichen

**⋯** → **Vergleich**: **Einzeln**, **Überlagert** oder **Gestapelt**. Das geht nur mit eigenen 1D-Spektren desselben Kerns und Lösungsmittels. Schalte die Spektren ein, die ins Bild sollen, und stell bei Bedarf **Versatz** und Beschriftung ein.

Die Wahl wird gespeichert. Der Vergleich kommt in Export und SI, wenn bei jeder Spur Phase und Referenz bestätigt sind.

### Rechnungen: qNMR, Evans-Methode, DOSY

Die Seite **Rechnungen** steht neben „Auswertung“ und „Abbildung“. Sie braucht kein Spektrum: „+ Dateien“ → „Rechnung ohne Spektrum“. Links stehen Ergebnis und Rechenweg, rechts die Angaben. Fehlt etwas, nennt die Seite es; nichts ist vorbelegt, was das Ergebnis ändert. Die Tabelle **Eingaben, Korrekturen und Annahmen** zeigt zu jeder Zahl, woher sie kommt, und zu jeder Korrektur, ob sie angewendet ist. Dieselbe Tabelle steht in Excel und CSV; in die SI kommt sie mit **Eingaben-Tabelle in die SI** in der Karte der Rechnung (Vorgabe aus). Änderst du einen gelesenen Wert, gilt er als „eingetragen“.

**qNMR.** Unter „Integrale“ ein eigenes Spektrum oder „eingetippt“ wählen. „+ Signal“ bietet die ausgewerteten Signale an. Unter „Standard“ Einwaage, Molmasse, Reinheit und Kernzahl eintragen. Wiederholzeit und längstes T₁ prüfen, ob die Kerne vollständig relaxieren konnten (mindestens 5 · T₁ bei 90°). Unsicherheiten gehen nur ein, wenn du sie einträgst. Der Methodentext nennt auch die Verarbeitung des Spektrums (Fenster, Phase, Basislinie).

**Evans-Methode.** Auf das Fadenkreuz klicken, dann im Spektrum auf das Signal der paramagnetischen Lösung und auf das des reinen Lösungsmittels. Messfrequenz und Temperatur kommen aus dem Spektrum; prüfe die Temperatur. Supraleitende Magnete haben das Feld längs zum Röhrchen (χ = 3Δν/(4π·ν₀·c)), Elektromagnete quer (χ = −3Δν/(2π·ν₀·c)). Das gilt für koaxiale Röhrchen. Die diamagnetische Korrektur trägst du als Betrag ein (Pascal-Konstanten oder gemessener Ligand) oder lässt sie grob als −M/2 · 10⁻⁶ cm³ mol⁻¹ schätzen; die Herkunft steht im Methodentext.

**DOSY.** Tabelle aus Gradient und Intensitäten einfügen oder „Pseudo-2D-Messung“ wählen (TopSpin-Ordner mit `ser` und `difflist`). Gelesen werden stegp1s, ledgp2s, stebpgp1s, stebpgp1s19 und ledbpgp2s; andere Pulsfolgen (z. B. Oneshot, Doppel-STE) lehnt Elucida ab, weil ihre Formel anders ist. Die Pause τ zwischen den Pulsen eines Paars trägst du selbst ein, der Hinweis nennt D16. Bereiche im Spektrum aufziehen oder vorschlagen lassen. Der Fehler ist das 95-%-Intervall des Fits, die Eichung des Gradienten ist nicht enthalten, Konvektion wird nicht geprüft. Für den Radius gib Viskosität, Temperatur und am besten die Quelle der Viskosität an; er gilt für eine Kugel, die viel größer ist als die Lösungsmittelmoleküle.

### Vorhersage ansehen

**⋯** → **Vorhersage** → **Vorhersage zeigen** legt berechnete ¹H- oder ¹³C-Lagen unter das Spektrum. Dafür muss die Struktur der Verbindung gezeichnet sein. Die Vorhersage steht nur am Bildschirm, nie in Export oder SI.

### SI-Text prüfen

- **NMR-Zeilen**, **Bildunterschriften** und **Methodentext** kannst du kopieren.
- **Nachkommastellen in der SI** rundet andere Kerne als ¹H aus MNova-Text oder Peakliste auf eine Stelle (oder **Wie in der Quelle**).
- **Verunreinigungen** (**Mit Tabelle vergleichen**) nennt Signale, die zu Lösungsmitteln oder häufigen Verunreinigungen passen. Nichts wird geändert.
- Oben im Tab steht die Kernzahl deiner Zeilen gegen die Summenformel. Auch das ist nur ein Hinweis.
- **Temperatur:** Nennt die Datei keine, steht 298 K da mit dem Hinweis „angenommen, bitte prüfen“. Stimmt der Wert, klicke auf **298 K bestätigen**. Sonst trage die richtige Temperatur ein.

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| „Signal δ … außerhalb des Bildbereichs“ | die Achse zeigt ein Signal der Zeile nicht | **Bereich** ändern oder in MNova neu exportieren |
| „Bitte noch einmal prüfen, geändert wurde: …“ | nach dem Bestätigen wurde etwas geändert, z. B. Phase oder Referenz | ansehen und neu bestätigen |
| „Phase noch bestätigen“, „Referenz noch bestätigen“ | das eigene Spektrum ist nicht freigegeben | in **Auswertung** bestätigen |
| „Kein … in der Formel“, „Zu viele H“ | Zeile und Summenformel passen nicht | Zeile und Formel prüfen |
| Referenzvorschlag liegt in einem Signal der Verbindung | die Achse ist verschoben | **Linie anklicken** |

### Export

**Exportieren** schreibt die Word-Datei mit allen Spektren (zwei je Seite), die NMR-Zeile und den Methodentext als Textdateien und die eigenen Abbildungen. Nicht freigegebene eigene Abbildungen nennt die Exportmeldung.

Die Bildunterschrift sieht so aus: „Figure Sn: ¹H NMR (500 MHz, CDCl₃, 298 K) of **Name**.“

*Basislinie, Vorschlagsschwellen, Verunreinigungsabgleich und Leseregeln: [Wie Elucida rechnet](methods.de.md#nmr-tab).*

## IR + EA-Tab

Aus IR- und Raman-Spektren und den Werten der Elementaranalyse entstehen die SI-Zeilen und die Spektrenabbildung.

<p align="center"><img src="screenshots/irms_dark_de.png" width="800" alt="IR + EA-Tab mit IR- und Raman-Spektrum und der Karte Banden"></p>

**Dateien:** Bruker-OPUS (`*.0`), OPUS-PDF, JCAMP-DX, Textdateien mit zwei Spalten, andere PDF und Bilder.

### In vier Schritten zur IR-Zeile

1. **Spektrum laden.** Zieh die OPUS-Datei und, falls vorhanden, den OPUS-PDF-Ausdruck ins Fenster.
2. **Banden prüfen.** Entferne in der Karte **Banden** die Häkchen bei Banden, die nicht in die Liste sollen.
3. **Stärke angeben**, falls gewünscht: **Stärke angeben (w, m, s)**.
4. **Zeile kopieren.** Sie behält Fettdruck, Hoch- und Tiefstellung beim Einfügen in Word.

Oben rechts zeigen kleine Kacheln das Ergebnis der EA und die Zahl zugeordneter Banden.

Die Zeile sieht so aus: **IR** [cm⁻¹]: ṽ = 2961, 2866, …

Mit OPUS-PDF sind die Werte genau die Peakliste aus OPUS. Mit der Datei allein sucht Elucida die Banden selbst; **Peakschwelle** stellt die Empfindlichkeit ein. Enthält die Datei mehrere Spektren oder nennt sie die Größe nicht, wählst du das in der Karte des Spektrums.

Ein anderes PDF oder ein Bild liefert nur eine Liste von Zahlen. Nichts ist vorgewählt: Vergleich die Zeilen und kreuz an, was in die IR-Zeile soll.

### Banden und Bild anpassen

- **Banden** → **Mehr**: **Ganzes Spektrum auswerten** aus, um den **Bereich** selbst zu wählen.
- **Schwelle als Linie**: Klicks ins Bild setzen Punkte, Rechtsklick entfernt den nächsten.
- Karte des Spektrums (Klick auf **IR**): **Basislinie abziehen** wirkt nur auf Bild und Peaksuche, nie auf die Datei.
- **Wellenzahlen im Bild** beschriftet die Banden.
- Die Karte **Struktur** in der Leiste setzt die Verbindung ins Bild. Sie erscheint, wenn nur IR gezeigt wird und eine Struktur vorliegt.

### Raman

Lade das Spektrum als Textdatei (Raman-Verschiebung in cm⁻¹ und Intensität). Trag beim Eintrag **Raman** die **Anregung** ein. Mit **Im Bild zeigen** an den Einträgen wählst du IR, Raman oder beide übereinander.

Die Zeile lautet zum Beispiel **Raman** (λexc = 785 nm): ṽ = 2217, 1608, … cm⁻¹. Binärformate der Geräte liest Elucida nicht.

**Leerwert:** Karte „Raman“ → „Leerwert laden“. Der Leerwert erscheint grau im Bild und wird erst mit „Abziehen“ abgezogen: Probe minus Faktor mal Leerwert. Faktor 1 gilt nur bei gleicher Leistung, Messzeit und Lage. „Aus einem Bereich“ bestimmt ihn dort, wo nur der Leerwert eine Bande hat (kleinste Quadrate mit gerader Untergrundlinie). Bei verschiedener Anregung wird nicht abgezogen; bei verschiedenen Messpunkten erst, wenn du **Leerwert interpolieren** einschaltest. Negative Werte bleiben stehen. Die Karte zeigt, was gerade im Bild steht: Formel, Faktor und seine Herkunft, Anregung, Messpunkte und was nicht angewendet ist. Ein Stern an einer Bande heißt: dort hat auch der Leerwert ein Maximum (Abstand höchstens ein Zehntel seiner Halbwertsbreite, mindestens 4 cm⁻¹). Die Datei `…_Raman_blank.csv` enthält Probe, Leerwert und Differenz.

### Mit einer Rechnung vergleichen

1. Füg über **Dateien** die ORCA- oder Gaussian-Ausgabe einer Frequenzrechnung hinzu.
2. Stell beim Eintrag **Rechnung** die **Skalierung** ein. Vorgabe ist 1.000; den passenden Faktor kennst nur du.
3. Öffne **IR-Rechnung**. **Eindeutige Banden zuordnen** nutzt die **Toleranz**.
4. Den Rest ordnest du unter **Von Hand** mit **Mode zuordnen** zu; **Zuordnung lösen** entfernt das.
5. **In die SI** fügt die Tabelle der zugeordneten Banden in die Word-Datei.

### Elementaranalyse

1. Öffne die Karte **EA**. Die Formel kommt aus der Verbindung.
2. Trag bei Bedarf das **Solvat** ein, z. B. `0.5 CH2Cl2`. Unter dem Feld steht, wie die Angabe gelesen wurde.
3. Trag die gefundenen Werte ein, nur für gemessene Elemente.
4. Kopier die Zeile unter **EA-Zeile**.

Jedes Solvat hat seinen eigenen Faktor: „0.5 CH2Cl2 H2O“ ist ein halbes CH₂Cl₂ und ein ganzes H₂O. Trenn mehrere am besten mit Komma.

- **Aus Bericht …** liest Zahlen aus einem PDF, einem Bild oder einer Textdatei des Geräts (Zeilen wie `C [%]: …`): ankreuzen, dann **Als „gefunden“** oder **Als 2. Messung**. Zu Zahlen eines Schwefeldetektors (`S/IR`, `S/TCD`) wählst du das Element selbst.
- **Zweite Messung eintragen** für eine Doppelbestimmung. Die Zeile nennt beide Sätze und das Mittel.
- Ohne EA füllst du **Ohne EA, weil** aus (englisch). Die EA ist immer optional.

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| „Abweichung > 0.4 %“ | gefunden und berechnet liegen auseinander | Solvat und Werte prüfen |
| Hinweis, die Basislinie sei in OPUS korrigiert worden | die Datei enthält das Rohspektrum | **Basislinie abziehen** einschalten |
| „Schwellenlinie wirkt nicht“ | mit OPUS-PDF gelten dessen Werte | ohne PDF auswerten |
| „Imaginäre Frequenzen der Rechnung“ | sie werden nicht gezeichnet | Rechnung prüfen |

### Export

**Exportieren** schreibt die Spektrenabbildung, die Tabellen und `…_SI.txt` mit allen Zeilen.

*Intensitätsklassen, Leseregeln für PDF, Zuordnung und EA: [Wie Elucida rechnet](methods.de.md#ir--ea-tab).*

## HRMS-Tab

Aus dem Bericht der Massenabteilung oder den Rohdaten entstehen die HR-MS-Zeile für die SI und, mit Rohdaten, eine Abbildung mit Isotopenmuster.

<p align="center"><img src="screenshots/hrms_dark_de.png" width="800" alt="HRMS-Tab mit gemessenem und berechnetem Isotopenmuster und der Karte Gefunden"></p>

**Dateien:** Word-Bericht (`.docx`), PDF oder Scan, Bruker-Messordner (`.d`) und mzML 1.1 (Linienspektren).

### In vier Schritten zur HR-MS-Zeile

1. **Laden.** Zieh Bericht und/oder Messordner ins Fenster.
2. **Ion wählen.** Prüf in der Karte **Ion** die Vorwahl, z. B. [M+H]⁺.
3. **Gefunden wählen.** In der Karte **Gefunden** stehen die Werte mit ihrer Abweichung in ppm.
4. **Zeile kopieren.**

Oben rechts stehen der gewählte Wert und die Abweichung. Unter **Ergebnisse** findest du die Prüftabelle.

Die Zeile sieht so aus: **HR-MS-ESI(+)** calc. C₁₈H₁₉N₂O⁺ [M+H]⁺ 279.1492; found 279.1496.

Die Formel kommt aus der Verbindung. Ist noch keine festgelegt, übernimmt **Verbindung daraus übernehmen** (Karte des Berichts) Name, Formel und Molmasse. Die Zeichnung ist dann nur ein Ersatz; für Abbildungen nimm deine eigene CDXML.

### Ion und Salze

Neben den üblichen Ionen ([M+Na]⁺, [M]⁺, [M−H]⁻ …) gibt es **Eigenes Ion …**: **Zusammensetzung** wie `M+Na+MeOH` oder `2M+H`, dazu die **Ladung**.

Ist die Verbindung ein Salz, wählt **Ion des Salzes** den gemessenen Teil. Molmasse und EA gelten weiter für das ganze Salz.

**Ionisierung:** „Laut Datei“ nimmt, was Bericht oder Rohdaten nennen. Nennen sie nichts, steht **HR-MS(+)** in der Zeile, bis du die Ionisierung wählst.

### Mit Rohdaten arbeiten

- Die Abbildung zeigt das gemittelte Spektrum, darunter gespiegelt das berechnete Isotopenmuster (**Berechnetes darunter zeigen**).
- Ein Klick auf einen Peak übernimmt ihn als Wert.
- Karte **LC-Peak**: Im Chromatogramm mit der Maus ziehen wählt einen anderen Zeitbereich. **Bereich automatisch wählen** setzt ihn zurück.
- In der Karte der Rohdaten wählst du einzelne **Scans**, z. B. `12-40, 55`.

Vom Messordner kopiert Elucida nur `analysis.baf` und `analysis.sqlite`. Bruker-Software brauchst du nicht.

### PDF, Scan oder Wert von Hand

- Ein Bruker „Compound Spectrum SmartFormula Report“ wird automatisch gelesen.
- Bei anderen PDF, Scans und Bildern erscheinen Kandidaten. Erst ein Klick übernimmt einen Wert.
- **Abbildung** in der Karte des Berichts zeigt ein eingebettetes Bild aus dem PDF statt eines eigenen Spektrums.
- **Anderer Wert** nimmt eine Zahl von Hand; sie wird als „Manuell“ gekennzeichnet.

### Fremdpeaks erkennen

Die Karte **Fremdpeaks** markiert Peaks, die zu bekannten Verunreinigungen, Reagenzien der Synthese oder Bruchstücken passen. Das ist nur ein Hinweis und erscheint nie im Export. Eigene Einträge legst du unter **⋯** → **Eigene Fremdpeaks** an.

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| „Abweichung über 5 ppm“ | außerhalb der Grenze für hohe Auflösung | Ion, Formel und Wert prüfen |
| „kein gemessenes m/z innerhalb 20 ppm“ | der Bericht passt nicht zum Ion | anderes **Ion** wählen |
| „Formel im Bericht … passt nicht zur Verbindung“ | falscher Bericht oder falsche Formel | beides prüfen |
| „Ion in den Rohdaten nicht gefunden“ | nichts innerhalb ± 10 ppm | Formel und Ion prüfen |
| „Nur … Spektren im LC-Peak“ | das Mittel ist unsicher | LC-Bereich prüfen |

### Export

**Exportieren** schreibt die Abbildung (PDF, SVG, PNG), `…_sticks.csv` (gemessen und berechnet), `…_check.csv` (Prüftabelle) und `…_SI.txt`. Ein Bild aus dem PDF wird als PNG gespeichert.

*Mittelung, Kandidatenregeln und 5-ppm-Prüfung: [Wie Elucida rechnet](methods.de.md#hrms-tab).*

## HPLC + TGA-Tab

Aus Chromatogrammen (HPLC, GC), TGA- und DSC-Messungen entstehen Abbildung, Ergebnistabelle und Methodentext. Peaks, Grenzen und Bezug wählst immer du.

<p align="center"><img src="screenshots/hplc_dark_de.png" width="800" alt="HPLC + TGA-Tab mit zwei überlagerten Chromatogrammen und der Karte Integration"></p>

**Dateien:** Textexporte von LabSolutions, ChemStation, Chromeleon und Empower (Chromatogramme) sowie von NETZSCH, TA Instruments, Mettler-Toledo (TGA, DSC) und PerkinElmer (TGA). Peaktabellen auch aus PDF, Bildern und dem „Area Percent Report“ der ChemStation (`*_Report.TXT`). Enthält er mehrere Signale, wählst du oben unter **Signal** eines aus; beim Wechsel beginnt die Auswahl der Zeilen neu.

Jede Messung ist ein Eintrag oben, das Bild zeigt den gewählten.

### In vier Schritten zu den Flächen-%

1. **Messung laden.** Zieh den Textexport ins Fenster.
2. **Peaks festlegen.** Klick in der Karte **Integration** auf **Im Bild aufziehen** und zieh von der linken zur rechten Grenze. Oder **Grenzen eintippen**.
3. **Basislinie wählen:** **je Peak**, **gemeinsam, mit Lot**, **durch Punkte** oder **keine**.
4. **Ergebnisse ansehen.** Die Flächen stehen in der Karte und unter **Ergebnisse**.

Flächen-% sind Anteile an den gewählten Peaks, keine Massen-%.

### ee und dr

Öffne die Karte **ee und dr** und wähl **Erster Peak** und **Zweiter Peak** selbst. Für dr wählst du die **Empfindlichkeit**: **gleich angenommen** oder **Faktor eingeben**.

### Messungen überlagern

Karte **Überlagern**: Hol weitere Messungen derselben Art ins selbe Bild, z. B. das Racemat über der Probe. Die gewählte Messung steht unten.

- **gestapelt** mit **Versatz** oder **übereinander**.
- Flächen, ee und dr bleiben die der einzelnen Messung.
- **Normieren** ändert nur das Bild und steht im Methodentext.
- Die dazugeholte Messung bekommt in SI und Export keine eigene Abbildung.

### TGA: Massenverlust

1. Zieh in der Karte **Stufen** jede Stufe im Bild auf.
2. Wähl die **Bezugsmasse**: **an der unteren Grenze** oder **am Anfang der Kurve**.
3. Mit einem **Solvat** (`0.5 CH2Cl2`) steht der berechnete Gehalt daneben.

### DSC: Enthalpie und Onset

1. Gib unter **Exotherm zeigt** die Richtung an.
2. Zieh in der Karte **Peaks** den Peak auf.
3. Für den **Onset** ziehst du zusätzlich ein Stück Basislinie davor auf.

ΔH in kJ mol⁻¹ braucht die Molmasse der Verbindung. Enthält die Datei mehrere Läufe, wähl in der Karte der Messung den **Abschnitt**.

### Werte aus Berichten

Lade ein PDF oder Bild. Die erkannten Zeilen erscheinen mit Bildausschnitt. Übernommen wird nur, was du ankreuzt.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| Flächen-% | Grenzen und eine Basislinie |
| ee | zwei selbst gewählte Peaks |
| dr | zwei Peaks und die Empfindlichkeit |
| Solvatgehalt (TGA) | Stufe, Bezugsmasse, Summenformel und Solvat |
| Δh (DSC) | Peakbereich und Richtung von Exotherm |
| ΔH in kJ mol⁻¹ | dazu die Molmasse |

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| „Peaks … sind nicht getrennt“ | sie berühren sich über der Basislinie, die Flächen sind genähert | Grenzen und Basislinie prüfen |
| „Das Signal liegt teils unter der Basislinie“ | die Basislinie passt schlecht | Grenzen oder Basislinie ändern |
| „Maximum an der Grenze“ | der Peak ist abgeschnitten | Grenze weiter ziehen |
| „Die Temperatur steigt nicht durchgehend“ | TGA/DSC enthält mehr als einen Heizlauf | einen **Abschnitt** wählen |
| „Keine Anfangsflanke gefunden“ | kein Onset bestimmbar | Basislinienbereich prüfen |

### Export

**Exportieren** schreibt die Abbildungen, die Tabellen und den Methodentext.

*Integration, ee, dr, TGA und DSC: [Wie Elucida rechnet](methods.de.md#hplc--tga-tab).*

## UV-Vis-(ε)-Tab

Aus einer Verdünnungsreihe entstehen molare Absorptionskoeffizienten ε mit Standardfehler und 95-%-Konfidenzintervall. Dazu gibt es eine Abbildung mit Spektren, λ/ε-Labels, Regressionen, Struktur und Küvettenfoto.

<p align="center"><img src="screenshots/eps_dark_de.png" width="800" alt="UV-Vis-(ε)-Tab"></p>

**Dateien:** Cary-Exporte (CSV/TXT), die gerätenahen **.DSW/.BSW**-Dateien und Eclipse-CSV. Mehrere Dateien, z. B. eine je Konzentration, werden zu einem Datensatz zusammengeführt.

### Von der Verdünnungsreihe zu ε

1. **Daten öffnen.** Zieh die Dateien ins Fenster oder klick oben auf **Dateien**.
2. **Konzentrationen prüfen.** Elucida liest sie aus den Probennamen, z. B. `ABC-1-0p5mgml_THF` → Serie `ABC-1`, 0.5 mg/mL. Unter **Messungen** kannst du sie ändern.
3. **Molmasse angeben** (nur bei mg/mL). Sie kommt aus einer CDXML-Struktur, sonst trägst du sie über **Ändern …** ein.
4. **Schichtdicke** und den Grenzwert **A ≤** prüfen.
5. **Banden ansehen.** Sie werden automatisch gefunden. In der Karte **Banden** entscheidet der Schalter rechts, was im Bild erscheint.
6. **Exportieren** mit Strg+E.

### Konzentrationen eintragen

Fehlen die Angaben im Namen (`c0` … `c4`) oder ist die Zahl unklar (`05mgml`), öffnet sich **Messungen** zum Eintragen.

- Wähle die **Einheit** selbst (mM, µM, mg mL⁻¹, M). Nichts ist vorbelegt.
- **Als Verdünnungsreihe ausfüllen**: Gib **Erste Konzentration** und **Jeweils verdünnt um** ein und klick **Ausfüllen**. Die Werte werden von oben nach unten gesetzt: Start, Start/Faktor, … Oben steht meist die Stammlösung.
- Proben ohne Wert, z. B. eine Blindprobe, werden ignoriert.
- Mehrere Verbindungen in einer Datei trennst du unter **⋯** → **Proben und Serien** in der Spalte **Serie**.

Alle Proben einer Serie brauchen dieselbe Einheit. Verschiedene Serien dürfen verschiedene haben.

### Messungen weglassen und einfärben

Unter **Messungen** wählst du jede Konzentration einzeln ab. Sie zählt dann nirgends mehr, die Datei bleibt unverändert. Das Farbfeld gibt der Kurve eine eigene Farbe, **Farben zurücksetzen** nimmt alle zurück. **Konzentrationen farbig** und **Legende** sind eigene Schalter in der Karte **Kurven**.

### Banden und Fit anpassen

- **Bande ergänzen** nimmt eigene Wellenlängen an, z. B. Schultern. Ein Doppelklick ins Spektrum setzt oder entfernt eine Bande.
- **Schultern suchen** ergänzt Schultern automatisch.
- Das Feld **A ≤** an einer Bande setzt einen eigenen Grenzwert, z. B. um einen Punkt knapp über A = 1 mitzunehmen.
- Unter **Fit, alle Banden** stehen **min. Punkte** und **min. R² fürs Bild**.
- Die Karte **Basislinie** legt fest, was vor dem Fit abgezogen wird.
- **Lage der Banden:** Elucida sucht Banden auf einer leicht geglätteten Kurve, damit Rauschen keine Banden vortäuscht. λ und ε nimmt es am Maximum der gemessenen Kurve, höchstens 4 nm daneben. Hebt sich dieses nicht vom Rauschen ab, bleibt die Stelle der geglätteten Kurve, und der Methodentext sagt es.
- **Neu bestimmen:** Verbindungen aus älteren Versionen behalten ihre Werte. Würde sich etwas ändern, steht unter dem Bild ein Hinweis mit alten und neuen Werten. Der Link übernimmt die neuen.

### Struktur, Küvettenfoto und Farbe

- **Struktur:** CDXML, SVG, PDF oder Bild. Aus CDXML wird die Molmasse berechnet, die Summenformel dient zur Kontrolle.
- **Wie in ChemDraw:** Speichere die Struktur zusätzlich als SVG, PDF oder PNG mit gleichem Namen neben die CDXML (z. B. `6g.cdxml` + `6g.svg`). Sonst zeichnet Elucida sie neu, was abweichen kann.
- **Küvettenfoto:** HEIC, JPG, PNG und weitere, in der Karte **Im Bild**. Der Hintergrund wird entfernt. Für die KI-Freistellung lädt die App einmalig ein Modell (~180 MB).
- **Farbe berechnen:** zeigt die aus dem Spektrum vorhergesagte Farbe zum Vergleich mit dem Foto. Sie steht nicht im Bild.

### Bild anordnen

- Inset, Struktur, Küvette und jedes λ/ε-Label ziehst du mit der Maus.
- Das Mausrad über Inset oder Bild ändert die Größe.
- Fährst du über die Spektren, erscheinen λ und A des nächsten Messpunkts.
- **⋯** → **Zurücksetzen** → **Layout zurücksetzen** stellt die automatische Anordnung wieder her.
- **Darstellung zurücksetzen** setzt nur das Aussehen auf Standard. Daten, Auswertung und jede Zahl bleiben. Rückgängig holt alles zurück.

Text und Sichtbarkeit einzelner Labels änderst du unter **Texte**. Dort ausgeblendete Labels bleiben in Tabelle und SI, im Unterschied zu abgewählten Banden.

### Was Elucida automatisch macht

- Basislinie im Fenster, in dem die konzentrierteste Probe am wenigsten absorbiert
- Fit nur mit Punkten bis A = 1.0
- Bandensuche im gezeigten λ-Bereich
- Platzierung der Labels ohne Überlappung
- ε ganzzahlig, gleich in Tabelle, Bild, SI und Excel

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| Molmasse rot, Ergebnis als *a* | ohne Molmasse kein ε aus mg/mL | Molmasse eintragen |
| weniger als 4 Fitpunkte | der Fit ist schwach abgesichert | mehr Konzentrationen messen |
| kein ε | weniger als 3 Punkte | Grenzwert oder Messreihe prüfen |
| signifikanter Achsenabschnitt | die Gerade verfehlt den Nullpunkt | Basislinie und Reihe prüfen |
| R² rot, Bande fehlt im Bild | R² unter der Schwelle | 95-%-Intervall im Excel-Report prüfen |

### Export

**Exportieren** (Strg+E oder Tab **Export**) schreibt die gewählten Formate (PDF, SVG, PNG). Für alle Serien kommen `<Serie>_results.csv` und der Excel-Report `<Serie>_report.xlsx` in die Verbindung.

Formeln, Regeln und der Aufbau des Excel-Reports: [Wie Elucida rechnet](methods.de.md#uv-vis-ε-tab)

## TD-DFT-Tab

Hier vergleichst du gemessene Spektren **einer** Verbindung mit ihrer Rechnung. Mehrere Messungen sind erlaubt, z. B. in anderen Lösungsmitteln. Verschiedene Verbindungen vergleichst du im Projekt (Projektseite → **Vergleich**).

<p align="center"><img src="screenshots/tddft_dark_de.png" width="800" alt="TD-DFT-Tab"></p>

**Dateien:** Messungen (CSV/TXT/DSW/BSW), TD-DFT-Ausgaben von ORCA (4–7.0, aus 7.0 bisher nur Singuletts geprüft) oder Gaussian und ORCA-ESD(ABS)-Spektren (`.spectrum`).

### Messung und Rechnung vergleichen

1. Klick oben auf **Dateien** oder zieh die Dateien ins Fenster. Die Art erkennt Elucida an der Datei.
2. Wähle in der Karte **Skala** zwischen **Normiert**, **ε** und **Absorbanz**.
3. Klick die Rechnung an und stell **Breite (FWHM)** und **Verschiebung** ein. Du kannst die Kurve auch im Bild ziehen.
4. Unter **Übergänge** schaltest du **Als Striche zeigen** ein.
5. Exportiere mit Strg+E.

Unter der Abbildung stehen Rechenniveau, Bandenbreite und Verschiebung jeder gezeigten Rechnung. Ob mit oder ohne Spin-Bahn-Kopplung, steht dabei, wenn die Ausgabe beides enthält oder die Kopplung enthalten ist. Der Methodentext nennt zusätzlich die Formel der Verbreiterung. Die Methode des Spektrums (STEOM-CCSD, ADC(2), ROCIS …) kommt aus der Ausgabe. Namen schon vorhandener Einträge bleiben, wie sie sind.

### Spektren aus anderen Tabs holen

**Aus Tabs** übernimmt ε-Serien (verknüpft, Messung wählbar), TD-DFT-Rechnungen aus dem DFT-Tab und über **SEC …** Spektren aus dem SEC-Tab.

- **Serie** (alle Spektren oder nur Anfang und Ende): ein gemeinsamer Normierungsfaktor, Intensitätsverhältnisse bleiben erhalten.
- **Einzelne Spektren**: jedes wird für sich normiert, für Formvergleiche.

SEC-Spektren werden nie als ε gezeigt. ESD-Spektren gibt es nur normiert.

### Normierung und ε

Bei **Normiert** setzt du das Feld **Bande = 1**. Ist die berechnete Bande verschoben, gib einer Kurve mit **Eigene Bande** einen eigenen Bereich. Ohne Messung wird eine Rechnung ohne Signal in diesem Bereich auf ihre stärkste Bande normiert; neben einer Messung wird sie ausgelassen. Der Hinweis unter der Abbildung sagt, was passiert ist. Für **ε** braucht jede Messung Konzentration (bei mg/mL auch Molmasse) und Schichtdicke. **Absorbanz** zeigt Messungen und SEC wie gemessen, ohne TD-DFT.

### Kurven stapeln und gestalten

- Pro Kurve: Name, Farbe, **Linienart**, **Linienbreite**, **Faktor** und **Versatz**.
- Die Reihenfolge (auch in der Legende) änderst du durch Ziehen der Chips.
- Wähle unter **Kurven** **Gestapelt**. **Auf gleicher Höhe wie davor** hält z. B. eine Rechnung auf der Ebene ihrer Messung.
- Dazu gibt es **Abstand**, **Nulllinien** und **Namen an den Kurven** statt Legende.
- Die y-Achse zeigt beim Stapeln standardmäßig keine Zahlen.
- Die **Struktur** hat eine einstellbare Größe. Die Legende kannst du ziehen.

### Rechnungen kombinieren

**Kombinieren mit …** führt zwei Rechnungen zusammen, z. B. Konformere. Unter **Gewichte** ist 1 die Summe, z. B. `0.7/0.3` mischt. Beide sollten auf demselben Theorieniveau sein.

Bei ORCA-Rechnungen mit Spin-Bahn-Kopplung wählst du je Rechnung mit oder ohne SOC. **Tripletts markieren** zeigt Triplettzustände als gestrichelte Marken.

### Tabelle der Anregungen

Die Seite **Anregungen** neben der Abbildung listet Zustand, E, λ, f und die Hauptanteile aller sichtbaren Rechnungen. Unter **Auswahl** stellst du Schwellen ein, mit **In die SI** kommt die Tabelle ins Word-Dokument.

### Übergangsorbitale (NTO)

1. Berechne die NTOs, in ORCA mit `%tddft DoNTO true end`. Wandle `name.sN.nto` mit orca_2mkl (`-molden`) um.
2. Wähle auf der Seite **NTO** den **Zustand**.
3. Lade **Molden …** oder **Cubes …** (zwei Cubes eines Paars).
4. Zieh im Bild, um Loch und Teilchen gemeinsam zu drehen. **Startansicht zeigen** stellt die automatische Ansicht wieder her, auch in NBO, ACID, 3D-NICS und der EPR-Rechnung.

### Export

Neben der Abbildung entstehen `…_data.csv` (Kurven) und `…_transitions.csv` (Übergänge). NTO-Bilder heißen z. B. `…_NTO_S1`.

Verbreiterung, Gewichte und Konventionen: [Wie Elucida rechnet](methods.de.md#td-dft-tab)

## UV-Vis-Kinetik-Tab

Wie ändern sich die Spektren einer Lösung mit der Zeit oder mit zugegebenem Reagenz? Der Tab zeigt Zeitreihen und Titrationen und wertet Zerfälle, Aktivierungsparameter und Bindungskonstanten aus.

<p align="center"><img src="screenshots/uvkin_dark_de.png" width="800" alt="UV-Vis-Kinetik-Tab"></p>

**Dateien:** Cary-CSV (mit Aufnahmezeit je Spektrum), auch mehrere Dateien, z. B. eine je Tag. .DSW/.BSW enthalten keine Zeit.

### Eine Zeitreihe auswerten

1. Klick oben auf **Dateien**. Jedes Spektrum wird eine Zeile mit Name und Aufnahmezeit.
2. **Reihe eintragen** (z. B. die Konzentration) in der Zeile. Spektren ohne Reihe füllst du gemeinsam über das Feld „… ohne Reihe: alle in“.
3. Gesättigte Spektren mit dem Schalter rechts ausnehmen. Elucida erkennt sie nicht selbst.
4. Wähle unter **Auswertung** **Kinetik** und **Spektren** oder **Verlauf**.
5. Schalte bei **Verlauf** **Zerfall fitten** ein. Du erhältst k und t½ je Reihe.

Die Absorbanz wird nicht auf Schichtdicke oder Konzentration korrigiert.

### Verlauf einstellen

**Wellenlänge** wählt die Ablesung (auto: Maximum des ersten Spektrums). Mit **Maximum ±** zählt das Maximum in λ ± n nm. Die y-Achse zeigt **Wie gemessen** oder **% des ersten**, die **Zeiteinheit** wird gewählt oder passt sich an.

Jede Reihe ist oben ein Chip. Dort benennst du sie um, färbst sie, blendest sie aus oder entfernst sie.

**Mit Endwert:** einschalten, wenn am Ende ein Rest bleibt, zum Beispiel weil das Produkt auch absorbiert. Dafür braucht es mindestens vier Punkte, und die Kurve muss sichtbar flacher werden. Meldet Elucida, dass die Punkte abschnittsweise über und unter der Kurve liegen, passt die Gleichung nicht gut.

### Titration

1. Trage je Spektrum die Äquivalente in der Spalte **Äq.** ein. Namen wie `0.5eq` werden erkannt.
2. Wähle **Titration**, dann **Spektren** oder **Verlauf**.
3. **Isosbest. Punkte** stellt die Toleranz für die Markierung ein.

Zeilen mit Äquivalenten brauchen keine Reihe. Das Reagenz trägst du im Feld **Reagenz** der Bildunterschrift ein.

### Bindungskonstante (1:1)

1. Wähle **Titration** und **Bindung**.
2. Trage **Startvolumen**, **c(Wirt)** und **c(Gastlösung)** mit Einheit ein.
3. Beantworte **Gastlösung enthält Wirt** und **Gast absorbiert**.
4. Gib die Volumina **je Zugabe** oder **insgesamt** ein. **Ausfüllen** setzt gleiche Schritte, **Aus Äquivalenten berechnen** rechnet sie zurück.
5. Lies **K**, das **95-%-Intervall** und **Höchstens gebunden** ab.

**Wellenlängen** kannst du vorgeben (`372, 505` oder `340–600`), sonst wählt Elucida sie. **Schichtdicke** braucht nur ε, nicht K.

### Eyring-Auswertung

1. Wähle **Kinetik** und **Eyring**.
2. Entweder **Aus den Fits**: Trage je Reihe die Temperatur ein.
3. Oder **Eingetragen**: Trage T, k und optional u(k) selbst ein und wähle die **Einheit von k**. Ohne Spektren geht das über **k-Werte eintragen (Eyring) …**.
4. **ΔG‡ bei** legt die Temperatur für ΔG‡ fest.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| Spektren über die Zeit | Spektren mit Reihe |
| Verlauf gegen die Zeit | dazu Aufnahmezeiten aus der Datei |
| k und t½ | mindestens drei Zeitpunkte je Reihe |
| Eyring | mindestens vier Temperaturen |
| K | alle Angaben oben, Volumen je Spektrum, mindestens sechs verschiedene Gastkonzentrationen |

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| Absorbanz steigt, keine Halbwertszeit | k < 0 | nur Zerfälle bekommen t½ |
| Für K fehlt noch: … | eine Angabe fehlt | die genannten Felder füllen |
| Nur eine untere oder obere Grenze von K | die Daten legen K nur einseitig fest | Konzentration ändern, wie der Hinweis sagt |
| Das 1:1-Modell passt nicht | systematische Abweichungen, kein Wert | Modell und Messung prüfen |
| ΔG‡ extrapoliert | die Temperatur liegt außerhalb der Messung | so angeben |

### Export

Abbildung, `…_results.csv` und `…_summary.csv`. Bei Titrationen kommt `…_titration.csv`, dazu `…_binding.csv` bzw. `…_eyring.csv`.

Fits, Intervalle und Grenzen: [Wie Elucida rechnet](methods.de.md#uv-vis-kinetik-tab)

## Fluoreszenz-Tab

Absorption und Emission in einer Abbildung, mit Stokes-Verschiebung. Dazu auf Wunsch Lebensdauer, Quantenausbeute und die Geschwindigkeitskonstanten k_r und k_nr.

<p align="center"><img src="screenshots/fluorescence_dark_de.png" width="800" alt="Fluoreszenz-Tab"></p>

**Dateien:** Absorption als beliebige UV-Vis-Datei, Emission als Cary-Eclipse-CSV oder .FBSW.

### In vier Schritten zur Abbildung

1. Klick oben auf **Dateien** und wähle nacheinander die Datei für Absorption und für Emission. λex kommt aus der Emissionsdatei. Steht sie dort nicht, trage sie ein.
2. Prüfe bei der Absorption das Feld **Bande**: Dort wird auf 1 normiert und λabs gelesen.
3. Lies **Stokes-Verschiebung** und **Absorbanz bei λex** ab.
4. Exportiere mit Strg+E.

### Bild anpassen

- ε trägst du bei **Absorption** ein, dann steht es am λabs-Label.
- **Stokes im Bild zeigen** schreibt die Verschiebung ans Emissions-Label.
- **Streulicht ausblenden** entfernt λex und 2·λex.
- Das Feld **Bande** bei **Emission** grenzt ein, wo λem gesucht wird.
- Unter **Bilder** lädst du die Struktur und zwei Küvettenfotos (Tageslicht und UV). Sie werden mit Pfeil und λex kombiniert. Beim UV-Foto ist die Freistellung aus.

### Anregungsspektrum

Lade es zusätzlich (Cary-Eclipse-CSV oder .FBSW). Es wird strichpunktiert gezeigt. λem trägst du für die Bildunterschrift ein.

### Lebensdauer und Kennwerte

1. Lade die **Abklingkurve** als Textdatei (Zeit, Intensität), optional die **IRF**.
2. Prüfe **Zeit in der Datei**. Unter **Messwerte sind** wählst du, ob es gezählte Photonen sind; sie werden nach ihrer Zählstatistik gewichtet. Für ganze Zahlen von einem Oszilloskop wähle **Andere Intensität**.
3. Wähle unter **Fit** **1 Exponential** oder **2 Exponentiale**.
4. Trage unter **Angaben** die **Quantenausbeute Φ** ein, wenn du k_r und k_nr willst.

Ergebnisse stehen auf den Seiten **Abklingkurve** (Fit und Residuen) und **Kennwerte**. Herstellerformate (PicoQuant, Edinburgh, Horiba) exportierst du vorher als Text.

### Quantenausbeute gegen einen Standard

1. Öffne **⋯** → **Quantenausbeute**.
2. Lade für **Probe** und **Standard** je eine Verdünnungsreihe: Emissionsspektren und die Absorption bei λex. A kannst du auch eintragen.
3. Trage beide Brechungsindizes, Φ des Standards und seine Quelle ein.
4. Gib an, ob die Spektren auf den Detektor korrigiert sind (Pflicht) und in welcher Größe sie vorliegen.
5. **Als Φ der Probe übernehmen** reicht den Wert an die Kennwerte weiter.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| Stokes-Verschiebung | Absorption und Emission |
| τ | Abklingkurve |
| k_r, k_nr | Φ und τ |
| Φ | je Reihe mindestens vier Lösungen mit A < 0.1, korrigierte Spektren |

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| A > 0.1 bei λex | Innenfiltereffekt möglich | verdünnter messen |
| Streulicht nahe λem | λem liegt höchstens 12 nm von λex oder 2·λex | Bereich der Emission eingrenzen |
| Lebensdauer am Rand | Fit nicht verlässlich | Modell oder Startpunkt prüfen |
| Lösung nicht im Fit | A ≥ 0.1 | verdünnter ansetzen |

### Export

Abbildung, bei einer Abklingkurve auch `…_decay` (Bild), `…_decay.csv`, `…_lifetime_fit.csv`, `…_lifetime_summary.csv` und `…_photophysics.csv`.

Formeln und Bedingungen: [Wie Elucida rechnet](methods.de.md#fluoreszenz-tab)

## CV-Tab (Cyclovoltammetrie)

Aus Cyclovoltammogrammen werden Potentiale gegen Fc⁰/⁺, Peakströme und auf Wunsch D, k⁰ und die Elektronenzahl. Die Abbildung und der Methodentext entstehen dabei mit.

<p align="center"><img src="screenshots/cv_dark_de.png" width="800" alt="CV-Tab mit Scanraten-Serie und Ergebnissen"></p>

**Dateien:** Gamry (.DTA), EC-Lab (.mpt), CH Instruments, Autolab NOVA und PSTrace. Bei anderen Textdateien öffnet sich **Spalten wählen**.

### In fünf Schritten zum E½

1. **Messungen laden.** Zieh alle Scanraten einer Verbindung zusammen ins Fenster. Scanrate und Zyklen kommen aus der Datei.
2. **Referenz angeben.** Wähle in der Karte **Referenz** unter **Standard in** die Messung mit dem Standard. Prüfe unter **Standard, E°** die Art (Fc oder Ac₂Fc) und den Wert.
3. **Fenster prüfen.** Steht in der Messung genau ein Paar, setzt Elucida das Referenzfenster selbst. Sonst klick **Peaks im Bild anklicken** und dann auf den Oxidations- und den Reduktionspeak des Standards.
4. **Redoxpaare festlegen.** In der Karte **Redoxpaare** sucht **Automatisch finden** die Paare der ersten sichtbaren Messung. Die Fenster kannst du ändern.
5. **Ergebnisse ansehen.** Unter **Ergebnisse** stehen E½, ΔE_p, Peakströme und das Stromverhältnis.

> **Prüfen:** Die Vorgabe für Ac₂Fc (+0.49 V gegen Fc⁰/⁺) gilt für CH₂Cl₂. In anderen Lösungsmitteln den eigenen Wert eintragen.

### Wo die Einstellungen liegen

Die Karten öffnest du in der Leiste unter dem Bild. **Diffusion und k⁰**, **Elektronenzahl n** und **Messbedingungen** liegen unter **⋯**. Die Karte einer Messung öffnet ein Klick auf ihren Namen oben. Den ausgewerteten Zyklus wählst du in der Karte **Zyklus**.

### Dateien mit eigenen Spalten

Ordne in **Spalten wählen** Potential und Strom zu und ergänze fehlende Einheiten. **Vorschlag übernehmen** trägt ein, was die Spaltenköpfe eindeutig nennen.

Der Strom behält das Vorzeichen der Datei. Die Karte der Messung zeigt, was die Datei dazu sagt. **Vorzeichen umkehren** gilt für Bild und Auswertung dieser Messung.

Liegt eine .DTA-Datei im falschen Tab, sortiert Elucida sie nach Inhalt: CV in den CV-Tab, Laden/Entladen in H-Cell, Bruker BES3T und WinEPR in EPR. Du bleibst im offenen Tab; eine Einblendung mit **Anzeigen** führt zum Ziel.

### Referenz ohne internen Standard

Unter **Standard in** wählst du sonst **Keine Referenz** (Potentiale wie gemessen, mit Feld **Elektrode**) oder **Verschiebung von Hand**. Mit Fc-Bezug heißt die Achse „E [V vs. Fc⁰/⁺]“. Trage ein, gegen welche Elektrode gemessen wurde, zum Beispiel Ag/AgNO₃. Gamry-Dateien nennen sie nicht. Ohne Eintrag steht „reference electrode (not specified)“ an der Achse.

Entfernst du die Referenzmessung, ist die Referenz leer, bis du neu wählst.

### Standard in einer eigenen Messung

Eine Messung, die nur als Referenz dient, geht nicht in die Scanraten-Analyse ein. Fehlt dadurch eine Scanrate, steht das als Hinweis unter den Ergebnissen.

Du kannst die Messung auch in ihrer Karte mit **Enthält den Standard** markieren. Bei mehreren Gruppen gilt das für alle Messungen derselben Gruppe.

Im Bild steht die Struktur des Standards über seinem Oxidationspeak. Abschalten: **Struktur des Standards**; in der Kurvenfarbe: **Standard in Kurvenfarbe**.

### Referenz je Messung

Beim Lösungsmittelvergleich braucht jede Messung ihren eigenen Standard. Öffne die Messung und wähle unter **Referenz** **Eigener Standard** oder **Eigene Verschiebung**. Die Fenster der Redoxpaare folgen mit.

Unter **Gruppe** trägst du z. B. das Lösungsmittel ein. Jede Gruppe ist eine eigene Datenreihe in den Auftragungen gegen die Scanrate.

### Scanraten auftragen

Wähle in der Karte **Achsen** unter **Auftragung**:

- **ΔE_p gegen ν**: elektrochemische Reversibilität.
- **i_p gegen √ν** oder **i_p gegen ν**: Randles–Ševčík, mit Ausgleichsgerade ab drei Scanraten.
- **log i_p gegen log ν**: Steigung 0.5 heißt diffusionskontrolliert, 1 heißt adsorbiert.
- **i_r/i_f gegen ν**: chemische Reversibilität, Linie bei 1.
- **E_p gegen log ν**: Trumpet-Plot, ohne Fit.

### Diffusionskoeffizient und k⁰

Trag in der Karte **Diffusion und k⁰** die Elektronen n, die Fläche A, die Konzentration c und die Temperatur ein. Die Fläche wird nie aus der Messdatei übernommen.

Für k⁰ nimmt Elucida den Randles–Ševčík-Wert von D oder dein **D für k⁰**. Für große ΔE_p brauchst du zusätzlich **α (Klingler–Kochi)**.

Eine kleine Tabelle je Paar sagt, ob D und k⁰ ein Ergebnis oder nur „scheinbar“ sind. Der Grund steht im Tooltip.

### Elektronenzahl bestimmen

**Gegen den Standard:** Gib in der Karte **Elektronenzahl n** die Konzentration des Standards und **D der Probe** und **D des Standards** an (z. B. aus DOSY). Der Ein-Elektronen-Standard muss im selben Voltammogramm liegen.

**Aus der Coulometrie:** Wähle das Paar und trage **Ladung Q** und **Stoffmenge N** ein.

Lässt sich n nicht angeben, steht in der Tabelle der Grund statt einer Zahl.

### Kurven stapeln und beschriften

- In der Karte **Kurven** wählst du **Gestapelt** und den **Abstand**. Die Messungen stehen in ihrer Reihenfolge von oben nach unten; **E½ an jeder Kurve** beschriftet sie.
- **Farbverlauf nach Scanrate** färbt von Blau nach Rot.
- **Maßstabsbalken** ersetzt die Zahlen der y-Achse; **Balkenlänge** stellt ihn ein, du kannst ihn ziehen.
- In der Karte **Texte** zeigt **Potentiale im Bild** E½ je Redoxpaar oder die Peakpotentiale.
- In der Karte **Achsen** (y) dreht **US-Konvention** den Strom um, **Stromdichte j** trägt je Fläche auf.

Den **Pfeil für die Scanrichtung** kannst du im Bild verschieben. In der Karte einer Messung legst du auch eine Struktur zu dieser Kurve ab.

### Messbedingungen für die SI

Fülle die Karte **Messbedingungen** (Elektroden, Spülgas, Gerät, Politur) einmal aus; neue Verbindungen sind damit vorbelegt. Die Karte nennt, was aus den Messdateien kommt und was für ACS und Angewandte noch fehlt. Leere Felder erscheinen nirgends.

Gehört die Verbindung zu einem Projekt, trägst du den Aufbau auf der Projektseite unter **Angaben** ein (Karte **Cyclovoltammetrie: Messaufbau**). Die Karte im CV-Tab zeigt dann den Verweis und den Text.

Start und Richtung des Scans kommen nur mit **Start und Richtung** in die Bildunterschrift (Reiter **SI-Text**).

### Pulsverfahren (DPV, Square-Wave)

Gamry-Dateien mit den Spalten „Vstep“ und „Idif“ lädst du wie CV-Dateien. Gezeigt wird ΔI gegen Potential; Redoxpaare und Scanraten-Analyse gibt es dafür nicht.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| E½ und ΔE_p | eine Messung und eine Referenz |
| Regression gegen √v und log v | mindestens drei Scanraten |
| Diffusionskoeffizient D | dazu n, Elektrodenfläche, Konzentration und Temperatur |
| k⁰ | dazu n·ΔE_p ab 66 mV |
| Elektronenzahl n | Standard im selben Voltammogramm, beide Konzentrationen und beide D, oder Q und N |

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| Peak am Fensterrand | der echte Peak liegt vielleicht außerhalb | Fenster breiter ziehen |
| zwei Wellen im Fenster | die Zeile zählt nirgends mit | Fenster zwischen den Wellen teilen |
| Zeilen mit kurzer Basislinie | i_p etwas zu klein | Fenster zur Startseite des Hinpeaks erweitern |
| Zeilen ohne Basislinie | zu wenig Strom vor dem Peak; die Messung fehlt in den Regressionen | Fenster erweitern |
| D oder k⁰ „scheinbar“ | nicht bei jeder Scanrate reversibel, oder die iR-Kompensation fehlte | nicht als Ergebnis angeben, Grund steht im Tooltip |

### Export

Abbildung als PDF, SVG oder PNG, dazu `…_results.csv`, `…_rate_fits.csv`, `…_electrons.csv` und `…_methods.txt`. Den Methodentext kopierst du im Reiter **SI-Text** und hängst ihn an den Absatz „Cyclic Voltammetry“ deiner SI an.

*Formeln, Schwellen, Literatur und geprüfte Genauigkeit: [Wie Elucida rechnet](methods.de.md#cv-tab-cyclovoltammetrie).*

## SEC-Tab (Spektroelektrochemie)

UV-Vis-Spektren während eines Potentialscans: Jedes Spektrum bekommt sein Potential. Daraus entstehen Spektrenserie, Verlauf bei einer Wellenlänge oder Heatmap.

<p align="center"><img src="screenshots/sec_dark_de.png" width="800" alt="SEC-Tab"></p>

**Dateien:** Textexporte aus B&W-Tek-BWSpec und die Gamry-**.DTA** des Potentialscans. Außerdem zusammengeführte UV/Vis/NIR-Exporte (`*.Abs8.txt`, `*.Raw8.txt`).

### Zur Spektrenserie

1. Füge Spektren und Potential-Datei hinzu. Die Zuordnung läuft über die Uhrzeit.
2. Weicht die Geräteuhr ab, klick auf den Chip der Potential-Datei und trag den **Zeitversatz** ein.
3. Unter **Spektren** wählst du Anfang, Ende und Zwischenstufen.
4. Unter **Banden** klickst du **Im Bild anklicken** und setzt die Labels.
5. Exportiere mit Strg+E.

### Zwischenspezies hervorheben

**Zwischenstufe hinzufügen** hebt Spektren dazwischen grün hervor, weitere orange, violett oder türkis. Gib ein Potential ein, ohne Potentiale die Nummer. Ein Klick auf eine Kurve wählt ihr Spektrum. Die Namen erscheinen in der Bildunterschrift.

### Ansichten

- **Spektren:** Anfang blau, Ende rot, der Rest grau. Alternativ **Farbverlauf nach Potential**. Dazu **Differenz zum ersten Spektrum** und **Nullpunkt bei 780–820 nm**.
- **A gegen E:** mit **Scheinbares E½ (Nernst-Fit)**. CV-Werte haben Vorrang.
- **Heatmap:** die ganze Serie in einem Bild, mit wählbarer **Farbskala** und **Farbe bis**.

### Zusammengeführte Dateien ohne Zeiten

Diese Dateien enthalten keine Zeiten. Die Serie läuft zuerst nach Nummer, ohne Potentiale. Ein Potential entsteht nur aus deiner Angabe: Klick auf den Chip der Spektren und wähle **Potential aus**: Start + Intervall oder eine Tabelle Nr. → Zeit oder Potential. Schalte dann **Angaben bestätigt** ein.

### Potentialachse referenzieren

Unter **Referenz** bleibt die Achse wie gemessen, wird um **E(Fc⁰/⁺) gemessen** verschoben oder folgt mit **Referenz aus dem CV-Tab** dem CV-Tab. Auch hier trägst du die Elektrode selbst ein, Gamry-Dateien nennen sie nicht.

### Zahlen eingeben

Trenne mehrere Werte mit Semikolon: `0,45; 0,60` oder `0.45; 0.60`. Unklare Eingaben wie `0,45,0,6` lehnt das Feld mit einem Hinweis ab.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| Spektrenserie, Heatmap | Spektren |
| Potentiale an den Spektren | Gamry-Datei oder bestätigte Zuordnung |
| A gegen E, Nernst-Fit | Potentiale |

### Export

Abbildung und CSV. Bei der Heatmap enthält die CSV die Matrix.

Regeln für Dateien, Zuordnung und Nernst-Fit: [Wie Elucida rechnet](methods.de.md#sec-tab-spektroelektrochemie)

## H-Cell-Tab (Laden und Entladen)

Aus Lade-/Entlademessungen werden Kapazität je Zyklus, Coulomb-Effizienz und Erhalt, dazu Potentialkurven. Eine zweite Seite wertet Elektrolysen aus.

<p align="center"><img src="screenshots/hcell_dark_de.png" width="800" alt="H-Cell-Tab mit Kapazität gegen Zyklus"></p>

**Dateien:** Gamry „Cyclic Charge Discharge“, die Hauptdatei mit der Kapazitätstabelle. Die Schrittdateien `CHARGE_#n.DTA` und `DISCHARGE_#n.DTA` liest Elucida aus dem Ordner `CHARGE_DISCHARGE` daneben.

### In vier Schritten zur Zyklenfestigkeit

1. **Messung laden.** Über **Dateien** oder hineinziehen. Elucida kopiert sie samt Schrittdateien nach `data/hcell/<Name>/`.
2. **Theoretische Kapazität prüfen.** In der Karte **Zyklen** steht in Grau der Wert aus der Datei. Einen eigenen Wert trägst du je Messung ein; leeres Feld stellt den der Datei wieder her.
3. **Ersten Zyklus entscheiden.** In der Karte der Messung ist **Ersten Zyklus auslassen** für neue Messungen an.
4. **Ergebnisse ansehen.** Tabelle je Zyklus, je Messung eine Zusammenfassung, dazu die Kacheln **Erhalt** und **Coulomb-Eff.**

Den ersten Zyklus lässt man weg, wenn beide Halbzellen mit der neutralen Verbindung gefüllt wurden und er erst den Zustand einstellt. Er bleibt blass im Bild und grau in der Tabelle.

### Kapazität gegen Zyklus

Unter **Einheit** wählst du **% der Theorie** oder mAh. Die 100 % sind die theoretische Kapazität *Q*(theo) jeder Messung; sie kommt aus der Datei, und du kannst sie in der Karte **Zyklen** überschreiben. **Coulomb-Effizienz** schaltet die rechte Achse; ihre Obergrenze setzt du in der Karte **Achsen** mit **Effizienz bis**. Ein eigenes Maximum der y-Achse gilt je Größe (%, mAh, V).

Mehrere sichtbare Messungen liegen in einem Bild, je Messung eine Farbe. So vergleichst du auch Zellen mit verschiedener Kapazität in %.

### Potentialkurven ansehen

Wähle in der Karte **Zyklen** **Potential**. Gezeigt werden Lade- und Entladekurven der gewählten Messung über der echten Zeit; zwischen nicht benachbarten Zyklen ist die Achse unterbrochen.

Lass **Zyklen** leer für eine automatische Auswahl, oder gib sie an (z. B. `1, 2, 50-52`). Unter **Referenz** kannst du z. B. `Ag0/+` eintragen.

### Kapazitätsverlust fitten

Wähle unter **Kapazitätsverlust (Fit)** **Linear** oder **Exponentiell**. Unter **Zyklen** wählst du **Letzte** mit **Zahl der Zyklen** oder **Alle ausgewerteten**. Ein ausgelassener erster Zyklus zählt nicht mit.

Du bekommst den Verlust in % pro Zyklus und pro Tag mit Standardfehler und R². **Fit im Bild** zeichnet ihn ein.

### Spannungs- und Energieeffizienz

Gib unter **Gemessenes Potential** je Messung **Zellspannung** oder **gegen Referenz** an. Nur mit der Zellspannung gibt es Spannungs- und Energieeffizienz, sonst nur den Abstand der mittleren Potentiale. Ins Bild kommen sie mit den Schaltern **Spannungseffizienz** und **Energieeffizienz**.

### Abgebrochene und ältere Messungen

Endete eine Messung vor der eingestellten Zyklenzahl, steht das mit dem Stopgrund unter dem Bild. Der letzte Zyklus zählt dann nicht mit. War er vollständig, schalte **Abgebrochenen letzten Zyklus auslassen** aus.

Ältere Auswertungen zeigen „Nach früherer Regel ausgewertet“. Sie ändern sich erst mit **Neu auswerten**.

### Elektrolyse auswerten

1. Lade eine Strom-Zeit-Messung wie oben. Sie erscheint auf der Seite **Elektrolyse**.
2. Wähle in ihrer Karte unter **Blindkurve** die Messung ohne Substrat und bei Bedarf das Zeitfenster (**Ladung von** … **bis**).
3. Für die Faraday-Ausbeute trägst du **Stoffmenge** des Produkts und **Elektronen je Molekül** ein.

Eine Unsicherheit der Ausbeute gibt es nur, wenn du die der Stoffmenge einträgst. In der Karte **Bedingungen** stehen Bezug des Potentials, Konzentration und Elektrolyt für die Bildunterschrift.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| Potentialkurven | die Schrittdateien |
| Spannungs- und Energieeffizienz | Schrittdateien und die Angabe **Zellspannung** |
| Fit des Kapazitätsverlusts | drei ausgewertete Zyklen mit Entladung |
| Verlust pro Tag | dazu Zeitangaben zum Ende jeder Entladung |
| Faraday-Ausbeute | Stoffmenge des Produkts und Elektronen je Molekül |

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| Messung vorzeitig beendet | der letzte Zyklus ist vielleicht unvollständig | Schalter bei der Messung prüfen |
| Nach früherer Regel ausgewertet | erster und abgebrochener letzter Zyklus zählen mit | **Neu auswerten** |
| Zyklus n: … fehlt – nicht gezeichnet | eine Schrittdatei fehlt | Datei in `CHARGE_DISCHARGE` legen und neu laden |
| kein Fit, nur … ausgewertete Zyklen | weniger als drei Zyklen mit Entladung | mehr Zyklen einbeziehen |
| Verlust nur pro Zyklus | das Ende der Entladung fehlt in den Daten | Verlust pro Zyklus verwenden |
| Für die Faraday-Ausbeute fehlt | Angaben unvollständig | genannte Felder ausfüllen |
| Der Strom wechselt die Richtung | ein Teil der Ladung fließt zurück | Zeitfenster prüfen |
| Ohne Blindkurve | Untergrundladung ist enthalten | Blindkurve laden |
| Faraday-Ausbeute über 100 % | Eingaben passen nicht zusammen | Stoffmenge, z und Ladung prüfen |

### Export

Abbildung, `…_cycles.csv`, `…_summary.csv` und mit Fit `…_fade.csv`. Elektrolysen geben eine eigene Abbildung und `…_electrolysis.csv`. Bildunterschrift und Methodentext stehen im Reiter **SI-Text**.

*Formeln und Regeln: [Wie Elucida rechnet](methods.de.md#h-cell-tab-laden-und-entladen).*

## EPR-Tab (CW-EPR)

Du legst CW-EPR-Spektren übereinander, korrigierst die Basislinie, simulierst S = ½ und wertest Messreihen aus. Die Abbildung und der Methodentext entstehen dabei mit.

<p align="center"><img src="screenshots/epr_dark_de.png" width="800" alt="EPR-Tab mit Spektrum und Simulation"></p>

**Dateien:** Bruker BES3T (.dsc + .DTA, z. B. Magnettech ESR5000, Elexsys), Bruker WinEPR (.par + .spc, Feldscan in Gauss) und zweispaltiger Text (z. B. Export des Magnettech MS400). 2D-Dateien ergeben ein Spektrum je Zeile.

### Spektren laden und darstellen

1. Zieh die Dateien ins Fenster oder wähle **Hinzufügen** → **Messung …**.
2. Klick oben auf die Messung und prüfe in ihrer Karte Frequenz, Temperatur, Modulation und Leistung.
3. Wähle in der Karte **Ansicht** **Überlagert** oder **Gestapelt**, bei Bedarf **Normieren**.
4. Die Einheit mT oder G stellst du in der Karte **Achsen** unter **Feldeinheit** ein. Mit der Maus über dem Spektrum siehst du B, g-Faktor und Intensität.

Frequenzen liest Elucida aus Textdateien über den Dateinamen (z. B. `-9p412345-`). Fehlt die Feldeinheit in der Datei, wird sie angenommen; bestätige sie unter **Feldeinheit der Datei**.

### Beschriften und Reihen ordnen

Für Labels öffnest du die Karte **Texte**, klickst unter **Labels an Feldwerten** auf **Im Bild anklicken** und dann ins Spektrum.

In Reihen wählst du in der Karte **Kurven** unter **Kurven nennen** Name, Zeit oder Temperatur und unter **Farbverlauf** die Färbung. Gestapelt steht der Name rechts neben der Kurve. Umbenennen kannst du im Feld **Name**; **Reihenfolge umkehren** findest du im Kontextmenü einer Messung.

### Dunkelspektrum abziehen

Wähle in der Karte der Messung unter **Dunkelspektrum** die Messung vor dem Bestrahlen. Der **Faktor** skaliert es. **Für alle Messungen übernehmen** setzt es für die ganze Serie und blendet es im Bild aus.

### Basislinie korrigieren

In der Karte **Korrektur** wählst du unter **Basislinie**:

- **Polynom** für schwach gekrümmte Basislinien, aus den Rändern oder aus signalfreien Bereichen.
- **Glatt** für einen breiten Untergrund. Die **Breite** muss größer sein als die breiteste echte Linie.
- **Spline** durch mindestens zwei kurze signalfreie Bereiche.

Ein Dunkelspektrum ist die Wahl, wenn der Untergrund so schmal ist wie das Signal. Darunter blendest du Bereiche aus und glättest; Bereiche ziehst du im Bild auf.

### EasySpin-Simulation überlagern

Speichere sie als zweispaltigen Text (B in mT, Intensität), z. B. mit `writematrix([B(:) spc(:)], 'sim.txt', 'Delimiter', '\t')`. Lade sie mit **Simulation laden …**.

In ihrer Karte wählst du die **Messung**; sie wird dann angepasst. **ΔB** verschiebt sie. Unter **EasySpin-Parameter** kannst du die Parameterzeilen (`Sys.D = [D E]; …`) laden und mit **D und |E| im Bild** zeigen. S, g, D und E aus den Parameterzeilen und ein eingestelltes **ΔB** stehen in Unterschrift und Methodentext.

### S = ½ selbst simulieren und fitten

1. Klick in der Karte der Messung auf **S = ½ simulieren**.
2. Füg mit **Kern hinzufügen** die Kerngruppen ein (Anzahl, Kern, Kopplung in mT).
3. Stell g, **ΔB_pp** und den **Lorentz-Anteil** grob ein. Soll der Anteil mitgefittet werden, schalte **Lorentz-Anteil mitfitten** ein.
4. Klick **An Messung fitten**. Darunter steht die Güte.

Überlagern sich mehrere Spezies, fittet **… gemeinsam fitten** alle zugleich; stell jede vorher grob ein. Der Fit gibt keine Unsicherheiten aus.

### Anteile mehrerer Spezies

Alle Simulationen einer Messung werden gemeinsam skaliert, die Anteile werden angezeigt. In der Karte **Simulation** schaltest du **Summe der Komponenten**, **Rest (Messung − Summe)** oder **Simulation unter der Messung** ein.

g, A, D/E und Linienbreiten von Pulverspektren fittest du in EasySpin; Elucida bestimmt nur die Anteile.

### Feld kalibrieren

1. Fitte eine Referenz (z. B. TEMPO) mit einer S = ½-Simulation.
2. Öffne über **⋯** die Karte **Feld und Temperatur** und wähle sie unter **Feldkalibrierung**.
3. Gib ihr **g der Referenz** an (Vorgabe 2.0055, TEMPO in MeCN).

Die Feldverschiebung gilt für alle anderen Messungen. Dort stehen auch **Frequenz angleichen** und **T-Korrektur**.

### Intensität einer Messreihe verfolgen

1. Wähle in der Karte **Ansicht** **Verlauf** und unter **Intensität gegen** **Zeit**, **Temperatur** oder **Nummer**.
2. Stell in der Karte **Auswertung** unter **Größe** **Doppelintegral**, **Peak-zu-Peak** oder **Gauß-Fit an Merkmal** ein. Sie steht dann anstelle von **Simulation** in der Leiste.
3. Begrenze bei Bedarf das **Feldfenster** und schalte **Mal T (Curie-Korrektur)** ein.

Die Zeit zählt ab dem frühesten Spektrum im Tab, auch ab dem Dunkelspektrum.

### Zerfälle und Arrhenius

Für isotherme Zerfälle: Ansicht gegen **Zeit**, **Zerfall fitten** einschalten. Je Temperatur gibt es ab drei Spektren eine Geschwindigkeitskonstante. **Fit bis Verlust** beschränkt den Fit auf den Anfang jeder Serie. **Mit Endwert** nimmst du für Kurven, die nicht auf null fallen (mindestens vier Punkte).

Unter **Intensität gegen** zeigt **Arrhenius (ln k, 1/T)** E_a und ln A.

### Zerfall beim Heizen

Für eine Rampe mit konstanter Heizrate: gegen **Temperatur**, **Zerfall fitten** einschalten. Du bekommst E_a und A. Die **Zielfunktion** „wie Skript“ dient nur dem Vergleich mit alten Zahlen.

### Spins zählen

1. Wähle in der Karte **Ansicht** **Spinzählung**.
2. Trag in der Karte **Auswertung** unter **Bekannte Konzentrationen** die Werte der Referenzen ein und wähle die **Einheit**. Ein leeres Feld zeigt **Probe**.
3. Lies die Konzentrationen der Proben unter **Ergebnisse** ab.

Alle Spektren müssen unter gleichen Bedingungen und ungesättigt aufgenommen sein. Referenzen dürfen ausgeblendet sein.

### Spindichte und Hyperfeinkopplungen aus einer Rechnung

Wähle **Hinzufügen** → **Rechnung (DFT) …** und gib eine offenschalige Gaussian-16- oder ORCA-Ausgabe an. Für die Fläche brauchst du zusätzlich eine Molden- oder Cube-Datei derselben Geometrie (**Orbitale**).

Für Kopplungen aus ORCA muss die Eingabe einen `%eprnmr`-Block haben:

```
%eprnmr
  Nuclei = all H {aiso, adip}
  Nuclei = all N {aiso, adip}
end
```

Die Einstellungen stehen in der Karte **Rechnung** (u. a. **Fläche**, **Isowert**, **Deckkraft**, **Farben**, **Einheit**), die Ergebnisse in zwei Reitern:

- **Spindichte** zeigt die Fläche auf dem Molekül und den Anteil jedes Atoms in Prozent.
- **Hyperfein** zeigt berechnete isotrope Kopplungen. Zum Vergleich wählst du unter **Simulation** deine S = ½-Simulation, dann eine Gruppe, und klickst ihre Kerne im Bild an (Shift + Rahmen für mehrere).

Ein zweiter Klick löst einen Kern. Labels lassen sich ziehen, das Molekül drehen. Mit **Vorzeichen** stehen die Werte mit Vorzeichen im Bild; **Dipolkopplung in der Tabelle** ergänzt die Hauptwerte.

Die Tabelle zeigt zwei Werte. ***A*<sub>iso</sub>** ist der Gesamtwert, ihn vergleichst du mit dem Experiment. ***A*<sub>FC</sub>** ist nur der Fermi-Kontakt-Anteil. Bei Metallen können beide weit auseinander liegen. Abbildung und EasySpin-Skript verwenden *A*<sub>iso</sub>. Nennt die Ausgabe keinen Gesamtwert (z. B. Gaussian), gilt *A*<sub>FC</sub>. Hat die ORCA-Rechnung `NoPop`, fehlen die Spinpopulationen; die Kopplungen werden trotzdem gezeigt.

**EasySpin-Skript speichern …** schreibt ein Startskript für `garlic`. Die Linienbreite `Sys.lwpp` setzt du selbst.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| g-Faktor | Mikrowellenfrequenz und eine S = ½-Simulation |
| kalibrierte g-Faktoren | eine gefittete Referenz |
| Intensität gegen Zeit oder Temperatur | Zeit- bzw. Temperaturangaben in den Dateien |
| k und Arrhenius | ab drei Spektren je Temperatur; 95-%-Intervall für E_a erst ab drei Temperaturen |
| Spinkonzentration | mindestens eine Referenz mit bekannter Konzentration |
| Fläche der Spindichte | Ausgabe und Molden- oder Cube-Datei |

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| Feldeinheit steht nicht in der Datei | Einheit angenommen | unter **Feldeinheit der Datei** bestätigen oder ändern |
| Dunkelspektrum mit anderem … gemessen | Frequenz, Modulation oder Leistung weichen ab | passendes Dunkelspektrum wählen |
| Diese Angabe fehlt in den Messdateien | keine Zeit oder Temperatur | unter **Intensität gegen** **Nummer** wählen |
| Die Messungen unterscheiden sich in: … | Spinzählung unter verschiedenen Bedingungen | Messbedingungen prüfen |
| Kern nicht erkannt | Schreibweise unklar | z. B. `2 14N 0.65` oder `2 I=1 0.65` |
| kein Fit (mindestens drei Punkte nötig) | zu wenige Spektren je Temperatur | mehr Spektren laden |
| Feldkalibrierung aus …: die Messung dazu ist entfernt | die Verschiebung gilt weiter | **Feldkalibrierung** neu wählen oder abschalten |

### Export

Neben der Abbildung schreibt Elucida jede Messung als Textdatei (B in mT, Intensität) für `load(...)` und `esfit` sowie die Reihe als `…_intensity.csv`, dazu das Skript `…_easyspin.m`. Bei einer Rechnung kommen beide Abbildungen dazu.

In der Bildunterschrift (Reiter **SI-Text**) wählst du **Kopplungen in** MHz, mT oder G. **Messparameter** ergänzt Frequenz, Modulation, Leistung, Scans und Temperatur.

*Formeln, Konventionen und Leseregeln: [Wie Elucida rechnet](methods.de.md#epr-tab-cw-epr).*

## X-Ray-Tab

Aus CIF-Dateien werden ORTEP-Abbildungen, Kristalldaten- und Parametertabellen und ein Vorschlag für die Bildunterschrift. Packungsbild, Pulverdiffraktogramm und Vergleich mit einer Rechnung kommen auf Wunsch dazu.

<p align="center"><img src="screenshots/xray_dark_de.png" width="800" alt="X-Ray-Tab mit ORTEP-Abbildung"></p>

**Dateien:** eine oder mehrere **CIF**-Dateien. Jeder `data_`-Block mit Atomen wird ein Eintrag und eine Spalte in den Tabellen. Zusätzliche Software brauchst du nicht.

Oben rechts wechselst du zwischen **Abbildung**, **Abstände**, **PXRD**, **HOMA**, **Tabellen** und **Bildunterschrift**. Die Karten öffnest du in der Leiste unten, weitere unter „⋯“.

### In fünf Schritten zur Abbildung

1. **CIF laden**, mit **Dateien** oder per Drag & Drop. Elucida vervollständigt das Molekül über die Symmetrie. Erzeugte Atome tragen einen Zusatz (C1ⁱ), die Operation steht als Fußnote darunter.
2. **Ansicht einstellen.** Ziehen dreht, die rechte Taste verschiebt, das Mausrad zoomt. **Startansicht** führt zur Ansicht mit möglichst wenig überdeckten Atomen zurück.
3. **Unnötiges ausblenden**, zum Beispiel unter **Atome** mit **Lösungsmittel ausblenden** oder **Gegenionen ausblenden**.
4. **Werte übernehmen.** Klick unter **Messen** 2, 3 oder 4 Atome an (oder tipp ihre Namen ins Feld **Atome**) und dann **In die Tabelle**.
5. **Exportieren.** Die eingestellte Ansicht ist je Struktur gespeichert.

### Atome, Fragmente und Fehlordnung

- **Fehlordnung:** Gezeigt wird zunächst nur der Hauptteil. Du kannst alle Teile oder den Nebenteil wählen.
- **Lösungsmittel und Gegenionen:** Die üblichen erkennt Elucida an der Summenformel (THF, Et₂O, CH₂Cl₂, Toluol …; OTf⁻, BF₄⁻, PF₆⁻, BArF⁻ …).
- **Einzelne Atome** (zum Beispiel einzelne H) wählst du im Bild oder in der Liste. **Im Bild ausblenden** versteckt sie.
- **Labels je Atom:** Doppelklick auf das Atom oder **Label an/aus**. Mit Shift und gezogenem Rahmen änderst du mehrere auf einmal.
- Labels verschiebst du mit der Maus. Unter **Labels** stehen **Labels für** („Alle außer H“ oder „Nur Heteroatome“), **Labelgröße** und **Labelfarbe** (schwarz oder wie das Atom).

### Aussehen

Unter **Stil** wählst du zwischen Mercury (schattierte Ellipsoide) und Olex2 (flach). Dort stellst du auch **Ellipsoide** (Vorgabe 50 %), **Bindungsdicke**, **Hintergrund** (weiß, transparent, Farbe; gilt auch für Word) und die Atomfarben je Element ein.

### Sperrige Gruppen als Drahtmodell

1. Klick die Bindung zum Substituenten an, das Atom am Kern zuerst (zum Beispiel N, dann C_ipso).
2. Drück **Als Draht**. Alles dahinter erscheint als dünne Linien in den Elementfarben, ohne H-Atome und Labels.

Liegt die Bindung in einem Ring (Spiro-Atom), gilt das Ringsystem hinter dem ersten Atom. **Draht wieder normal** hebt das auf.

### Abstände, Winkel und Diederwinkel

- 2 angeklickte Atome ergeben einen Abstand, 3 einen Winkel, 4 einen Diederwinkel. Überdecken sich Atome, gewinnt das vorderste.
- Werte mit Standardabweichung kommen genau aus der CIF, zum Beispiel 1.392(3). Elucida schätzt nie selbst eine Standardabweichung.
- Fehlt ein Wert in der CIF, wird er aus den Koordinaten berechnet und ohne Standardabweichung markiert.

### Tabellen und Bildunterschrift für die SI

- **Tabellen:** Kristalldaten und Strukturverfeinerung (eine Spalte je Verbindung) sowie ausgewählte Bindungslängen und Winkel. Interne Referenz und CCDC-Nummer kannst du eintragen. Die Beschriftung ist englisch.
- **Kopieren:** **Kristalldaten kopieren** und **Parameter kopieren** behalten in Word Kursivschrift, Hoch- und Tiefstellung.
- **Bildunterschrift:** Elucida schlägt einen englischen Text mit den gewählten Parametern und Symmetriecodes vor. **Bildunterschrift kopieren** übernimmt ihn.

### Vergleich mit einer Rechnung

1. Öffne unter „⋯“ **Vergleich mit Rechnung**.
2. Wähle unter **Rechnung** eine Geometrie aus dem DFT-Tab. Oder lade mit **Aus Datei …** eine xyz-Datei oder eine ORCA- bzw. Gaussian-Ausgabe.
3. Enthält der Kristall weitere Moleküle, wähle unter **Fragment** den passenden Teil. Bei Fehlordnung wählst du unter **Atome** bei **Fehlordnung** einen Teil.
4. Schalte **Spalte Rechnung** und bei Bedarf **Spalte Δ** (Rechnung − Kristall) ein.

Zugeordnet wird nur über das Bindungsnetz, nie über Abstand oder Reihenfolge. Prüf die **Zuordnung** (CIF-Label ↔ Atom der Rechnung). Sie wird mit der Verbindung gespeichert.

### Packung und Abstände zwischen Molekülen

1. Wähle unter **Packung** die **Elementarzelle** statt **Molekül**.
2. Stell **Blickrichtung** (entlang *a*, *b* oder *c*) und **Moleküle** ein: **Schwerpunkt darin** oder **Berühren sie**. Drehen mit der Maus ist auch möglich.
3. Schalte unter **Abstände zwischen Molekülen** die vorgeschlagenen Kontakte ein. Sie erscheinen gestrichelt mit Wert.
4. Eigene Abstände: zwei Atome verschiedener Moleküle anklicken und **Abstand zeigen** drücken.

Die Seite **Abstände** listet die gezeigten Abstände mit Symmetriecodes. Abstände in der Packung sind aus den Koordinaten gerechnet und haben keine Standardabweichung.

### Pulverdiffraktogramm (PXRD)

Elucida berechnet das Diffraktogramm aus der Struktur. Es ist **kein Rietveld-Fit**, angepasst wird nichts.

1. Öffne unter „⋯“ **Pulverdiffraktogramm**.
2. Wähle **Strahlung** (Vorgabe Cu Kα) und bei Bedarf **Halbwertsbreite**, **Lorentz-Anteil η** und **Bereich 2θ**.
3. Für den Vergleich lädst du mit **Messung dazu …** eine `.xrdml`-, `.xy`-, `.xye`- oder andere Textdatei (2θ in Grad, Intensität). Eine `.xrdml`-Datei nennt ihre Röhre, die Anode wird danach eingestellt.
4. Wähle unter **Anordnung** **Untereinander** oder **Überlagert**.

Ein **Nullpunkt** verschiebt nur die berechneten Reflexe. Bei Raumtemperatur gemessene Pulver zeigen die Reflexe meist bei etwas kleinerem 2θ, weil sich die Zelle ausdehnt. Das wird nicht korrigiert.

### Aromatizität (HOMA)

Öffne unter „⋯“ **Aromatizität (HOMA)**. Die Seite **HOMA** zeigt einen Wert je ebenem 5- bis 7-Ring. Unter **Parameter** wählst du HOMA oder HOMAc. **Werte im Bild** setzt die Zahl in die Ringmitte, dort kannst du sie verschieben.

### Was brauchst du wofür?

| Du möchtest | Das ist nötig |
|---|---|
| Abbildung und Tabellen | eine CIF |
| Werte mit Standardabweichung | `_geom_bond`, `_geom_angle`, `_geom_torsion` in der CIF |
| Diederwinkel mit Standardabweichung | `CONF` in Olex2/SHELXL setzen und neu verfeinern |
| Vergleich mit Rechnung | Geometrie mit gleicher Zusammensetzung und Verknüpfung |
| PXRD gegen Messung | eine Textdatei mit 2θ und Intensität |

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| „nicht in der CIF – aus den Koordinaten berechnet, ohne Standardabweichung“ | der Parameter fehlt in der CIF | für Diederwinkel `CONF` setzen und neu verfeinern |
| „Keine Symmetrieoperationen in der CIF …“ | als P1 gezeigt, das Molekül ist vielleicht unvollständig | CIF prüfen |
| „Polymer/Netzwerk: …“ | Vervollständigung abgebrochen | das Modell ist unvollständig, Bild entsprechend beschreiben |
| „Nicht positiv definit …“ | Atom als Kugel aus U_iso gezeichnet | Verfeinerung prüfen |
| „Zusammensetzung verschieden …“ oder „Bindungsnetz verschieden …“ | keine Zuordnung zur Rechnung | die genannten Atome, **Fragment** und Fehlordnung prüfen |
| „Gleich gute Zuordnungen ergeben verschiedene Werte …“ | die Zuordnung ist nicht eindeutig | die genannten Parameter prüfen |

### Export

Je Struktur eine Abbildung (PDF und SVG vektoriell, PNG), dazu `…_crystal_data.csv`, `…_parameters.csv`, `…_contacts.csv` (Packung), `…_tables.xlsx` und `…_captions.txt`. PXRD und Packung werden als `…_pxrd` und `…_packing` mit exportiert, HOMA als `…_HOMA.csv`.

Was in die Word-SI kommt, wählst du im Tab **Export** über die Karten.

*Leseregeln, Formeln, Konventionen und Literatur: [Wie Elucida rechnet](methods.de.md#x-ray-tab).*

## DFT-Tab

Der Tab zeigt Geometrien und Rechnungen aus ORCA und Gaussian: Moleküle, Orbitale, Energien, NICS, ACID, NBO und HOMA. Dazu entstehen SI-Text und Energietabelle.

<p align="center"><img src="screenshots/dft_dark_de.png" width="800" alt="DFT-Tab mit Molekül und Orbitalen"></p>

**Dateien:** xyz (auch Trajektorien, gezeigt wird das letzte Bild), Ausgaben von ORCA 6 und 7.0 (`.out`) und Gaussian (`.log`). Für Orbitale Molden- oder Cube-Dateien.

Oben rechts wechselst du zwischen **Abbildung** und den Ergebnisseiten (zum Beispiel **Ladungen**, **Energietabelle**, **SI-Text**). Die Karten öffnest du in der Leiste unten, weitere unter „⋯“.

### In vier Schritten zum SI-Block

1. **Ausgabe laden**, mit **Dateien** oder per Drag & Drop. Liegt die Eingabe mit gleichem Namen daneben (`.inp`, `.gjf`, `.com`), wird sie mitkopiert.
2. **Molekül ausrichten** und Stil wählen: Mercury, Olex2, Kugel-Stab wie im ORCA-Handbuch, IboView oder Strichzeichnung.
3. **SI-Text prüfen.** Die Seite **SI-Text** zeigt Ladung, Multiplizität, Punktgruppe, Koordinaten und Energien. Warnungen stehen dabei.
4. **Übernehmen** mit **SI-Text kopieren**, **Word speichern …** oder über den SI-Abschnitt.

### Geometrie messen und ausrichten

- Die Maus funktioniert wie im X-Ray-Tab. 2, 3 oder 4 Atome ergeben Abstand, Winkel oder Diederwinkel.
- Unter **Ansicht** drehst du schrittweise, legst eine Bindung in eine Richtung oder eine **Ebene von vorn**.
- **Von hinten** wendet das Molekül. **Wie die Strukturzeichnung** richtet es wie in ChemDraw aus.

### Atome umnummerieren

1. Öffne **Nummern** und drück **Neu nummerieren**.
2. Klick die Atome in der gewünschten Reihenfolge an. **Letztes zurück** nimmt einen Klick zurück.
3. **Übernehmen** stellt diese Atome nach vorn, die übrigen behalten ihre Reihenfolge. Mit **H-Atome folgen ihrem Atom** stehen H direkt hinter ihrem Atom.
4. **xyz speichern …** schreibt eine neue, nur umsortierte Datei. Die geladene Datei bleibt unverändert.

### Nummerierung von einer Vorlage übernehmen

Wähle unter **Wie eine Vorlage** eine andere Geometrie des Tabs oder eine Kristallstruktur aus dem X-Ray-Tab und drück **Nummern übernehmen**. Aus der CIF kommen auch die Atomnamen (zum Beispiel C1, H3A). Gibt es eine gleich gute Alternative, nennt Elucida die betroffenen Atome.

### Ladungen und Spinpopulationen

Die Seite **Ladungen** zeigt Mulliken- und Löwdin-Ladungen (Gaussian: Mulliken) und, wo gedruckt, Spinpopulationen. **In die SI** übernimmt die Tabelle in den SI-Export. Hirshfeld wird noch nicht gelesen.

### Energietabelle und Koordinaten

Die Seite **Energietabelle** sammelt je Rechnung die Pflichtangaben von ACS, Org. Lett. und Angew. Chem.: N_imag, E_el, E_nuc, H, G und die Korrekturen. Was die Ausgabe nicht druckt, bleibt ein Strich.

**Alle als xyz …** schreibt alle Strukturen in eine xyz-Datei. ACS verlangt Koordinaten maschinenlesbar, eine Tabelle in der SI genügt nicht. Fehlende Eingabedateien nennt die Seite, oben zählt **Eingabedateien** die vorhandenen; ein Klick darauf zeigt die Tabelle.

Enthält eine ORCA-Rechnung `%tddft`, ist ihre Endenergie die eines angeregten Zustands (ohne weitere Angabe Zustand 1). Der Tab nennt den Zustand und die SCF-Energie, im SI-Text und unter der Energietabelle steht ein Satz dazu. Für Energieprofile und zusammengesetzte Energien des Grundzustands brauchst du eine Rechnung ohne `%tddft`.

Bei ADC(2), EOM- und STEOM-CCSD hängt es von der ORCA-Version ab, ob die Endenergie zum Grundzustand oder zu einem angeregten Zustand gehört; der Tab prüft das an den Zahlen der Ausgabe. ROCIS gibt einen Wert aus dem ROCIS-Schritt aus, nicht die SCF-Energie; vergleiche ihn nicht mit anderen Energien.

H, G und Frequenzen erscheinen nur, wenn sie zur endgültigen Geometrie gehören. Hat eine Optimierung nur eine Hesse-Matrix am Anfang (`Calc_Hess`), brauchst du eine `Freq`-Rechnung mit der optimierten Geometrie.

Im SI-Text steht ⟨S²⟩ wie gedruckt mit dem Idealwert. Bei Broken Symmetry stehen dort *M*_S und die Multiplizität des High-Spin-Starts.

### Orbitale zeigen

1. Öffne **Orbitale** und lade mit **Orbitale laden …** eine Molden- oder Cube-Datei.
2. Schalte in der Liste das gewünschte Orbital ein. Weitere holst du unter **Weiteres Orbital aus der Molden-Datei**.
3. Wähle unter **Fläche** **Anteil der Dichte** (Vorgabe 80 %) oder **Isowert** (Vorgabe 0.01).

Nach einer Änderung bleibt die alte Fläche stehen, bis die neue gerechnet ist. **Abbrechen** behält die alte, das steht dann unter der Auswahl.

Natürliche Orbitale (Dateiname mit `.uno`, `.unso`, `.nat` oder `.mp2nat`) haben eine Besetzung, aber keine Orbitalenergie und kein HOMO oder LUMO. Lass den Namensteil deshalb stehen.

### Orbitalübersicht als Tafel

1. Richte das Molekül in der Einzelansicht aus. Ansicht, Größe, Fläche und Farben gelten für alle Orbitale.
2. Drück im Thema **Orbitale** auf **Orbitalübersicht**.
3. Wähle den **Bereich**: **HOMO/LUMO** (zum Beispiel HOMO−3 bis LUMO+3) oder **Nummern**.
4. Schließ einzelne Orbitale über ihren Schalter aus. Ihr Vorzeichen kannst du umkehren.
5. Stell unter **Abbildung** **Spalten**, **Reihenfolge**, **Breite** und die Zeilen **Unter jedem Orbital** ein.

Gerechnet wird im Hintergrund. Die Übersicht braucht eine Molden-Datei. Ohne sie erscheinen die geladenen Cube-Dateien, ohne Energie und Besetzung.

Exportiert wird als SVG, PDF, PNG oder PPTX. **Auch einzeln als SVG** schreibt zusätzlich jedes Orbital in eine eigene, gleich große Datei. Für die SI ordnet Elucida die Tafel neu für A4 an.

### Aktiver Raum (Multireferenz)

**Aktiver Raum** zeigt alle aktiven Orbitale mit ihrer Besetzung. Am sichersten ist die ORCA-Ausgabe derselben Geometrie. Ohne sie zählen die gebrochenen Besetzungen der Molden-Datei, dann fehlen aktive Orbitale mit genau 2 oder 0 Elektronen.

Mittelung und Gewichte bei State-Averaged CASSCF liest Elucida nicht. Ergänze sie selbst im Text.

### Multireferenz-Ergebnisse (ORCA)

Öffne unter „⋯“ **Multireferenz** und wähle unter **Ergebnis** Methode und Block (CASSCF, SC-NEVPT2, QD-SC-NEVPT2, SORCI). Aus **Singulett**, **Triplett** und **Vorzeichen** entsteht ΔE_ST mit angezeigter Gleichung. In die SI kommt ein Block nur mit dem Schalter **In die SI** auf der Ergebnisseite.

CASSCF wird aus ORCA 5.0, 6 und 7.0 gelesen, NEVPT2 und SORCI aus ORCA 6. Bei einer Mittelung über mehrere Zustände steht das an der Besetzungstabelle.

### Energieprofil

Ein Energieprofil vergleicht mehrere Verbindungen. Du erstellst es deshalb in einem Reaktionspfad des Projekts unter **Computerchemie**, nicht im DFT-Tab.

- Jede Spezies (Opt/Freq) bekommt Label, Schritt und Pfad.
- Unter **Energie** wählst du **Größe** (ΔG, ΔH, ΔE), **Einheit** und **Bezug**, die Stufe mit dem Wert 0.
- **Einzelpunkte laden** setzt eine höhere Methode ein. Zugeordnet wird über Atome und Koordinaten, nie über Dateinamen.
- **Rechnung addieren** macht aus einer Stufe eine Summe, mit Anzahl je Rechnung.
- **IRC hinzufügen …** zeigt ORCA-IRCs. Die Datei `<Name>_IRC_Full_trj.xyz` muss neben der Ausgabe liegen.
- Bei Multireferenz wählst du je Plateau **Methode** und **Zustand**.
- In ΔG und ΔH fehlt eine CASSCF- oder NEVPT2-Stufe ohne Frequenzrechnung, ihre Zelle in SI und CSV bleibt leer. In ΔE ist sie da. Für G und H lade die Rechnung als Einzelpunkt zu einer Geometrie mit Frequenzen.

### Zusammengesetzte Energien

1. Öffne unter „⋯“ **Zusammengesetzte Energien** (im Reaktionspfad ebenso).
2. Wähle die **Gleichung**: **Einzelpunkt + thermische Korrektur** oder **Zusätzlich Lösung minus Gasphase**.
3. Lade die Ausgaben der Einzelpunkte. Die Zuordnung kannst du je Rechnung ändern.
4. Im Profil wählst du unter **Energie** die zusammengesetzte Energie.

Eigene Summanden (Zahl von Hand) brauchen Name und Herkunft und sind überall markiert. Eine Differenz heißt nur dann ΔG_solv, wenn die Lösungsrechnung SMD nutzt.

### NICS

**Dateien:** Gaussian-NMR-Ausgaben mit Geisteratomen (Bq), zum Beispiel aus py.Aroma.

1. Öffne unter „⋯“ **NICS** und drück **Gaussian-NMR laden …**.
2. Trag unter **Methode der Geometrie** die Methode der Optimierung ein, sie steht nicht in der NMR-Ausgabe.
3. Lies Punkte und Scan auf der Seite **NICS** ab. Der Scan zeigt NICS schwarz und NICSzz rot.

**3D-NICS:** Liegen die Bq auf einem regelmäßigen Gitter, setzt Elucida auch mehrere Teilrechnungen zusammen. Du siehst zwei Isoflächen: entschirmt (Vorgabe +5 ppm, rot) und abgeschirmt (Vorgabe −15 ppm, blau). Isowert, Farbe und Deckkraft stellst du je Fläche ein. Sind Scan und Gitter geladen, wählst du unter **Abbildung**, was die Ansicht zeigt. Export und SI enthalten beide.

### ACID

Die Isofläche der Anisotropie der induzierten Stromdichte (ACID, Herges/Geuenich) mit den Pfeilen des AICD-Programms. Elucida rechnet davon nichts selbst.

**Vorher außerhalb von Elucida:**

1. Gaussian-NMR mit `NMR=CSGT IOp(10/93=1)` (alle Orbitale) oder `IOp(10/93=2)` (ausgewählte Orbitale) rechnen. Gaussian schreibt dann die Hilfsdatei `….txt`.
2. AICD mit POV-Ray-Eingabe starten, zum Beispiel `AICD --povrayinput -c -m 2 -s -b 0 0 1 rechnung.log`.

Optionen: `-m 2`/`4` mit Pfeilen, `-b` Richtung des Magnetfelds, `-l` Isowert, `-p` Gitterpunkte, `-s` geglättete Fläche, `--maxarrowlength` lässt lange Pfeile weg.

**In Elucida:**

1. Öffne unter „⋯“ **ACID** und drück **ACID-Dateien laden …**.
2. Wähle `Isoober.inc` aus dem Ordner `<Name>.d`. `Molekuel.inc` aus demselben Ordner kommt mit.
3. Lade dazu die Gaussian-Ausgabe der CSGT-Rechnung und fülle **Methode der Geometrie** aus.
4. Passe Fläche (**Farbe**, **Deckkraft**) und Pfeile (**Größe**, **Pfeildichte**, **Magnetfeld B**) an.

**Ablesen:** Zeigt B zum Betrachter, läuft ein diatroper Ringstrom im Uhrzeigersinn, ein paratroper gegen ihn. Elucida ordnet das nicht selbst zu.

Statt AICD geht auch ein Gaussian-Cube mit dem ACID-Skalarfeld: nur die Fläche, ohne Pfeile.

### NBO

**Datei:** Ausgabe von ORCA 6 oder 7.0 mit NBO-7.0-Analyse (`! … NBO` und ein `%nbo`-Block mit `NBOKEYLIST`).

1. Öffne unter „⋯“ **NBO** und drück **NBO-Ausgabe laden …**.
2. Wähle unter **Atome** und **Bindungen**, was im Bild steht. **Schwelle**, **Elemente** und **Nachkommastellen** stellst du dort ein.
3. Lies die Seiten ab: Resonanzstrukturen, NPA, NBO-Liste, E(2), NRT, Wiberg, SI-Text.

Was erscheint, hängt von den Schlüsselwörtern ab:

| Du möchtest | Das ist nötig |
|---|---|
| NPA und NBO-Liste | immer da |
| E(2) | Standardanalyse zweiter Ordnung |
| NRT-Bindungsordnungen und -Gewichte | `NRT` |
| gezeichnete Resonanzstrukturen | `NRTCML`, und `<FILE>-nrt.cml` neben der Ausgabe |
| Wiberg-Indizes | `BNDIDX`, z. B. `NBOKEYLIST = "$NBO NBO BNDIDX NRT NRTCML $END"` |

**Offenschalig** (Dubletts, zum Beispiel Radikalkationen): Unter **Atome** gibt es die Spindichte, unter **Spin** wählst du gesamt, α oder β.

### Aromatizität (HOMA) aus der Rechnung

Wie im X-Ray-Tab, aus der berechneten Geometrie. Gibt es eine NICS-Rechnung derselben Geometrie mit Bq über einer Ringmitte, stehen NICS(0), NICS(1) und NICS(1)zz in derselben Zeile.

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| „Rechnung nicht normal beendet …“ | abgebrochen oder Datei unvollständig | Rechnung wiederholen oder vollständige Datei laden |
| „Imaginäre Frequenzen …“ | kein Minimum, H und G gelten nicht für ein Minimum | Geometrie neu optimieren; beim Übergangszustand ist eine erwartet |
| „3D-NICS: … Fehlen Teilrechnungen?“ | das Gitter ist unvollständig | alle Teile gemeinsam laden |
| „Die Datei nennt kein HOMO …“ | gebrochene oder unbekannte Besetzung | Bereich über **Nummern** wählen |
| „Lösungsmittel doppelt gezählt …“ | der Einzelpunkt enthält es schon | anderen Summanden oder Gleichung wählen |
| NBO-Datei abgelehnt | andere NBO-Version, Gaussian/GENNBO oder Multiplizität ab 3 | ORCA 6 oder 7.0 mit NBO 7.0 verwenden |

*Konventionen, Leseregeln und Formeln: [Wie Elucida rechnet](methods.de.md#dft-tab).*

## Cluster-Anbindung

Im Projekt unter **Computerchemie** steht die Cluster-Ansicht neben den Reaktionspfaden. Sie zeigt laufende und fertige Rechnungen und holt Ergebnisse. Bei offenem Pfad führt die Statuskarte in der Pfadliste (☰) dorthin. Sie funktioniert mit jedem Linux-Server mit Login per SSH-Schlüssel.

### Was Elucida auf dem Server darf

- Elucida ruft nur das `ssh` deines Systems auf und liest weder Schlüssel noch Passwörter.
- Auf dem Server laufen nur `squeue`, `sacct`, `find` und `cat`. Jobs starten oder abbrechen geht nicht, freie Befehle gibt es nicht.
- Auf den Server kommt nur dein **öffentlicher** Schlüssel. Der private bleibt auf deinem Rechner.
- Unbekannte Server übernimmt Elucida nie von selbst.
- Host, Benutzer und Ordner stehen nur in den lokalen Einstellungen, nie im Projekt.

### Voraussetzungen

- **Server:** Linux, Login per SSH-Schlüssel. Ein zweiter Faktor bei jedem Login geht nicht, weil Elucida im Hintergrund abfragt.
- **Jobliste:** Slurm mit `squeue` und `sacct`. Ohne Slurm oder ohne Accounting meldet die Abfrage einen Fehler. **Ordner zeigen** und **Ergebnisse holen** gehen trotzdem, den Ordner trägst du dann von Hand ein.
- **Eigener Rechner:** OpenSSH. macOS und Linux bringen es mit, unter Windows 10/11 ist es das optionale Feature „OpenSSH-Client“.
- PuTTY und Pageant nutzt Elucida nicht. Ein PuTTY-Schlüssel (`.ppk`) muss erst ins OpenSSH-Format.

### Einmal einrichten

1. Schlüssel erzeugen, falls du noch keinen hast (mit Passphrase):

   ```bash
   ssh-keygen -t ed25519
   ```

2. Den **öffentlichen** Schlüssel (`~/.ssh/id_ed25519.pub`) auf dem Server hinterlegen, wie es dein Rechenzentrum vorgibt: über Portal oder Antrag, sonst mit `ssh-copy-id benutzer@host`.
3. Einmal im Terminal einloggen und den Fingerabdruck des Servers bestätigen:

   ```bash
   ssh benutzer@host
   ```

4. Schlüssel in den Agenten laden, damit keine Passphrase mehr abgefragt wird.
   - macOS: `ssh-add --apple-use-keychain ~/.ssh/id_ed25519`. Damit das einen Neustart übersteht, in `~/.ssh/config`:

     ```
     Host *
       UseKeychain yes
       AddKeysToAgent yes
     ```

   - Windows: PowerShell als Administrator, danach `ssh-add` als normaler Benutzer:

     ```powershell
     Get-Service ssh-agent | Set-Service -StartupType Automatic
     Start-Service ssh-agent
     ```

   - Linux: `ssh-add` in der Desktop-Sitzung, aus der du Elucida startest.
5. Prüfen. Zeigt der Befehl zwei Slurm-Versionen ohne Rückfrage, klappt es auch aus Elucida:

   ```bash
   ssh -o BatchMode=yes benutzer@host "squeue --version && sacct --version"
   ```

6. In Elucida die Cluster-Ansicht öffnen und unter **Zugang** Host und Benutzer eintragen. Braucht der Server VPN, muss es laufen.

Als Host geht auch ein Name aus `~/.ssh/config`. Dort stehen dann zum Beispiel `Port`, `IdentityFile` oder `ProxyJump`.

### Jobs überwachen und Ergebnisse holen

1. Wähle einen Job, oder trag den Ordner ein, und drück **Ordner zeigen**.
2. Hake die Dateien an. `.out` und `.xyz` sind vorgewählt.
3. Wähle das **Ziel**, eine Verbindung oder einen Reaktionspfad.
4. Drück **Ergebnisse holen**.

Ausgaben und xyz werden im Ziel als Rechnung eingetragen, alles andere liegt in `data/dft`. `.gbw` und `.hess` werden nicht angeboten.

### Abfragen und Meldungen

- Solange die App offen ist, fragt sie alle 2 Minuten ab (Windows: alle 15 Minuten). **Aktualisieren** fragt sofort ab.
- Fertige Jobs werden auch in anderen Tabs gemeldet. Ist Elucida nicht im Vordergrund, kommt eine Mitteilung des Systems (**Fertige Jobs melden** unter **Zugang**).
- Beendete Jobs stehen 7 Tage lang in der Liste.
- Unter macOS und Linux bleibt die Verbindung nach der letzten Abfrage 3 Minuten offen (`~/.ssh/elucida-…`), das entlastet den Login-Knoten.
- Unter Windows ist jede Abfrage ein neuer Login, deshalb der längere Abstand.
- `sacct` läuft nur beim Start, bei **Aktualisieren** und wenn sich die Jobliste ändert.

### Wenn es nicht klappt

Die Meldung von `ssh` steht unten in der Cluster-Ansicht. Lehnt der Server den Login ab, hält Elucida die automatische Abfrage an, denn manche Rechenzentren sperren die IP nach wenigen Fehlversuchen. Nach dem Beheben geht es mit **Aktualisieren** weiter.

| Meldung | Ursache und Lösung |
|---|---|
| `Host key verification failed` | Server noch nicht bestätigt: Schritt 3. Hat sich sein Schlüssel geändert, erst beim Rechenzentrum nachfragen, dann `ssh-keygen -R host`. |
| `Permission denied (publickey)` | Schlüssel nicht im Agenten (`ssh-add -l` zeigt ihn nicht: Schritt 4) oder nicht auf dem Server hinterlegt. |
| Zeitüberschreitung, `Could not resolve hostname` | Server nicht erreichbar: VPN oder Netz prüfen. |
| `command not found` bei `squeue` oder `sacct` | Kein Slurm auf dem Server: Ordner von Hand eintragen. |
| Dateien fehlen, solange der Job läuft | Der Job rechnet in einem lokalen Ordner des Rechenknotens (`/scratch`). Elucida sieht nur gemeinsame Ordner, die Ergebnisse kommen erst, wenn der Job sie zurückkopiert hat. |
| `find: -printf …` | Kein GNU-`find` auf dem Server, er ist also kein Linux-System. |
| „… kam unvollständig an und wurde nicht übernommen.“ | Übertragung abgebrochen: noch einmal holen. |

## Weitere-Tab

Hier kommen fertige Abbildungen aus anderen Programmen in die SI, zum Beispiel eine eigene Auftragung. Elucida verändert sie nicht.

<p align="center"><img src="screenshots/other_dark_de.png" width="800" alt="Weitere-Tab mit einer fremden Abbildung"></p>

**Dateien:** PDF, SVG und PNG.

### In vier Schritten in die SI

1. **Abbildung laden.** Klick auf **Dateien**.
2. **Unterschrift eintragen.** Ein Klick oben auf den Dateinamen öffnet oder schließt die Karte. Schreib die **Unterschrift** auf Englisch wie die übrigen. „Figure Sn:“ setzt der Export davor.
3. **Kapitel wählen.** Unter **Kapitel** nimmst du ein vorhandenes SI-Kapitel oder **Neue Überschrift …**. Eine eigene Überschrift wird in der Gesamt-SI ein eigenes Kapitel am Ende.
4. **SI exportieren.** Die Abbildungen stehen in der Word-Datei wie alle anderen zu zweit auf einer Seite.

Das Seitenverhältnis bleibt wie in der Datei. Ins Datenpaket kommen diese Abbildungen nicht.

### Reihenfolge ändern oder entfernen

- Zieh die Dateinamen oben in die gewünschte Reihenfolge.
- **Abbildung entfernen** steht unten in der Karte.
- **⋯** neben **Dateien** leert den ganzen Tab.

## Erscheinungsbild

Hier steht, wie die Oberfläche aufgebaut ist und wie du sie bedienst und anpasst. Design, dunkler Canvas, Oberflächengröße und Grafikkarte ändern nie die exportierten Abbildungen.

### Aufbau eines Tabs

Über jedem Tab liegen zwei Leisten. Ganz oben stehen der Pfad zur Verbindung, Rückgängig, Wiederholen, der Ordner, die Knöpfe für das Design und **Exportieren** (**Strg+E**). Darunter wählst du den Tab, nach Gebieten geordnet.

Im Tab selbst findest du meist diese Bereiche:

| Bereich | Wo | Was du dort tust |
|---|---|---|
| Messungen | oben links | eine Messung anklicken; **Dateien** lädt neue |
| Ergebnisse in Kürze | oben rechts | die wichtigsten Zahlen ablesen |
| Umschalter **Abbildung**, **Ergebnisse**, **SI-Text** | ganz rechts daneben | die Ansicht wechseln |
| Abbildung | Mitte | ansehen, Elemente anklicken und ziehen |
| Themenleiste | unter der Abbildung | ein Thema wählen, etwa **Achsen**, **Texte** oder **Schrift** |
| Karte | rechts | das gewählte Thema einstellen |
| **⋯** | am Ende der Themenleiste | Seltenes, **Vorlagen**, **Zurücksetzen** |

- Ein leerer Tab zeigt eine Anleitung. Leiste und Karte erscheinen mit der ersten Datei.
- Ein Klick auf ein Element im Bild führt direkt zu seiner Einstellung.
- Der Weitere-Tab hat keine Themenleiste.
- Seiten mit nur einem Thema haben ebenfalls keine. Die Befehle von **⋯** stehen dann unten in der Karte.
- Ist auf einer solchen Seite die Karte zu, öffnet sie ein Knopf oben neben dem Umschalter wieder.
- Nennt dieses Handbuch eine Karte, ist das Thema oder die Karte dazu gemeint.
- Listen sortierst du um, indem du eine Zeile ziehst.

### Kurven ablesen und wählen

Fährst du über eine Kurve, steht neben dem nächsten Messpunkt sein Wert. Bei Messungen ist es immer ein gemessener Punkt, nie ein Wert dazwischen. Ist die Kurve normiert, korrigiert, geglättet oder verschoben, steht darunter, was geändert wurde, und wo möglich der Wert aus der Datei. Fits, Simulationen und berechnete Spektren sind als berechnet bezeichnet, ausgewertete Punkte (z. B. Peakströme gegen die Scanrate) als ausgewertet. Ein Klick wählt die Kurve: Sie ist in der Vorschau hervorgehoben, ihre Zeile in der Karte markiert, und oben in der Karte stehen Wert und Befehle für diese Stelle. Jeder Befehl ist ein Rückgängig-Schritt. Esc oder ein Klick neben die Kurven hebt die Auswahl auf.

| Tab | an der gewählten Stelle |
|---|---|
| UV-Vis | Bande beschriften oder entfernen, Wellenlänge für die Auswertung |
| IR + Raman | Bande in die Liste aufnehmen (Lage des Maximums), ausblenden, entfernen |
| CV | Paar hier auswerten oder entfernen, Basislinie, als Referenz |
| HPLC, TGA, DSC | Peak bzw. Stufe: erst Anfang, dann Ende anklicken; Grenze hierher; Basislinie für den Onset |
| SEC | Spektrum hervorheben, Bande beschriften, Anfangs- und Endfarbe |
| Fluoreszenz | Maximum in diesem Bereich (±20 nm) |
| Kinetik | Verlauf bei dieser Wellenlänge, Spektrum auslassen |
| H-Cell | ersten bzw. abgebrochenen letzten Zyklus auslassen |
| EPR | g-Wert an dieser Stelle beschriften |

In HRMS zeigt die Maus *m/z* und Intensität jedes Strichs. NMR hat seine eigene Bedienung im Spektrum.

### Ergebnisse und Text übernehmen

**SI-Text** enthält Bildunterschrift und Methodentext zum Kopieren. Größen stehen wie im Satz: Formelzeichen kursiv, Indizes tief, Einheiten steil mit negativem Exponenten (mg mL⁻¹, mV s⁻¹).

### Achsenbereich und Teilung ändern

Im Thema **Achsen** bedeutet **Auto**: Der Bereich gilt für die ganzen Daten. Eine Eingabe legt eigene Grenzen fest. Ein geleertes Feld stellt wieder auf automatisch.

- Bereich und Schritt gelten für die gezeigte Größe. mT/G und Zeiteinheiten werden umgerechnet, andere Größen merken sich ihren eigenen Bereich.
- Höchstens 50 Teilstriche je Achse. Ein kleinerer Schritt wird mit Hinweis abgelehnt.

### Darstellung als Vorlage speichern

**⋯ → Vorlagen** speichert die Darstellung eines Tabs für andere Verbindungen. Dateien, Auswertung und Bildunterschrift gehören nicht dazu. Auch ältere Vorlagen ändern beim Laden nur die Darstellung.

### Zurücksetzen oder Tab leeren

Unter **⋯ → Zurücksetzen** wählst du, was zurückgesetzt wird:

- **Layout zurücksetzen:** nur die Lage von Labels, Inset und Bildern.
- **Darstellung zurücksetzen:** nur das Aussehen. Messangaben, Bildunterschrift und Exportgröße bleiben.
- **Tab leeren (Daten und Einstellungen):** alle geladenen Dateien aus dem Tab entfernen und die Einstellungen auf Standard setzen.

Beim Leeren bleiben die Dateien im Ordner der Verbindung. **Strg+Z** holt alles in einem Schritt zurück. In Synthese, NMR und Weitere steht **Tab leeren** direkt unter **⋯**, ohne die anderen Einträge zum Zurücksetzen.

Im Tab **Verbindung** bleibt beim Leeren nur der Name. Summenformel und Struktur fehlen danach in allen Tabs, ε-Serien behalten ihre Molmasse.

Der Zeichner (Struktur, in der Synthese das Schema) öffnet danach eine leere Zeichnung. Die bisherige Datei bleibt unverändert in `structures/`, Rückgängig zeigt sie wieder.

### Hell, dunkel, hoher Kontrast

Elucida folgt dem Modus des Systems. Unter **Format → Erscheinungsbild** wählst du dauerhaft **hell**, **dunkel** oder **hoher Kontrast**. Der Mond- oder Sonnen-Knopf oben schaltet hell und dunkel um; sein Symbol zeigt den aktuellen Zustand.

**hoher Kontrast** zeigt Text und Ränder deutlich stärker, hell oder dunkel wie im System.

### Abbildung auf Schwarz ansehen

Der Knopf **Canvas dunkel** / **Canvas hell** oben schaltet um (auch **Format → Zeichenfläche**). Dunkel zeigt Diagramme, Vorschauen und Editoren auf reinem Schwarz. Das betrifft nur den Bildschirm, nie Exporte, gespeicherte Dateien oder die SI.

- Farbtöne bleiben (Rot bleibt Rot), dunkle Farben werden aufgehellt.
- Küvetten- und Fluoreszenzfotos behalten ihre Farben. Achsen, Text, Kurven und Strukturen folgen dem dunklen Canvas.
- Moleküle, Orbitale und Isoflächen behalten Farben und Beleuchtung.

### Schrift und Knöpfe vergrößern

**Format → Oberflächengröße** bietet 100–150 % und gilt nur auf diesem Rechner, erst nach einem Neustart. **Jetzt neu starten** in der Einblendung speichert und öffnet dieselbe Verbindung im selben Tab wieder.

Von der Projektseite kommst du auf das Projekt zurück, von der Übersicht auf die Übersicht. Ein offener Vergleich oder Reaktionspfad kommt nicht wieder.

### 3D-Ansichten und Grafikkarte

**Format → 3D-Ansichten über die Grafikkarte** ist an und gilt nur auf diesem Rechner. Die Grafikkarte rechnet dann in der Vorschau die Orbitalflächen (DFT, NTO, 3D-NICS, EPR-Spindichte, ACID aus einem Cube).

- Beim Drehen und Zoomen zeichnet sie im IboView-Stil und als Kugel-Stab-Modell auch die Atome.
- Nur wenn es sonst stockt, sinkt die Auflösung in kleinen Stufen. Nach dem Loslassen ist sie sofort wieder voll.
- Export, SI, Word und die Vorschaubilder im Tab **Export** rechnen immer ohne Grafikkarte. So sind die Pixel auf jedem Rechner gleich.

### Mit der Tastatur bedienen

**Tab** und **Umschalt+Tab** gehen von Element zu Element. In Umschaltern, Tabellen und bei den Kacheln unter **Export** wählen die Pfeiltasten.

| Taste | Wirkung |
|---|---|
| **Strg+Pfeil** links oder rechts | gewählte Messung umordnen |
| **F6** | zu einer Meldung springen |
| **Esc** | Karte schließen |

Alle Kürzel stehen unter **Hilfe → Maus und Tastenkürzel …**.

### Elemente ohne Maus verschieben

1. Geh mit **Tab** zur Abbildung.
2. Wähle mit **Bild ab** das nächste Element.
3. Verschiebe es mit den Pfeiltasten, mit **Umschalt** in großen Schritten.
4. **Enter** öffnet seine Karte.

Unter **Texte** stehen dieselben Angaben als Zahlen (x und y in Prozent der Achsen). **Position automatisch wählen** macht das Verschieben rückgängig. **Text hinzufügen** setzt einen eigenen Text ins Bild.

Verschobene Elemente bleiben bei einer neuen Bildgröße an ihrem Platz. **Layout zurücksetzen** ordnet sie wieder automatisch.

### Kurvenfarben für Farbsehschwäche

**Format → Kurvenfarben → Geprüft für Farbsehschwäche** gilt für neue Kurven dieser Verbindung. **Auf vorhandene Kurven anwenden** stellt auch die vorhandenen um. Selbst gewählte Farben bleiben, **Rückgängig** nimmt die Umstellung zurück.

Sind alle acht Farben vergeben, bekommt die nächste Kurve im TD-DFT-Tab und in Vergleichen eine andere Linienart.

### Große Dateien und Orbitale

Dateien ab etwa 1.5 MB lädt Elucida im Hintergrund. Eine Anzeige sagt, was läuft, mit **Abbrechen**. Öffnest du vorher eine andere Verbindung, leg die Datei dort noch einmal ab.

- Bei Molden-Dateien erscheint zuerst das Molekül, dann das Orbital, zuletzt die Bindungsordnungen. Bis dahin richten sich die Bindungen nach dem Abstand.
- Ein abgebrochenes Orbital wählst du in der Liste neu.
- ORCA-`.gbw` wandelst du in ihrem Ordner mit `orca_2mkl name -molden` um und legst dann `name.molden.input` ab.
- Bei gebrochenen Besetzungen (CASSCF) nennt die Liste die Besetzung n statt HOMO/LUMO.

### Atomlabels und Atome wählen (X-Ray, DFT)

Mit Orbital und ab 100 Atomen sind die Atomlabels in der Vorschau zunächst aus. Zum Verschieben klickst du ein Label an (orange) und ziehst es. Ziehen über einem nicht gewählten Label dreht das Molekül.

Unter **Messen** gibst du im Feld **Atome** zwei Namen für einen Abstand ein, drei für einen Winkel oder vier für eine Torsion, zum Beispiel „C1, N2“.

### Meldungen nachlesen

**Hilfe → Protokoll …** zeigt alle Meldungen.

## Abbildungsgröße für Word

Die Größe stellst du unter **⋯ → Größe** ein. Die Abbildung wird genau in dieser Größe gebaut, Schrift, Linien und Layout passen sich an.

| Auswahl | Ergebnis |
|---|---|
| **Halbe A4-Seite** (Standard) | 16 × 11 cm; zwei Abbildungen mit einzeiliger Unterschrift passen bei Word-Standardrändern auf eine A4-Seite |
| **Eigene Größe** | **Breite** und **Höhe** in cm, z. B. für eine Vorlage mit anderen Rändern |
| **Eng zugeschnitten** | größeres Format ohne Rand |

### In Word einfügen

1. **Einfügen → Bilder** und die SVG-Datei wählen.
2. Rechtsklick auf das Bild → **Beschriftung einfügen**.

SVG funktioniert in Word 2019, 2021 und Microsoft 365. Ältere Versionen brauchen das PNG (600 dpi).

In PDF und SVG bleibt die Struktur eine Vektorgrafik. Text steht im SVG als Pfade: Er sieht überall gleich aus, lässt sich in Word aber nicht bearbeiten.

### Zweite x-Achse

Im Thema **Achsen**, x-Achse, zeigt **Zweite Achse** oben Energie (eV) oder Wellenzahl (10³ cm⁻¹). Die Intensitäten ändern sich dabei nicht.

## Schrift und Rahmen

Schrift und Rahmen stellst du im Thema **Schrift** ein. **Format → Schrift und Rahmen …** öffnet es im offenen Tab.

### Für alle Tabs oder nur für einen

Jede Änderung gilt sofort für alle Tabs. Mit dem Schalter **Nur dieser Tab** bekommt der Tab ein eigenes Format. Es beginnt als Kopie des Standards. Schaltest du ihn aus, gilt wieder der Standard.

Alles wird in der Verbindung gespeichert und lässt sich rückgängig machen. Die Karte zeigt nur, was der Tab im Bild hat (z. B. keine Symbolschrift in CV, keine Rahmen in X-Ray).

### Was du einstellen kannst

| Einstellung | Wirkung |
|---|---|
| **Textschrift**, **Symbolschrift** | Schriftarten |
| **λ, ε in Symbolschrift** | λ und ε wie in Origin in der Symbolschrift (Standard: Times New Roman) |
| **Größe Achsentitel**, **Größe Achsenzahlen**, **Größe Legende** | in pt; leer = **Automatisch**, aus der Bildgröße |
| **Labelgröße**, **Beschriftungen fett**, **Beschriftungen kursiv**, **Labelfarbe** | die Labels der Banden und Peaks |
| **Plot geschlossen** | Rahmen auch oben und rechts, wie in Origin (Standard) |
| **Rahmen um die Struktur** | abgerundeter Rahmen um die Strukturformel |
| **Achsenlinien** | Breite von Achsen, Rahmen und Strichen in pt; **Auto** = wie gezeichnet |

**Auf Standard zurücksetzen** stellt die Vorgaben wieder her.

- Die automatische Größe ist bei der Standardgröße 16 pt für Achsentitel und 14 pt für Achsenzahlen. Seit 2.0.1 ist das kleiner als vorher (21 und 16 pt), auch in vorhandenen Verbindungen. Die alten Werte kannst du hier eintragen.
- Eigene Größen gelten in Vorschau, Export und Word-SI. Das ε-Inset behält seine eigenen Größen.
- In X-Ray gelten sie für das PXRD, in DFT für IRC und NICS-Scan.

### Kurvenbreite und feste Farben

Im Thema **Kurven** steht die **Linienbreite**. Sie gilt wie die Schrift für alle Tabs oder nur für diesen, in Vorschau, Export und Word. X-Ray, DFT und Weitere haben sie nicht. Bei SEC steht auch die Linienbreite im Thema **Spektren**.

Feste Farben für Kurven ohne Messungsliste stehen ebenfalls dort, bei SEC im Thema **Spektren**:

- SEC: Start und Ende
- H-Cell: Laden, Entladen und CE
- HRMS: gemessen und berechnet
- EPR: Fitkurven
- HPLC: Peakflächen

Farben je Messung stellst du weiter in den Messungslisten ein. Ein ausgegrauter Farbknopf hat im gezeigten Bild keine Wirkung, der Tooltip nennt den Grund.

## Beschriftungen im Bild

Im Thema **Texte**, Karte **Beschriftungen im Bild**, blendest du Labels aus, änderst ihren Text oder setzt eigene. Die Tabelle zeigt die Labels der gezeigten Abbildung.

Die Karte gibt es in UV-Vis (ε, je Serie), TD-DFT, Kinetik, Fluoreszenz, HRMS, IR + EA, CV, SEC, H-Cell und EPR. Dazu kommen eigene NMR-Spektren (1D und 2D), CV-Stapel und Spektren im Vergleich sowie das Energieprofil mit seiner y-Achse.

Auch feste Texte sind Zeilen der Tabelle: Achsentitel, Zweitachsen, Legende, Farbskala, Inset-Köpfe und -Achsen, Tabellenköpfe. Bei eigenen NMR-Spektren sind es Achsentitel und Titel; Spurnamen haben ihr eigenes Feld.

### Label ausblenden

Schalte das Label in der Tabelle aus. Es fehlt dann nur in der Abbildung und in allen Exporten. Tabelle, SI-Zeile, Excel und Methodentext behalten den Wert.

Das ist etwas anderes als eine abgewählte Bande in UV-Vis (ε) oder IR: Die fällt auch aus der SI-Zeile.

### Eigenen Text eintragen

1. Wähle die Zeile in der Tabelle.
2. Ändere den Text im Feld darunter. Die Knöpfe setzen fett, kursiv, tief und hoch, **Ω** fügt griechische Buchstaben und Sonderzeichen ein. Eine Syntax brauchst du nicht.
3. Der Text gilt 0.6 s nach der letzten Änderung und beim Verlassen des Felds.

- Bei Achsentiteln, Legende und anderen festen Texten steht der gezeigte Text schon im Feld. Das Bild zeigt danach genau das Feld.
- Griechische Buchstaben folgen dort der Einstellung **λ, ε in Symbolschrift**.
- Tief- und Hochgestelltes steht aufrecht. Kursiv ist nur, was du kursiv setzt. Ein getipptes `$` bleibt ein `$`.
- Leer oder gleich dem automatischen Text heißt: kein eigener Text.
- Eigene Texte stehen orange in der Tabelle, der Tooltip zeigt den automatischen Text.

### Direkt im Bild ändern

Rechtsklick auf ein Label bietet **Text bearbeiten**, **Im Bild ausblenden** und **Zurücksetzen**.

### Zurücksetzen

**Zurücksetzen** bringt den automatischen Text zurück und blendet das Label wieder ein. **Alle zurücksetzen** wirkt nur auf die gezeigte Ansicht. **Darstellung zurücksetzen** und Vorlagen lassen eigene Texte in Ruhe. Jede Änderung ist ein Rückgängig-Schritt.

### Eigene Labels setzen

Rechtsklick auf eine freie Stelle der Vorschau → **Label hier einfügen**. Den Text schreibst du im Feld unter der Tabelle. Ziehen verschiebt das Label, die Lage gilt für jede Exportgröße.

- Entfernen: Rechtsklick → **Label entfernen**, oder **Zurücksetzen** bei gewählter Zeile.
- **Eigene Labels entfernen** löscht alle.
- Sie stehen in allen Exporten (PDF, SVG, PNG, Word, PowerPoint, Abbildung kopieren), nie in Bildunterschrift oder Methodentext.
- Automatische Labels weichen ihnen aus.
- Sie gehören zur gezeigten Ansicht (z. B. H-Cell Kapazität oder Potential, IR oder Raman).
- Die SEC-Heatmap hat keine Labels.

### Wenn etwas markiert ist

| Hinweis | Bedeutung | Was hilft |
|---|---|---|
| „Label … hat einen eigenen Text und weicht von Tabelle/SI ab“ (unter der Vorschau) | dein Text trägt eine andere Zahl; Tabelle, SI, Excel und Bildunterschrift benutzen den berechneten Wert | Text prüfen oder **Zurücksetzen** |
| Zeile „… · nicht im Bild“ | das Element ist aus, die Daten sind andere oder der automatische Text hat sich geändert | **Übernehmen** oder **Zurücksetzen** |

Woran ein eigener Text hängt:

- Banden, Peaks und Massen (ε, SEC, IR, HRMS): am Wert. Ändert er sich durch Basislinie oder Peaksuche, gilt der alte Text nicht mehr.
- CV-Paare, H-Cell-Zyklen, Fluoreszenzmaxima: Der Text bleibt, der Hinweis zeigt die Abweichung.
- EPR: an Name und Lage aus dem Feld **Labels**.

## Hinweise zu CDXML

### Exakt wie in ChemDraw

Leg einen SVG-, PDF- oder PNG-Export mit gleichem Namen neben die CDXML. Er gilt nur, solange er nicht älter ist als die CDXML. Sonst zeigte er die alte Zeichnung: Elucida zeichnet dann aus der CDXML und weist darauf hin. Exportiere neu.

### Ohne Export

Elucida zeichnet die Struktur aus den CDXML-Koordinaten: Bindungen, Labels wie geschrieben (Abkürzungen wie TMS oder Dipp bleiben), Pfeile und Texte von Reaktionsschemata. Die Schrift ist Helvetica mit den Maßen von Arial.

Enthält die Datei etwas, das diese Zeichnung nicht kann (eingebettete Bilder, Klammern, gebogene Pfeile …), zeichnet RDKit neu, mit Hinweis.

### Molmasse

- Die Molmasse ist die Summe aller Fragmente, Gegenionen zählen mit.
- Lassen sich Abkürzungen wie Dipp oder Mes nicht auflösen, wird **keine** Molmasse gesetzt und eine Warnung angezeigt. Trag sie dann von Hand ein.

### .cdx-Dateien

Strukturen werden aus `.cdxml` gelesen. Speichere binäre `.cdx` in ChemDraw als `.cdxml`. Eine `.cdx` neben einem Syntheseschema dient nur dem bearbeitbaren Objekt in Word und PowerPoint.

## Unterstützte Daten

Unbekannte Varianten lehnt Elucida ab, statt zu raten.

| Tab | Dateien | Grenzen und Hinweise |
|---|---|---|
| Verbindung, Strukturen | ChemDraw CDXML; Zeichnungen aus dem Programm; SVG, PDF, PNG, JPG, TIFF als Strukturbild; Fotos u. a. als HEIC, JPG, PNG, TIFF | Summenformel und Molmasse aus CDXML |
| Synthese | Schema als CDXML, SVG, PDF oder PNG | gleichnamige `.cdx` für das bearbeitbare Objekt in Word und PowerPoint, falls der Zeicheneditor die CDXML nicht vollständig lesen kann, `.emf` für eine scharfe Vorschau in Word |
| NMR | Bruker TopSpin (Ordner), `.mnova`-Dokumente, MestReNova-Export als SVG oder EMF, MNova-Bericht (Text); DOSY-Messungen aus TopSpin (`ser` mit `difflist`) | aus `.mnova` nur 1D-Spektren mit Rohdaten |
| IR + EA | Bruker OPUS (`.0`, `.1` …) und OPUS-PDF mit Peakbeschriftung; JCAMP-DX; Text (zwei Spalten), auch für Raman; EA-Bericht als PDF, Bild oder Text (`C [%]: …`) | JCAMP-DX ohne NTUPLES und Peaktabellen |
| HRMS | Bericht als `.docx` oder PDF; Bruker-Rohdaten (`.d` mit analysis.baf); mzML 1.1 | aus `.d` nur Linienspektren; mzML ohne numpress |
| HPLC + TGA | Textexporte von LabSolutions, ChemStation, Chromeleon, Empower (`.arw`), NETZSCH, TA Instruments, Mettler-Toledo, PerkinElmer (TGA); Berichte als PDF, Bild oder ChemStation-Text (`*_Report.TXT`) | andere Textdateien über die Spaltenwahl |
| UV-Vis (ε), Kinetik | Cary-CSV/TXT, Cary WinUV `.DSW`/`.BSW` | mehrere Dateien bilden einen Datensatz |
| TD-DFT | die UV-Vis-Formate oben; ORCA (4–7.0, auch SOC) und Gaussian; ORCA-ESD (`.spectrum`); SEC-Serien | |
| Fluoreszenz | Cary Eclipse CSV und `.FBSW`; Abklingkurven als Text | Anregungswellenlänge aus den Metadaten; keine Herstellerformate für Abklingkurven |
| CV | Gamry `.DTA`, EC-Lab `.mpt`, CH Instruments, Autolab NOVA, PSTrace | andere Textdateien über die Spaltenwahl |
| SEC | Spektren aus B&W Tek BWSpec, Potential aus Gamry `.DTA` | |
| H-Cell | Gamry-Laden/Entladen (`.DTA` mit Ordner CHARGE_DISCHARGE); Elektrolyse als Strom-Zeit-Messung | |
| EPR | Bruker BES3T (`.dsc`/`.DTA`, auch 2D), WinEPR (`.par`/`.spc`), Magnettech-MS400-Text, EasySpin-Simulationen; Rechnungen aus ORCA oder Gaussian | |
| X-Ray | CIF (Olex2/SHELXL, CCDC); Pulverdiffraktogramme als `.xrdml`, `.xy`, `.xye` oder Text (2θ, Intensität) | mehrere `data_`-Blöcke je Datei möglich |
| DFT | `.xyz` (auch Trajektorien); ORCA 5.0 (CASSCF), 6 und 7.0 (`.out`, auch UTF-16); Gaussian `.log`; Molden und Cube; NBO; AICD (`.inc`) | NBO nur geschlossenschalig, geprüft mit 7.0.10 über ORCA 6.0.0 |
| Weitere | PDF, SVG, PNG | unverändert in die SI |

## Probleme

| Problem | Was hilft |
|---|---|
| Elucida ist abgestürzt | die Datei `crash.log` ansehen (Ordner unten) |
| „Fehler beim Zeichnen“ | Details unter **Hilfe → Protokoll …** |
| das System warnt beim ersten Start, oder das Aktualisieren geht nicht | siehe [Herunterladen und starten](#herunterladen-und-starten) |
| 3D-Ansicht nutzt die Grafikkarte nicht | Elucida rechnet ohne sie, der Grund steht im Protokoll. Brach ein Start dabei ab, bleibt sie aus, bis du **3D-Ansichten über die Grafikkarte** wieder einschaltest |
| `.gbw` lässt sich nicht laden | mit `orca_2mkl name -molden` umwandeln |
| eine Datei fehlt nach dem Wechsel der Verbindung | dort noch einmal ablegen |
| keine Molmasse aus der CDXML | Molmasse von Hand eintragen |
| Struktur sieht anders aus als in ChemDraw | den Export neben der CDXML neu erzeugen |

`crash.log` liegt hier:

- Windows: `%LOCALAPPDATA%\Elucida`
- macOS: `~/Library/Application Support/Elucida`
- Linux: `~/.local/share/Elucida`

Ordner früherer Versionen (`Spectravolt`, `UVVisTool`) werden beim ersten Start automatisch umbenannt.

**Selbsttest:** `Elucida --selftest <ordner>` prüft alle Tabs (Einlesen, Auswertung, Abbildungen, SI- und Datenexport) und schreibt `selftest_report.txt`.

---

## Für Betreuer: Bauen und veröffentlichen

GitHub Actions (`.github/workflows/build.yml`) baut die Apps für Windows, macOS (Apple Silicon und Intel) und Linux. Jede gebaute App durchläuft dort einen Rauchtest.

### Neue Version veröffentlichen

1. `APP_VERSION` in `elucida/__init__.py` erhöhen.
2. `CHANGELOG.md` und `CHANGELOG.de.md` ergänzen. Daraus entstehen Titel und Text des Releases. Bei sichtbaren Änderungen auch beide Handbücher anpassen.
3. Selbsttest laufen lassen, committen und auf `main` pushen.
4. **Prüflauf:** Actions → „Build Elucida“ → „Run workflow“, beide Felder leer. Er baut alle Pakete und führt den vollen Selbsttest aus dem Quelltext aus (Windows, Linux, macOS Apple Silicon).
5. **Release:** Ist der Prüflauf grün, denselben Ablauf auf `main` noch einmal starten. `release` = `vX.Y.Z`, `from_run` = Nummer des Prüflaufs aus seiner Adresse (`…/actions/runs/<Nummer>`).

Mit `from_run` werden genau die geprüften Pakete veröffentlicht, ohne neu zu bauen. Der Lauf bricht ab, wenn:

- der Prüflauf nicht grün ist,
- er einen anderen Commit gebaut hat als den, der veröffentlicht würde,
- seine Pakete abgelaufen sind (nach 14 Tagen),
- das Tag nicht zu `APP_VERSION` passt.

Auf der Kommandozeile:

```bash
gh workflow run build.yml --ref main
gh workflow run build.yml --ref main -f release=vX.Y.Z -f from_run=<Nummer>
```

- Ohne `from_run` baut der Release-Lauf neu, ohne den vollen Selbsttest. Dasselbe gilt für ein gepushtes Tag `vX.Y.Z`.
- Zufällige Fehler wiederholst du mit `gh run rerun <id> --failed`.
- Für einen **Testbuild ohne Release** genügt der Prüflauf. Die Pakete liegen unten im Lauf unter „Artifacts“.

### Lokal bauen

Du brauchst Python 3.12 und Node.js 22 oder neuer. `tools/build_drawing.py` lädt einmal den Zeicheneditor und prüft feste Prüfsummen. `tools/build_nmr.py` baut die NMR-Seite; fehlt sie oder ist sie veraltet, bricht der Build ab.

```bash
pip install -r requirements.txt pyinstaller
python tools/build_drawing.py
python tools/build_nmr.py
python Elucida.py                      # direkt aus dem Quellcode starten (oder: python -m elucida)
python Elucida.py --selftest out       # Selbsttest
python tools/build.py                  # App bauen → dist/
```

**Ohne GUI:** `python -m elucida.core.uvvis messung.csv` wertet mit Standardeinstellungen aus.

### Aufbau des Quelltexts

| Datei | Inhalt |
|---|---|
| `Elucida.py` | Startdatei (auch Einstieg für PyInstaller) |
| `elucida/app/` | Hauptfenster, Verbindungs- und Projektordner, Texte, Erscheinungsbild, Update, Beispiele |
| `elucida/core/` | Auswertung und Abbildungen |
| `elucida/tabs/` | die Module der Tabs |
| `elucida/formats/` | Leser der Messdateien, ChemDraw-Zeichnung, OLE-Objekte für Word |
| `elucida/si/` | SI-Zeilen und Word-Schreiber, Excel-Report |
| `elucida/exchange/` | Messdatenpakete (ZIP) |
| `elucida/selftest.py` | Selbsttest (läuft auch in der gebauten App) |
| `tools/` | Build, Release Notes, Programmsymbol, README-Screenshots |

**Datenschutz:** Die `.gitignore` schließt Messdateien und Fotos (u. a. CSV, DSW/BSW, CDXML, HEIC) aus, damit keine unveröffentlichten Daten im Repository landen.

## Lizenz

Elucida steht unter der **GNU Affero General Public License v3.0** (siehe `LICENSE`). Es gibt keine Gewährleistung.

Die App enthält Bestandteile anderer unter ihren eigenen Lizenzen. Die Übersicht steht auch in `THIRD-PARTY-NOTICES.md`.

| Bestandteil | Lizenz |
|---|---|
| PySide6/Qt | LGPL-3.0 |
| PyMuPDF | AGPL-3.0 |
| RDKit, NumPy | BSD-3-Clause |
| matplotlib | Matplotlib License |
| Pillow | MIT-CMU |
| pillow-heif | BSD-3-Clause, enthält libheif (LGPL-3.0) |
| OpenCV | Apache-2.0 |
| ONNX Runtime, PyYAML, openpyxl, pyclipper, colorlog, six | MIT |
| PyObjC (macOS) | MIT |
| olefile | BSD-2-Clause |
| RapidOCR, Texterkennungsmodelle von PaddleOCR | Apache-2.0 |
| Shapely | BSD-3-Clause |
| OmegaConf, mit ANTLR-Laufzeit | BSD-3-Clause |
| Requests | Apache-2.0 |
| tqdm | MPL-2.0 und MIT |

**Zeicheneditor:** [ReShiki](https://github.com/Ameyanagi/ReShiki) (© Ameyanagi und Mitwirkende, MIT oder Apache-2.0, unverändert). Er enthält Teile aus RDKit (BSD-3-Clause), OPSIN (MIT), InChI, der NMR-Datenbank nmrshiftdb2 (eigene Datenbanklizenz) und weiteren, gelistet in `assets/reshiki/licenses/` der App.

ReShiki läuft in Qt WebEngine/Chromium (LGPL-3.0 u. a.). Technik und Update: `docs/drawing-editor.md`.

**NMR-Auswertungsseite:** Teile von [openNMR](https://github.com/jonathandip/openNMR) (MIT oder Apache-2.0), Svelte (MIT), clsx (MIT) und Symbole von Lucide (ISC). Lizenztexte in `assets/opennmr/` der App.

**Schrift der Oberfläche:** Inter (SIL Open Font License 1.1, Text in `assets/licenses/Inter.txt`).

**Leser für .DSW/.BSW** in `elucida/formats/parseuv_lite/`: aus parseuv 1.0.4 (© 2026 Ricardo J. Fernández-Terán, BSD-3-Clause, siehe `parseuv_lite/LICENSE`).

**Freistellung:** Das ISNet-Modell (Apache-2.0) wird beim ersten Gebrauch aus dem rembg-Projekt heruntergeladen und ist nicht Teil dieses Repositorys.
