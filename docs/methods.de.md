[English](methods.en.md) | **Deutsch** · [Handbuch](manual.de.md) · [Übersicht](../README.de.md)

# Wie Elucida rechnet

Formeln, Schwellen, Regeln beim Einlesen, Literatur und geprüfte Genauigkeit, nach Tabs geordnet. Zum Nachschlagen; wie man die Tabs bedient, steht im [Handbuch](manual.de.md).

## Herunterladen und starten

### Ablauf eines Updates

- Die automatische Suche läuft höchstens einmal in 24 Stunden und bleibt bei Fehlern (z. B. offline) still. Die Suche über das Hilfe-Menü meldet auch Fehler.
- Das Paket kommt per https nur aus den Releases des Elucida-Repositorys. Seine SHA-256-Prüfsumme muss stimmen.
- Während eines Exports oder einer Rechnung wird nicht neu gestartet. Vorher speichert Elucida.
- Startet die neue Version nicht, kommt die bisherige zurück. Läuft die neue eine Minute, wird die alte entfernt.
- Die App ersetzt sich nur, wenn ihr Programmordner wie ein entpacktes Release aussieht und keine fremden Dateien enthält.

### Ältere Versionen und Namen

Elucida hieß früher Spectravolt, davor UVVisTool. Verbindungen, Einstellungen und heruntergeladene Daten werden automatisch übernommen. Versionen vor 1.0 (gezählt bis 2.7.1) bieten 1.0 nicht als Update an: einmal von Hand herunterladen.

Das tar.gz und das AppImage brauchen glibc 2.35 oder neuer.

## Verbindungen, Projekte, Export

### Ordner einer Verbindung

```
S2/
  project.elucida        Einstellungen (Pfade relativ zum Ordner)
  SI/                    Word-Dateien und SI-Texte: S2_SI.docx, S2_NMR.docx, S2_UV-Vis_methods.txt …
  figures/               Abbildungen (PDF/SVG/PNG): S2_CV.pdf, S2_X-ray.svg, <Serie>_UV-Vis.png …
  tables/                Tabellen und Datendateien: S2_CV_results.csv, S2_DFT_tables.xlsx, <Serie>_UV-Vis_report.xlsx, xyz …
  data/nmr/ data/cv/ …   Kopien der Messdaten, ein Ordner je Analytik
  structures/            ChemDraw-Strukturen (mit ihren Exporten), Schemata, Fotos
  .elucida/              Zwischenbilder für Word, Cache, Sicherung (versteckt)
```

- Geladene Dateien werden nach `data/<Analytik>/` oder `structures/` kopiert. ChemDraw-Exporte mit gleichem Namen wie eine CDXML kommen mit. Dateien, die schon in der Verbindung liegen, werden nicht erneut kopiert.
- Dateinamen der Exporte beginnen mit dem Namen der Verbindung, ohne ihn mit dem Ordnernamen. Ordner entstehen erst, wenn etwas hineinkommt.
- Beim Öffnen entsteht die Sicherung `.elucida/project.elucida.bak`.
- Ordner älterer Versionen (`project.uvvis`) öffnen wie bisher und werden als `project.elucida` gespeichert. Der Dateiname bleibt aus Verträglichkeit „project“.
- Ordner aus Versionen vor 2.1 (`data/`, `images/`, `exports/`) behalten ihre Dateien. Neues kommt in den neuen Aufbau.
- `publication.elucida` hält die Reihenfolge der Verbindungen, die Angaben und die SI-Texte des Projekts.

### Erkennung beim Ablegen

| Datei | Ziel |
|---|---|
| CIF | X-Ray |
| SVG aus MestReNova, MNova-Dokument, TopSpin-Ordner | NMR |
| xyz, Ausgaben von ORCA und Gaussian, Molden, Cube | DFT |
| MS-Bericht (.docx), Bruker-.d, mzML | HRMS |
| OPUS, JCAMP-DX | IR + EA |
| PDF | nur auf dem Tab HRMS oder IR + EA (bzw. HPLC + TGA) |
| SEC-Spektren | SEC |
| Gamry-.DTA | CV oder H-Cell |
| Bruker-.DTA/.DSC | EPR |
| HPLC/GC, TGA/DSC | HPLC + TGA |
| Textdateien mit Zahlenspalten, Cary-Dateien | nach Inhalt (Spaltenköpfe, Einheiten, Probennamen, Zeiten) |

- Sagt eine Datei es nicht eindeutig, fragt Elucida „Welche Messung ist das?“. Der Dateiname entscheidet nie über die Messart.
- Auf dem Tab UV-Vis-Kinetik abgelegte Messdaten bleiben dort.
- Auf dem Tab Fluoreszenz wählst du Absorption oder Emission selbst in der Karte.
- ORCA-.gbw ist nicht lesbar; Elucida nennt den Befehl für die Molden-Datei.

### Tabellen und Kurvendaten

- Jede Ergebnistabelle einer rechten Seite (Ergebnisse, Zusammenfassungen, Prüfungen) ist auch eine Datei.
- **CSV:** `tables/<Verbindung>_<Tab>_<Tabelle>.csv`, z. B. `S3_H-Cell_summary.csv`. Komma als Trennzeichen, Punkt als Dezimalzeichen, UTF-8 mit BOM.
- **CSV-Köpfe:** englisch als `Name [Einheit]`. Einheiten wie `M^-1 cm^-1`, Indizes und Hochzahlen als `_` und `^`. Griechische Buchstaben, Å und ° bleiben, Minus ist das einfache Zeichen.
- **CSV-Werte:** volle Rohwerte. Gerundet wird nur am Bildschirm, im Bild und in Word.
- **Excel:** `tables/<Verbindung>_<Tab>_tables.xlsx`, ein Blatt je Tabelle mit den Zahlen des Bildschirms, als Zahlen mit passendem Format.
- **Ausnahmen:** `<Serie>_UV-Vis_report.xlsx` bleibt wie er ist (Spektren im Blatt „Spektren“). X-Ray schreibt in sein eigenes `…_tables.xlsx`.
- **Blatt „data“:** Kurvendaten (`…_data.csv`, `…_decay.csv`, `…_sticks.csv`, `…_pxrd_calculated.csv`, NICS-Scan) mit denselben Spalten und Rohwerten. Ein Tab mit Kurven ohne Ergebnistabelle bekommt nur dieses Blatt.
- **`…_data.csv`:** TD-DFT, UV-Vis-Kinetik, Fluoreszenz, CV, SEC und EPR schreiben genau die gezeichneten Kurven, ein x/y-Spaltenpaar je Kurve, ohne Stapelversatz.
- **Kopieren:** Word erhält eine Dreilinien-Tabelle mit typografischem Minus, Excel Zahlen mit Dezimalpunkt. Das Ziel entscheidet.

### Überschreiben, Papierkorb und gesperrte Dateien

- Exporte in den Verbindungsordner überschreiben gleichnamige Dateien. Ist eine Zieldatei geöffnet, wird nichts gespeichert.
- In einen fremden Ordner (Schnellauswertung) gilt: Die gleichnamige Datei kommt in den Papierkorb. Geht das nicht, bekommt der Export einen freien Namen (`…_2`).
- Schreibt ein vollständiger Export eines Tabs eine Datei nicht mehr (z. B. `…_results.csv` nach Umstellen der Kinetik auf Titration), kommt die alte in den Papierkorb und wird gemeldet.
- Das betrifft nur Dateien, die Exporte dieser Verbindung selbst schrieben (Liste in `.elucida/exports.json`). Einzeln gewählte Dateien, Schnellauswertungen und unvollständige Exporte entfernen nichts.
- Die Exportmeldung zählt je Ordner (`SI/ 1 · figures/ 3 · tables/ 4`) und bietet **tables/ öffnen**.
- Entfernte Dateien liegen bis zum Schließen der Verbindung in `.elucida/removed`, danach im Papierkorb. Braucht ein anderer Eintrag dieselbe Datei, bleibt sie.
- Ist eine Datei der Verbindung in einem anderen Programm geöffnet, wird beim Entfernen oder Verschieben nichts geändert.
- Auf ein anderes Laufwerk kopiert Elucida, prüft die Kopie und legt das Original in den Papierkorb.
- Wurde die Projektdatei außerhalb geändert, bleibt die nicht gewählte Fassung als `project.elucida.<Zeit>.bak` in `.elucida`.

### Weitere Verbindungsfunktionen

- **Datei → Verbindung als Kopie speichern …** legt eine vollständige Kopie an.
- Verbindungen aus älteren Versionen ohne Projekt werden beim Öffnen zum Zuordnen angeboten. Der Ordner wird dafür in den Projektordner verschoben.
- Die Suche durchsucht auch Literatur, Projekt, Probennummer und Laborkürzel aus Dateinamen und Vorschriften.
- **Substanz übrig** lässt fehlende Analytik gelb statt rot erscheinen.
- Ändert eine Karte eine Seite, die nicht offen ist (z. B. NICS-Abbildung, Lebensdauer, Hyperfein), nennt sie den Reiter. Er bekommt bis zum Ansehen einen Punkt.
- In den Tabs einer Verbindung behalten Standardwerte, Vorlagen, Rückgängig, Sprache und Design Seite und Bildlaufposition (im Vergleich noch nicht).
- Reaktionspfade: Profile sind standardmäßig maßstäblich. Eine schematische Darstellung muss man ausdrücklich wählen, sie steht dann in Abbildung und SI. Energien werden nie bearbeitet.

### Checkliste

- Gezählt wird, was in der Projektdatei eingetragen ist.
- Pflicht: ¹H, ¹³C, 2D-NMR, HRMS, IR, m.p. Bei literaturbekannten Verbindungen nur ¹H und ¹³C.
- **Öl** zählt als Schmelzpunkt und ergibt in der SI „m.p. <25 °C“.
- Elementaranalyse, UV-Vis und X-Ray werden angezeigt, sind aber nicht Pflicht.

### Datenpakete

- Je Verbindung ein Zip, z. B. `3b.zip` mit `3b/NMR/1H/10/` (TopSpin-Experimente vollständig), `NMR/HSQC + HMBC/12/`, `IR/`, `MS/` (Bericht, Bruker-.d), `UV-Vis/`, `Fluorescence/`, `CV/<Lösungsmittel>/`, `SEC/`, `EPR/`. Ebenso HPLC, TGA/DSC, H-Cell und PXRD, wenn vorhanden.
- DFT und die Abbildungen/SI aus Elucida sind wahlweise. X-Ray (CCDC) und Synthese gehören nicht hinein.
- Die Dateiauswahl wird je Verbindung gemerkt.
- Laborkürzel werden in Datei- und Ordnernamen durch die Verbindung (`3b`) ersetzt, im Inhalt durch „Compound 3b“. Beides ist änderbar.
- Datum und Uhrzeit werden in Textdateien gelöscht (CSV, Gamry-DTA, EPR, TopSpin-Parameter, -Titel und -Prüfprotokoll), im MS-Bericht (Text, Ersteller, Datum, Beschriftungen der Spektren) und in OPUS-Dateien (gleiche Länge).
- Messwerte (FID, ser, Spektren) bleiben bytegleich. PDF, MNova und Bruker-.d bleiben unverändert; enthaltene Kürzel nennt das Protokoll.
- Projektweit: je Verbindung ein Zip, alle DFT-Rechnungen in `CompChem.zip`, dazu `README.txt` aus den Angaben und der Lizenztext (CC BY 4.0 oder CC0), standardmäßig in `datapack/`. Ein Kürzel gehört zur Verbindung, in deren Dateinamen es steht.

### FID for Publication

- Zusätzliches `FID for Publication.zip`: je Verbindung ein Ordner, darin je NMR-Experiment ein Ordner nach Art (1H, 13C, DEPT135, HSQC …; ein zweites gleicher Art `_2`).
- Inhalt: das ganze TopSpin-Experiment (fid/ser, Parameter), die Struktur als MolFile und `NMR_parameters.txt` (Pulsprogramm, Lösungsmittel, Frequenz, Temperatur, Gerät, Probenkopf, TopSpin-Version aus acqus).
- Nur im NMR-Tab zugeordnete Experimente, als Kopien. Kürzel und Datum werden wie oben ersetzt.

### Data Availability Statement

- Enthält Repository und DOI/Link (ohne Link die DOI des Datensatzes), CCDC-Nummern aus den X-Ray-Angaben (jede einzeln, Standardsatz von CCDC/FIZ), den Hinweis auf „FID for Publication“, sobald geschrieben, und Freitext.
- Nur eingetragene Bausteine erscheinen.

### Gesamt-SI

- Titelseite, Inhaltsverzeichnis und Kapitel in dieser Reihenfolge: Materials and Methods, Synthetic Procedures and Characterization Data, NMR Spectra, IR and Mass Spectra (Vorgabe aus), Chromatography and Thermal Analysis, UV-Vis Spectroscopy, EPR Spectroscopy, Cyclic Voltammetry, Spectroelectrochemistry, H-Cell Cycling, X-Ray Characterization Data, Computational Section.
- Leere Kapitel fallen weg. Gruppen werden zu Unterkapiteln von Synthese und NMR (2.1, 2.2 …).
- Verbindungen stehen in Projektreihenfolge, Abbildungen zwei je Seite und fortlaufend nummeriert, Kristalldaten in gemeinsamen Tabellen.
- Titel des Artikels kursiv setzen mit `<i>…</i>`.
- Die Bezeichner gelten für Unterschriften und Verweise („see Figure S3“ wird „see Supplementary Figure 3“; „Figure 3“ des Artikels bleibt).
- Inhaltsverzeichnis mit geschätzten Seitenzahlen. Word aktualisiert beim Öffnen, ONLYOFFICE über „Inhaltsverzeichnis aktualisieren“.

| Vorlage | Titelblatt | Bezeichnung |
|---|---|---|
| Gruppe | „Supplementary Materials for“ | Figure S1: |
| Wiley | „Supporting Information for“ | Figure S1. |
| ACS | „Supporting Information for“, Seiten S1, S2 … | Figure S1. |
| RSC | „Supplementary Information for“ | Fig. S1 |
| Nature | „Supplementary Information for“ | Supplementary Figure 1 \| |

Nur Titelblatt, Bezeichnungen und Seitenzahlen unterscheiden sich. Kapitel, Schrift und Seitenaufteilung bleiben gleich. Angewandte verlangt ein Inhaltsverzeichnis am Anfang, JOC eines mit Seitenzahlen. Die SI einer einzelnen Verbindung bleibt im Stil der Gruppe.

## Reaktionspfad

### Summen und Vergleichbarkeit

Eine Stufe kann die Summe mehrerer Rechnungen sein. Atome und Ladung müssen über den ganzen Pfad gleich sein. Ändert sich die Teilchenzahl, nennt die Bildunterschrift den Standardzustand.

### Konformere

**Tiefstes G** nimmt nur das günstigste Konformer. **Boltzmann** rechnet G = −RT ln Σ g exp(−G_i/RT) über alle. Die Entartung g ist 1, solange nichts eingetragen ist.

Die Summe gibt es nur für G. Sie setzt unterscheidbare Konformere mit gleichen Atomen, gleicher Ladung, Multiplizität, Methode, Temperatur, gleichem Druck, gleichen Bindungen und gleich vielen imaginären Frequenzen voraus. Dieselbe Geometrie darf nicht zweimal vorkommen; gleichwertige Konformere trägst du über die Entartung ein. Passt etwas nicht, gibt es keinen Wert, und unter dem Bild steht der Grund.

Unterschrift, Methodentext und die Seite **Konformere** (alle Werte und Anteile) nennen den gewählten Weg.

### Einzelpunkte

Mit Einzelpunkten gilt: Energie des Einzelpunkts plus thermische Korrektur der Frequenzrechnung. Zugeordnet wird nur eine Stufe mit derselben Geometrie (Atome und Koordinaten ± 0.02 Å).

### Barrieren

Der Wert eines Pfeils ist die Differenz der ungerundeten Stufen. Welche Stufe ein Übergangszustand ist, entscheidest du mit dem gewählten Zeichen; das Programm tut es nicht.

### Strukturen

Beim Übernehmen aus einer Verbindung kommt die Struktur mit, wenn die Rechnung genau dieses Molekül ist (gleiche Atome und Bindungen). Sonst gibt es nur einen Vorschlag. Stimmt nur die Summenformel, bittet Elucida um Prüfung: Ein Übergangszustand hat die Formel seines Edukts. Alle Strukturen haben dieselbe Bindungslänge.

### SI und ältere Pfade

Das Diagramm steht immer in der SI des Projekts, ebenso die Gleichung zusammengesetzter Energien mit allen Summanden. Ist eine Zeichenfläche vorhanden, steht sie als Bild in der SI.

Pfade aus früheren Versionen öffnen sich mit ihrer Zeichenfläche. Sie bleiben unverändert, bis du etwas änderst. Eine entfernte Zeichenfläche bleibt als Datei erhalten; **Frei zeichnen** holt sie zurück.

## Vergleich (Projekt)

### Der Stand einer Verbindung

Beim Speichern legt jede Verbindung einen kleinen Stand in `.elucida/compare.json` ab: ausgedünnte Kurven und Werte als Text, genau wie im Tab. λ und ε sind ganzzahlig wie in der Tabelle des ε-Tabs, E½ und ΔE_p wie in den CV-Ergebnissen, g hat vier Stellen.

Der Vergleich liest nur diese Stände und öffnet keine Verbindung. Ein Stand fehlt z. B., wenn ein Tab in der Sitzung nicht geöffnet war oder die Verbindung aus einer älteren Version stammt. **Aktualisieren** öffnet die betroffenen Verbindungen nacheinander kurz und schreibt ihn neu.

**Frühere Regel** heißt: Die Werte gelten weiter, eine neuere Fassung würde sie anders auswerten. **Neu auswerten** erneuert den Stand. Fehlen Rohdateien, bleibt der letzte Stand.

NMR braucht keinen Stand: Gerechnet wird wie im NMR-Tab aus den gespeicherten Einstellungen.

Die Vergleiche selbst stehen in `publication.elucida`.

### CV-Stapel

- Verbindungen auf einer anderen Referenzskala als die erste werden nicht gezeigt, nie umgerechnet.
- Der Stand enthält die ersten zehn Zyklen und den ausgewerteten. Zahlen am Peak gibt es nur für den ausgewerteten.
- Die Zahl am Peak kommt aus den Ergebnissen des CV-Tabs.
- Reicht der Abstand für die Zahl zwischen zwei Kurven nicht, rücken sie dort etwas weiter auseinander.
- Die y-Achse hat keine Zahlen. Ein Pfeil zeigt die Messrichtung.
- Maßstabsbalken (z. B. „5 µA“): einer für alle, bei Normierung oder eigenen Faktoren je Kurve einer in ihrer Farbe, immer mit gemessenem Strom.
- Normierung und Faktoren nennt die Bildunterschrift.
- Gehören mehrere Kurven zu einer Verbindung, steht ihre Struktur einmal und schwarz im Bild.
- Die Unterschrift entsteht aus Lösungsmittel, Leitsalz, Konzentration und Vorschub: gleiche Angaben einmal, verschiedene je Verbindung.

### Spektren

- UV-Vis (ε) nimmt dieselbe Messung und Basislinie wie der TD-DFT-Tab. Emission ist normiert wie im Fluoreszenz-Tab, zusammen mit UV-Vis gestrichelt.
- Ein Legendeneintrag je Verbindung. Strukturen stehen am höchsten Punkt der eigenen Kurve, gestapelt rechts über der eigenen Grundlinie.
- **Normierung [nm]:** Eine Verbindung ohne Bande im Bereich wird nicht gezeigt. Die Unterschrift nennt den Bereich.
- IR: Die Wellenzahl fällt nach rechts. Eine Verbindung mit der anderen Darstellung wird nie umgerechnet.
- EPR: **Frequenz angleichen** skaliert wie im EPR-Tab auf eine Referenzfrequenz (B·ν_ref/ν). EPR (g) trägt gegen g = hν/(µ_B·B) auf.
- SEC nimmt das Endspektrum des SEC-Tabs, TD-DFT die Rechnung des TD-DFT-Tabs. Ein SEC-Rohsignal wird nicht gezeigt.

Alles, was nicht passt, steht als Hinweis unter dem Bild.

### NMR gestapelt

- Spektren mit anderer Bezugssubstanz der δ-Skala als das erste werden nicht gezeigt.
- Der ppm-Bereich wird je Kern gemerkt.
- **Abstand** zählt in Vielfachen des höchsten Signals.
- Skaliert wird auf den höchsten Betrag im gezeigten oder gewählten Bereich. Er muss über 6σ des Rauschens liegen.
- **Ohne Lösungsmittelsignal** nimmt nur die einzelnen Linien des Restsignals aus, nicht das ganze Muster. Ein Signal der Verbindung dazwischen bleibt. Ist das Lösungsmittel nicht erkannt, sagt das ein Hinweis.
- **Achse unterbrechen** schneidet das breiteste Stück zwischen zwei Signalen aus und lässt an beiden Enden 15 % der Lücke als Grundlinie. Ohne zwei Signale oder bei einer Lücke unter 5 % des Bereichs ist es das mittlere Drittel.
- Alle Teilbereiche einer unterbrochenen Achse haben denselben Maßstab. Überlappende oder aneinanderstoßende werden zusammengefasst.
- Bei unterbrochener Achse zählen für die Skalierung nur die gezeigten Bereiche.
- Ein Spektrum ohne Signal über dem Rauschen wird bei eingeschalteter Skalierung nicht gezeigt.
- Unterschrift und Methodentext nennen Bereiche und Faktoren. CSV und Excel behalten alle Punkte unskaliert, der Faktor steht im Spaltenkopf.

### Tabelle

**Aus den Tabs** bietet diese Werte:

- Verbindung und Synthese: Summenformel, Molmasse, Schmelzpunkt, Ausbeute [%].
- Spektroskopie: UV-Vis (λ_max, ε, Lösungsmittel), Fluoreszenz (λ_abs, λ_em, Stokes), EPR (g, Kopplungen, D, |E/D|), HRMS (Ion, m/z berechnet und gefunden, Δ [ppm]), Kinetik (λ, verbleibend [%], t½).
- Elektrochemie: CV (E½, E_pa, E_pc, ΔE_p je Redoxpaar, Referenz), SEC (scheinbares E½, Referenz), H-Zelle (Q_theo, Entladekapazität erster und letzter Zyklus, Erhalt, mittlere CE, Zyklen, Dauer).
- Struktur und Rechnung: X-Ray, DFT (Methode, E(el), G, HOMO, LUMO), TD-DFT (λ, f, E des stärksten Übergangs).

- HRMS-Δ über 5 ppm ist markiert.
- X-Ray: jeder im X-Ray-Tab gewählte Parameter mit Standardabweichung aus der CIF. Eine Spalte je Atomlabels, z. B. „C6–C7 / Å“, gefüllt bei allen Verbindungen mit denselben Labels. Dazu Raumgruppe und Kristallsystem.
- IR- und NMR-Toleranz: Vorgabe IR ±15 cm⁻¹, ¹H ±0.5 ppm, andere Kerne ±2 ppm. Ohne Treffer bleibt die Zelle leer.
- Hat eine Verbindung mehrere Strukturen oder Rechnungen, wählst du sie in der Karte der Verbindung. Vorgabe ist die erste.
- Eigene Größen stehen im Kopf als „Größe / Einheit“.

### Zusammenstellung

Alle Felder haben dieselbe Schriftgröße und Linienstärke. **Gemeinsame x-Achse** gilt für untereinander stehende Felder mit derselben x-Größe und Referenz; die Zahlen stehen nur unten. Der Export ist durchgehend Vektorgrafik, dazu je Feld eine CSV. Die Unterschrift setzt sich aus denen der Felder zusammen.

### Schnellvergleich

Nicht Erkanntes wird nie geraten. Gründe sind z. B. unbekanntes Format, UV-Vis ohne Konzentrationen (damit ohne ε) oder H-Zelle ohne den Ordner `CHARGE_DISCHARGE/`. Ein PDF kann HRMS-Bericht oder IR-Spektrum sein; dann wählst du.

### Gesamt-SI

Aufgenommene Vergleiche stehen nach den Verbindungen im gewählten Kapitel, mit fortlaufend „Figure Sn“ bzw. „Table Sn“. Vorgabe des Kapitels: CV-Stapel → Cyclic Voltammetry, NMR → NMR Spectra, Spektren je nach Inhalt UV-Vis, IR oder EPR, Tabelle → eigene Überschrift am Ende wie im Tab **Weitere**. Vergleiche ohne aktuellen Stand nennt die Exportmeldung. Exporte überschreiben gleichnamige Dateien.

## Verbindung

### Summenformel und Molmasse

- Beide folgen der Zeichnung, Isotope wie D inklusive, solange du sie nicht von Hand änderst.
- Eine neue Zeichnung oder Formel setzt die Molmasse neu. Eine selbst eingetragene Molmasse bleibt stehen.
- Die Molmasse wird mit zwei Nachkommastellen geführt.
- UV-Vis (ε), Fluoreszenz, IR + EA und HRMS folgen der Verbindung. Eine Änderung ersetzt dort eingetragene Werte; eine ersetzte Molmasse wird gemeldet und ist rückgängig machbar.
- Im Tab UV-Vis (ε) wird nichts doppelt eingegeben: Neben der Molmasse öffnet **Ändern …** die Verbindung. Die Struktur lässt sich dort je Serie ausblenden.
- Jede Verbindung hat von Anfang an leere ChemDraw-Dateien: `structures/<Name>.cdxml` und `…_scheme.cdxml` (Dokumenteinstellungen ACS 1996).

### Salze und Ladungen

- Erkannte Gegenion-Beschriftungen: PF6, SbF6, AsF6, BF4, ClO4, OTf, NTf2, BArF, BPh4, OAc, OTs, NO3, HSO4, SO4, I3, N3, auch „[BArF4]−“. Die Ladung darf auch nur im Text stehen („Br−“).
- Eine Zahl vor dem Ladungszeichen ist nur beim einatomigen Ion die Ladung: Metall mit + („Fe2+“), O/S/Se/Te mit − („O2-“). Sonst ist sie ein Index („NH4+“, „BF4-“, „O2+“).
- „SO42-“ ist mehrdeutig und wird nur gemeldet. Eindeutig sind „SO4 2-“ (Leerzeichen), Hochstellung und „[SO4]2-“, auch in einer getippten Formel.
- Eine unbekannte Beschriftung wird genannt; Formel und Molmasse bleiben leer.

### Schmelzpunkt, Reinheit, interne Angaben

- Der Tab trägt die Nummer der SI, sonst die Laborbuch-Nr. Der Name steht im Fenstertitel.
- Der Schmelzpunkt beginnt den Charakterisierungsabsatz der SI.
- Der Reinheitssatz lautet z. B. „Purity was established by ¹H and ¹³C NMR spectroscopy and elemental analysis.“ (ACS, Angewandte). Ohne Angabe steht kein Satz.
- Vorschlag: Liegt die Elementaranalyse bei allen Elementen innerhalb 0.4 %, wird sie vorgeschlagen, sonst die Kerne ¹H/¹³C aus der NMR-Zeile. Ohne **Vorschlag übernehmen** wird nichts eingetragen.
- Die Laborbuch-Nr. steht in der Übersicht und wird von der Suche gefunden, nie in SI, Word oder Datenpaket. Die **Probennummer** wird mit **Substanz übrig** sichtbar.

## SI-Abschnitt (Word)

### Charakterisierungsabsatz

Aufbau: **m.p. …; IR …; HR-MS …; UV-Vis …; Elemental analysis …**. UV-Vis-Zeile: *λ*_max: 350 nm (*ε* = 12000 cm⁻¹ M⁻¹), … mit den Banden wie im Bild, aufsteigend, ε ganzzahlig. Zahl und Einheit verbinden geschützte Leerzeichen, Word trennt also nie „298 nm“ oder „ε = 8440“.

Danach folgen Kristalldaten-Tabelle, ausgewählte Parameter und Bildunterschriften aus dem X-Ray-Tab sowie die DFT-Rechnungen, jeweils in ihrem Kapitel.

### Abbildungen auf der Seite

Jedes Kapitel beginnt auf einer neuen Seite mit seinem Methodentext, die Daten folgen auf der nächsten. Ist der Text kürzer als 3 cm, stehen sie direkt darunter.

Die Abbildungen aller Tabs mit Daten (UV-Vis (ε) je Serie, IR, HR-MS, TD-DFT, UV-Vis-Kinetik, Fluoreszenz, CV, SEC, EPR) und die NMR-Spektren stehen zu zweit auf einer Seite. Passen Bild und Unterschrift nicht, werden beide verkleinert, das Seitenverhältnis bleibt. Unter einem längeren Text folgt noch eine Abbildung auf derselben Seite, solange sie mindestens 7 cm hoch bleibt.

Abbildungen sind höchstens 16 cm breit. Word-Datei und PDF entstehen aus demselben fertig gesetzten Inhalt; die Seiten im Inhaltsverzeichnis des PDFs sind die gedruckten.

### Unterschriften

UV-Vis: „UV-Vis spectra of **X** in THF, measured in 0.1 cm quartz cuvettes.“ Das Lösungsmittel steht unter „Auswertung“ im ε-Tab. CV, SEC und EPR nehmen Vorschub, iR-Kompensation, Referenz, Potentialbereich, Band, g und Kopplungen aus den Daten, Konzentration, Lösungsmittel, Leitsalz oder Spezies aus den Feldern der Seite **SI-Text**. Formeln stehen dort schon mit tiefgestellten Ziffern. Die Texte sind im Blocksatz.

### Methodentexte

Jeder Methodentext ist ein englischer Absatz mit genau den benutzten Auswerteschritten und Einstellungen, danach die Ergebnisse. Beispiele: ε mit Basislinienfenster, OLS-Modell, Cutoff, SE/95-%-KI; EPR mit Basislinienpolynom, Feldkalibrierung, S = ½-Fit, Kinetik. Beim Export wird derselbe Text als `…_methods.txt` geschrieben.

Der Aufbau-Text wird weder in der Verbindung noch im Repository gespeichert.

### Schrift

Die Schriftart gilt für die SI und alle Word-Exporte, Vorgabe Arial wie die SI der Gruppe. Die Größe bleibt 11 pt, weil „zwei Abbildungen je Seite“ mit dieser Zeilenhöhe rechnet. Word öffnet die Dateien im normalen Modus (Word 2013+).

### Was wo gespeichert wird

- Teile und Schrift merkt sich dieser Rechner.
- Die Auswahl der Abbildungen speichert die Verbindung; sie ist rückgängig zu machen und gilt auch für die Gesamt-SI.
- Eine Verbindung ohne eigene Auswahl übernimmt die frühere Auswahl dieses Rechners.
- Der Aufbau einer Verbindung steht in der Verbindung.
- Der Aufbau der Gesamt-SI steht in `si.elucida` im Projektordner; die Datei entsteht mit der ersten Änderung. Rückgängig gilt auf dieser Seite dem Aufbau.

### Gesamt-SI

Sie liest nur gespeicherte Dateien. Die Meldung nach **Datenpakete** nennt die Zahl der Dateien und, was je Verbindung abgewählt ist. Abgewählte Abbildungen fehlen dort wie in der Einzel-SI; beide Meldungen nennen sie, die Gesamt-SI je Verbindung. Zusätzlich nennt die Meldung nach dem Export der SI die Tabellen mit eigenem „In die SI“ (IR-Rechnung, Anregungen, NTO).

### Vorgaben der Verlage

Zu jeder Vorgabe steht, wann die Quelle gelesen wurde. Die Maße gelten nach den Quellen für Abbildungen im Haupttext. Der Bildstil ändert nur die Dateien von SI und Export. Die Datenregeln legen fest, ab wann HRMS und Elementaranalyse als Warnung erscheinen; Messwerte ändern sich nie.

Ein Projekt behält seine Werte, auch wenn die Vorgabe später geändert oder gelöscht wird. Größen und Schrift prüft die Karte erst nach dem Export der SI oder mit **Abbildungen jetzt prüfen**.

## Synthese-Tab

### Mengenprüfung

Angaben wie „(1.03 g, 5.00 mmol, 1.0 eq.)“ oder „(99%)“ werden mit der Reagenzientabelle verglichen: M oder Summenformel, Masse, Volumen, Konzentration, Dichte. Markiert wird, was mehr abweicht als die Rundung der angegebenen Stellen erlaubt.

Beschriftungen im Schema wie `NaBH4 (1,5 Äq.)` oder `Pd(PPh3)4 (5 mol%)` zählen als Äquivalente. Ausdrückliche Mengen haben Vorrang.

### Zeichnung und Dateien

Der Editor legt bis zu 20 frühere Stände in `structures/.editor-backups/` ab. Stammt eine Zeichnung aus einem anderen Programm, bleibt ihr letzter Stand dort dauerhaft als `…-original`. Die Zeichenfläche folgt dem Canvas-Knopf (hell oder dunkel, nur Anzeige); beim Umschalten beginnt der Rückgängig-Verlauf neu.

In die SI kommt nur die oberste Reaktion mit Bedingungen, im Vorschaubild wie in der eingebetteten CDX. Mit einer CDXML allein kann Word kein bearbeitbares Objekt anlegen, dafür braucht es die .cdx. Die Momentaufnahmen in `<Name>_structures/` öffnet ChemDraw auf jedem System.

## NMR-Tab

### Dateien lesen

- Der Kern eines MNova-SVG kommt aus der Achsenbeschriftung. Reihenfolge der Spektren: ¹H, ¹³C, übrige Kerne nach Massenzahl, dann 2D (COSY, HSQC, HMBC, NOESY …).
- Ein MNova-Text wird auch mit Dezimalkomma, mit „¹H NMR“ und ohne Punkt am Ende gelesen. Der Text im Feld bleibt, wie er ist. Nicht eindeutige Stellen nennt ein Hinweis.
- Die Temperatur ist 298 K, oder kommt aus `acqus` (mit Übersicht über Frequenz, O1P, Pulsprogramm, Scans).

### Bruker-Ordner

- Angenommen werden ein Experiment, ein Datensatz (10, 11, …) oder ein Ordner mit mehreren Datensätzen, per Ziehen auch eine einzelne Datei des Experiments (fid, ser, acqus …) oder sein pdata-Ordner.
- Jedes Experiment wird vollständig in die Verbindung kopiert, nach Art sortiert (`data/nmr/1H`, `13C`, `DEPT135`, `HSQC` …).
- Passt genau ein Experiment zu einem Spektrum, wird es zugeordnet (Parameter, Temperatur).
- Ein 1D-Ordner ohne passendes MNova-Spektrum wird ein eigenes Spektrum, nicht für die SI gewählt.
- Experimente, deren Verarbeitung nicht geprüft ist (z. B. anderes Fenster als EM, Linear Prediction), erscheinen als TopSpins 1r mit Meldung.

### MNova-Dokumente

- Die Datei liegt unverändert in `data/nmr/mnova`.
- Mit installiertem MNova exportiert MNova im Hintergrund eine Kopie. Jede Seite mit Spektrum wird `<Dokument>_<Seite>.svg` in `data/nmr/mnova/<Dokument>/`, MNovas Berichte liegen in `manifest.json`.
- Gleiche Spektrumobjekte einer Seite (Inset, Ausschnitt) sind ein Spektrum. Verschiedene werden genannt und ergeben keine Zeile.
- ¹H-Zeilen kommen nur aus dem Multiplettbericht. Andere Kerne: aus den Multipletts, sonst aus den Peaklabels. 2D kommt nie in die Zeile. Je Kern gilt der erste Bericht, weitere werden genannt.
- Die FIDs hängen als Rohdaten am einen passenden Spektrum. Die Quelle bleibt MNova, bis du die eigene Verarbeitung wählst; MNovas Referenzierung ist dann ein Vorschlag. FIDs ohne eindeutige Zuordnung bleiben als Ordner liegen (**Bruker-Ordner …** in der Karte des Spektrums).
- Ohne MNova, nach der Zeitgrenze oder bei einem Fehler (auch ein Pfad mit Komma) liest Elucida das Dokument selbst: jedes lesbare 1D-Spektrum mit FID wird ein eigenes Spektrum, 2D-Spektren und ungeprüfte MNova-Versionen werden genannt. Die Meldung nennt den Grund.
- Zusammen mit SVG-Dateien abgelegt, hängt ein Dokument nur seine FIDs an diese.
- Temperatur und Art eines 2D-Spektrums kommen aus den Aufnahmedaten im Dokument.
- **Neu einlesen** ordnet über die Messung zu (Aufnahmezeit und Originaldatei), nicht über die Seitenzahl. Temperatur, Lösungsmittel, Struktur und Zuordnung bleiben. Neue Seiten kommen dazu, gelöschte gehen aus der Liste. Ein Rückgängig-Schritt holt den alten Stand zurück.
- Legst du eine außerhalb geänderte Datei gleichen Namens erneut ab und sie enthält eine der Messungen, ersetzt sie die alte Fassung in der Liste (deren Datei bleibt).

### Verarbeitung eigener Spektren

- Das Spektrum wird aus dem FID gerechnet, die Phase kommt aus procs.
- **Basislinie:** Voreinstellung bei ¹H und ¹³C ist ein Polynom 5. Grades durch die signalfreien Punkte (Golotvin–Williams), wobei breite Signale (20 bis 500 Hz) als Lorentzlinien mitangepasst und nicht abgezogen werden.
- **Polynom 5. Grades** allein ist wie TopSpin ABSG 5 (an TopSpin geprüft) und nimmt breiten Signalen Fläche (bei 200 Hz rund 40 %).
- **Bernstein-Polynom 3. Grades** entspricht MNovas Vorgabe „Advised“ im Modell. MNovas Punktwahl ist nicht nachgebaut und nicht geprüft.
- **Breiten Untergrund abziehen** (andere Kerne) nimmt auch breite Signale mit.
- **Ohne TopSpin-Verarbeitung:** exponentielles Fenster 0.3 Hz (¹H, ¹⁹F) oder 1 Hz (andere Kerne), Auffüllen mit Nullen auf die nächste Zweierpotenz ab TD. Die Karte nennt das.
- Nach einer Änderung an Fenster, Phase, Basislinie, Referenz oder Kernzahl stehen bestätigte Signale auf „prüfen“ und werden erst nach erneutem Bestätigen gedruckt.
- Ältere Verbindungen mit Messungen, die nur als Rohdaten abgelegt sind: in der Karte **Rohdaten** **Als Spektrum** wählen.

### Phase und Referenz

- TopSpins Kalibrierung wird nie übernommen. Vorgeschlagen wird das Restsignal des Lösungsmittels (Fulmer 2010, ¹H und ¹³C).
- Die Phase aus procs ist zunächst „nicht bestätigt“ (bei ¹³C ist TopSpins Phase oft schlecht).
- **Phase automatisch** sucht die kleinste negative Fläche an den Signalen. Das gilt nur für Spektren mit positiven Signalen und ist ein Vorschlag, bei ¹³C oft nicht genau. Bei DEPT und APT gibt es keinen.
- Von Hand: linke Maustaste PHC0, rechte PHC1, ein Drehpunkt ist verschiebbar.
- DEPT: Das Lösungsmittel erscheint nicht, also kein Referenzvorschlag.
- Ist kein passendes Singulett allein, nennt Elucida Kandidaten; klick die richtige Spitze im Modus L an.
- **Unified Scale:** X-Kerne werden über das eigene ¹H derselben Probe am selben Magneten (Referenz dort bestätigt) auf die IUPAC-Skala umgerechnet. Ohne das bleibt die Achse nominell, nicht probenkalibriert. ¹⁵N: wahlweise gegen MeNO₂ oder NH₃.

### Signale, Integrale und Peaks

- **Multipletts suchen** (nur ¹H) findet Signale erster Ordnung (Hoye 1994), Unsicheres als „m“, ohne die Linien des Restsignals. Signale unter **Kleinste Fläche** (Anteil an der größten Signalfläche, Karte des Spektrums unter **Auswertung**) werden weggelassen; wie viele, steht darunter.
- Bei DEPT und APT zählt das Vorzeichen, die Phase kommt nur aus procs, und es gibt keine Integrale. ¹³C hat keine Integrale.
- Ohne Skalierung ist das erste Integral = 1; Kernzahlen gibt es erst nach der Skalierung.
- **Peaks suchen:** bei ¹³C ab 5σ ohne das Restsignal, bei anderen Kernen außer ¹H ab 6σ und 1 % der höchsten Linie, bei ¹H die Linien der gefundenen Signale.
- Bei bestätigter Phase wird nur das höchste Maximum in ±1 Hz vorgeschlagen. Wie viele weitere weggelassen wurden, steht dabei.
- Gedruckt werden δ und J nur bestätigter Signale, sonst Bereich + m. Offene Vorschläge werden gezählt. Ein nicht getrenntes J wird nur mit **J so übernehmen** gedruckt.

### Die SI-Abbildung eigener Spektren

- **Bereich** legt nur das Feld **Bereich** fest (Karte **Achsen**). Auto = 9…0 ppm (¹H) bzw. 200…0 ppm (¹³C), erweitert, bis jedes Signal der NMR-Zeile mit Rand (¹H 0.5, ¹³C 5 ppm) innen liegt, gerundet auf ganze ppm bzw. 10 ppm (Hydrid bei −8 ppm: 9…−9; Carben bei 250 ppm: 260…0). Andere Kerne: das ganze Spektrum.
- Freie Peaks, Verunreinigungen und Lösungsmittel erweitern den Bereich nie. Ein eigener Bereich bleibt; ein Signal außerhalb wird gemeldet.
- Die Abbildung zeigt nur Bestätigtes: oben die Linien der Signale, unten Integralklammer und gemessener Wert. Passen nicht alle Verschiebungen in die Breite, bleiben in dichten Multipletts mittlere Linien ohne Zahl.
- Peak-Labels sind wie die MNova-Vorlage 4 pt groß und nur größer stellbar. In der Ansicht sind Multiplett-Labels mindestens 12 px hoch; die SI-Abbildung behält die Größe der Vorlage.
- **Höhe** über 100 % schneidet hohe Signale oben ab. **Für alle Spektren übernehmen** überträgt nicht Bereich, Höhe, Größe und Ausschnitte.
- Ausschnitte: Teile werden mit „//“-Bruch getrennt, jeder Schnitt ist ein Rückgängig-Schritt, die Labels stehen gruppiert über ihrem Teil. Passen Labels auch mit kleinster Schrift nicht, gibt es nur den Hinweis; nichts wird geändert. Ein vorgeschlagener Ausschnitt ohne freie Stelle fehlt in der SI-Abbildung, ein Hinweis sagt es.

### 2D-Spektren

Höhenlinien (positiv rot, negativ blau) mit Spuren an den Rändern: eigene 1D-Spektren mit bestätigter Phase und Referenz vom selben Magneten, sonst die Projektion. Die Kreuzsignalsuche läuft im gezeigten Ausschnitt ohne Diagonale und Streifen. Unbestätigte Vorschläge kommen nicht in die Abbildung.

### Angaben an MNova-Bildern

- Struktur als Vektorgrafik: **Automatisch** sucht die freie Stelle möglichst weit oben links. Alternativ oben links, Mitte, rechts oder von Hand. Die Größe gilt in % einer 16 cm breiten Abbildung für alle Spektren.
- Nummer und Messangaben unter der Struktur verlangen ACS und Angewandte für jedes Spektrum.
- Üblich sind mindestens −1…10 ppm (¹H) und 0…200 ppm (¹³C, Angewandte −10…200). Reicht die Beschriftung nicht bis 0 bzw. 10 oder 200 oder liegt ein Signal der Zeile außerhalb, wird das als Hinweis gemeldet. Das Bild selbst kommt aus MNova.

### Kernzahl gegen die Summenformel

¹H: Summe der H-Zahlen. Andere Kerne: Zahl der Signale gegen die Atome des Elements. Symmetrie oder austauschbare H können weniger erklären. Nur ein Hinweis.

### Verunreinigungen

Grundlage: Fulmer et al., Organometallics 2010, 29, 2176, mit Tabellenwert und Stoff.

- **¹³C:** Signale bis 0.02 ppm (plus die halbe letzte angegebene Stelle) neben einem Restsignal des Lösungsmittels oder einer Verunreinigung in diesem Lösungsmittel. Ein Stoff mit mehreren C zählt erst, wenn alle seine C mit H passen.
- Ist das Lösungsmittelsignal im ¹³C-SVG beschriftet („77.00 CDCl3“), wird um den Abstand zur Tabelle verschoben (ein Satz nennt ihn; mehr als 0.5 ppm: kein Abgleich). Ohne Label kein Versatz.
- Erkannte Namen: CDCl3, Chloroform-d, DMSO-d6, (CD3)2SO, C6D6, CD3CN, CD3OD, D2O, THF-d8, Toluol-d8, C6D5Cl, TFE-d3. Andere ergeben keinen Hinweis.
- **¹H:** Verglichen werden nur freie Peaks, also außerhalb aller Multipletts der ¹H-Zeile (Mitte ± halbe Breite erster Ordnung aus Multiplizität und J, bei „m“ der Bereich, dazu 0.01 ppm). Signale der Zeile werden nie markiert.
- Die ¹H-Peaks kommen nur aus MNovas Peakbericht. Eigene Spektren haben keinen ¹H-Abgleich, weil automatische Peaks richtige und falsche Lösungsmittelspalte gleich oft trafen. Ohne Peakliste sagt das ein Satz.
- Ein Stoff mit mehreren Signalen zählt erst, wenn jedes einen eigenen freien Peak trifft. Stoffe mit einem Signal (Wasser, Aceton …), das Restsignal und das undeuterierte Lösungsmittel (Toluol in Toluol-d8) stehen grau als „möglich“. Kein Referenzversatz für ¹H.

### Nachkommastellen

- **Stellen von δ** (eigenes Spektrum): 0 bis 3; Auto = ¹H zwei, andere Kerne eine.
- **Nachkommastellen in der SI:** wirkt nur auf andere Kerne als ¹H aus MNova-Text oder Peakliste. Gerundet wird nur die Ausgabe; Signale, die danach gleich wären, behalten eine Stelle mehr.
- **Nachkommastellen** unter **Darstellung** betrifft die Zahlen über dem Spektrum (Vorgabe: wie SI-Zeile).

### Vergleich

- Nur eigene 1D-Spektren (Bruker-FID oder FID aus `.mnova`) desselben Kerns und Lösungsmittels. MNova-Bilder lassen sich nicht überlagern.
- Der Modus wird gespeichert, jeder Wechsel ist ein Rückgängig-Schritt. Beim ersten Umschalten kommt das gewählte Spektrum dazu.
- Die Ansicht zeigt das gewählte Spektrum vorn bzw. oben. **Versatz** 20–150 %.
- Beschriftung je Spur: eigener Text, sonst die Temperatur, wenn sie sich unterscheidet, sonst der Dateiname.
- Unterschrift = „¹H NMR (500 MHz, THF-d₈, 193–298 K) of **X**.“ (Temperaturen als Bereich) plus dein Satz.
- **Exportieren** schreibt `<Verbindung>_NMR_comparison_<Kern>` (SVG, PDF, PNG) nach `figures/`. Die Word-Dateien setzen die Vergleiche nach den Spektren unter die **SI-Überschrift** (Vorgabe „NMR Comparisons“), die Gesamt-SI als Unterkapitel am Ende des Kapitels NMR.
- Ein Bereich für alle Spuren (Vereinigung), ohne Struktur und Auswertung. Nicht in den Folien (PPTX), wie alle NMR-Abbildungen.

### Vorhersage

Nur Lagen (Mediane aus nmrshiftdb2 für CDCl₃), keine Kopplungen, keine NH/OH-Signale; bei anderem Lösungsmittel steht ein Hinweis. Sie wird nicht gespeichert und steht nie in Projektdatei, SI, Word, PPTX, Datenpaket, „Abbildung kopieren“ oder SVG/PDF/PNG. Der Lizenzhinweis von nmrshiftdb2 steht unter der Ansicht. Ist eine gezeigte Referenz nicht bestätigt, warnt ein Hinweis, dass die Lage unsicher ist.

## IR + EA-Tab

### IR-Daten und Banden

- Den OPUS-Ausdruck erkennt Elucida am Layout: Achsentitel „Wavenumber cm-1“ und „Transmittance“/„Absorbance“, Peakwerte senkrecht an den Peaks. Liegt nur das PDF vor, wird auch das Spektrum daraus gelesen.
- Andere PDF und Bilder (z. B. eine Tabelle mit „1713.5“) liefern ganze Zahlen (x.5 aufgerundet) zwischen 350 und 4500, mit Zeile und Ausschnitt im Tooltip. Nichts ist vorgewählt.
- Bereich: Standard ist der ganze gemessene Bereich.
- Intensitäten relativ zur stärksten Bande: s ab 60 %, m ab 30 %, sonst w; br ab 120 cm⁻¹ Halbwertsbreite. Sie brauchen die Spektrendatei.
- Ausgabe: ganze Zahlen, absteigend.
- **Basislinie abziehen** rechnet ein konkaves Gummiband wie OPUS-Methode 3, in Absorbanz (Stützpunkte und Iterationen aus dem OPUS-Verlauf, sonst 128/50). Es wirkt auf Bild und Peaksuche. Mit OPUS-PDF gelten dessen Peakwerte.
- Die Darstellung in Absorbanz (A = −log₁₀(T/100)) ändert Peaksuche und SI-Zeile nicht.

- **Schwelle als Linie:** Peaks sind Minima (%T) bzw. Maxima (A) jenseits der Linie. Solange Punkte da sind, ersetzt sie die **Peakschwelle**.

### IR-Rechnung

- ORCA (5–7.0) oder Gaussian, mit IR-Intensitäten („IR SPECTRUM“ in km/mol bzw. „IR Inten“).
- Linienspektrum oder, mit **Verbreitern**, Lorentz-Profile der gewählten Halbwertsbreite. Skaliert wird so, dass die stärkste berechnete Bande im gezeigten Bereich so tief (%T) bzw. hoch (A) ist wie die gemessene; in %T wird nur das berechnete Spektrum umgerechnet.
- **Skalierung** multipliziert die berechneten Frequenzen (Vorgabe 1.000). Der Faktor hängt von Methode und Basis ab.
- Automatisch zugeordnet wird eine Bande nur, wenn genau eine berechnete Mode (ab 5 % der stärksten) innerhalb ± Toleranz liegt und diese bei keiner anderen Bande liegt. Die Handzuordnung gilt vor der automatischen.
- Die Seite nennt Δṽ = gemessen − berechnet und die mittlere |Δṽ|. In der SI folgt die Tabelle nach den Abbildungen (Gesamt-SI: Kapitel Rechnungen); die Unterschrift nennt Rechenniveau, Skalierung und Verbreiterung.
- Bei IR und Raman übereinander steht die Rechnung nicht im Bild.

### Raman

- Textdateien (`.txt`, `.csv`, `.dat`, `.xy`): Kopfzeilen werden übersprungen; Tab, Semikolon, Komma oder Dezimalkomma.
- Maxima ab einer Schwelle relativ zum stärksten Peak im Bereich; Peaks in der Tabelle abwählbar.
- Die Raman-Zeile steht im Charakterisierungsabsatz hinter der IR-Zeile.
- Raman-Bild: Achse „Raman shift [cm⁻¹]“, Intensität in willkürlichen Einheiten ohne Zahlen. Übereinander: IR oben, Raman unten, gemeinsame Achse, beide auf ihre Spannweite skaliert.
- Enthält die Rechnung Raman-Aktivitäten (ORCA „RAMAN SPECTRUM“, Gaussian `freq=raman` „Raman Activ“), zeigt das Raman-Bild auch sie (**Raman-Rechnung**, Skalierung und Verbreiterung wie bei IR). Aktivitäten werden nicht in Intensitäten umgerechnet.

### Elementaranalyse

- Berechnet mit den konventionellen mittleren Atommassen; bei Salzen für das ganze Salz.
- Abweichungen über 0.4 % werden markiert (übliche Grenze der Journals). Die Datenregeln eines Projekts können die Warngrenze ändern oder abschalten; Messwerte ändern sie nie.
- Ausgabe wie die HR-MS-Zeile: **Elemental analysis** (%) calc. C₁₈H₁₈N₂O: C 77.67, H 6.52, N 10.06; found C 77.41, H 6.59, N 9.87.
- Doppelbestimmung (Angewandte verlangt beide Sätze und das Mittel): Die Zeile nennt beide und „(average …)“, geprüft wird das Mittel.
- Ohne EA und mit Begründung steht in der SI „Elemental analysis: …“. Eine fehlende EA wird nicht gemeldet.

## HRMS-Tab

### Berichte

- Aus dem Word-Bericht werden Formel, Ionisierung, Polarität und die gemessenen m/z (aus den eingebetteten Spektren) gelesen. Die Formel wird gegen das eingebettete ChemDraw-Objekt geprüft; weicht sie von der Verbindung ab, warnt Elucida.
- Vorgewählt ist der Wert im Bericht am nächsten am berechneten.
- SmartFormula-PDF: found ist der Wert der Tabellenzeile mit der Ionenformel des gewählten Ions; calc. rechnet Elucida selbst und warnt bei Abweichung.
- Andere PDF mit Textebene: Zahlen mit mindestens drei Nachkommastellen bis ± 2 Da um calc. als Kandidaten mit Textzeile und Δ. Ein Wert gleich calc. ist markiert. Scans und Bilder laufen über Texterkennung; auch hier übernimmt nur ein Klick.
- Kopfdaten (Probe, Pfad, Bearbeiter) werden nie übernommen. Als Abbildung angebotene Bilder sind unverändert, die Unterschrift sagt „image from the instrument report“; ganze Seiten und Logos nie.

### Ionen und Salze

Salze: vorgewählt ist der Teil mit Kohlenstoff (sonst das Kation), ein Kation als [M]⁺ (Dikation [M]²⁺, m/z je Ladung), ein Anion als [M]⁻. Ältere Projekte mit Bericht oder gefundenem Wert bleiben beim ganzen Salz.

calc. enthält die Elektronenmasse und hat vier Nachkommastellen.

### Rohdaten

- Gelesen werden die Linienspektren des Geräts, nicht Profilkurven, auch unter macOS. mzML 1.1: nur Linienspektren.
- LC-Peak automatisch: zusammenhängende Scans um das Maximum des Ionenstroms (± 10 ppm um calc.) mit mindestens 50 % des Maximums.
- found = intensitätsgewichtetes Mittel. Scanzahl, Bereich der Einzelscans und Streuung (± mDa/ppm) stehen dabei, weil Einzelscans in der 4. Nachkommastelle abweichen können.
- Mit Bericht bleibt dessen Wert vorgewählt; ohne Bericht das Mittel aus den Rohdaten.
- Das Chromatogramm zeigt den Gesamt-Ionenstrom grau und den Ionenstrom des Ions rot. Das Isotopenmuster wird gespiegelt, Feinstruktur, die das TOF nicht trennt (z. B. ¹³C/¹⁵N), zusammengefasst. Die Verhältnisse M+1, M+2 … stehen gemessen gegen berechnet dabei.

### Prüfung gegen 5 ppm

Angewandte nennt 5 ppm als Grenze hoher Auflösung. Abweichung = found − calc. Sie steht nur zur Kontrolle da, nicht in der Zeile. Datenregeln eines Projekts können die Warngrenze ändern.

### Fremdpeaks

Fenster voreingestellt 5 ppm. Grundlage: Keller et al. 2008 u. a., eigene Einträge (auf diesem Computer), Edukte und Reagenzien des Syntheseschemas, Bruchstücke (−N2, −H2O, −CO, −CO2). Nichts wird ausgeblendet, nichts steht in SI-Zeile oder Export.

### Ältere Verbindungen

MS-Daten aus dem früheren Tab IR + MS werden automatisch übernommen.

## HPLC + TGA-Tab

### Integration

- Fläche = ∫(Signal − Basislinie) dt zwischen den Grenzen (Trapezsumme). Begriffe nach IUPAC (Ettre, Pure Appl. Chem. 1993, 65, 819). Die Basislinie ist nie vorbelegt.
- **je Peak:** Gerade zwischen den Grenzen jedes Peaks. **gemeinsam, mit Lot:** eine Gerade von der ersten bis zur letzten Grenze, senkrechte Trennung. **durch Punkte:** Streckenzug durch peakfreie Zeiten. **keine:** Signal wie aufgezeichnet, nur nach Blindabzug sinnvoll.
- **Mittel an den Grenzen:** Basislinienwert als Mittel in ± Fenster; 0 = der Messpunkt selbst.
- t_R = höchster Punkt. Flächen-% = Anteil an der Summe der integrierten Flächen, ohne Responsfaktoren nie Massen- oder Stoffmengenanteil.
- Hinweis „nicht getrennt“: Tal an einer gemeinsamen Grenze über 2 % des kleineren Peaks. Hinweis „unter der Basislinie“: negative Fläche über 2 %.
- Überlappende Grenzen werden abgelehnt.

### ee und dr

- ee = |A1 − A2|/(A1 + A2) (IUPAC Gold Book); Enantiomere haben im achiralen Detektor dieselbe Empfindlichkeit.
- dr nur mit eingegebenem Faktor f (erster : zweiter) oder ausdrücklich angenommener Gleichheit: Verhältnis aus A1/f und A2.

### TGA

- Δm/% = 100·(m(T1) − m(T2))/m_Bezug. Bezug: Masse bei T1 oder erster Messpunkt.
- Solvatgehalt: w = 100·Σ n_i·M_i/(M + Σ n_i·M_i), mit denselben Atommassen wie die EA.
- Nur ein Heizlauf; die Temperatur darf um bis zu 0.5 K zurückspringen. Massenzunahme zwischen den Grenzen wird abgelehnt.

### DSC

- ΔH = ∫(Φ − Φ_Basis) dt/m mit einer Geraden zwischen zwei gewählten Temperaturen; endotherm positiv. Die Zeit kommt aus der Datei oder aus der **Heizrate**.
- Onset: Schnittpunkt der Basislinie vor dem Peak (Ausgleichsgerade im gewählten Bereich) mit der steilsten Tangente der Anfangsflanke (**Fenster der Tangente**). Extrapolierte Anfangstemperatur wie ASTM E1356; Begriffe: Lever et al., Pure Appl. Chem. 2014, 86, 545.
- Liegen die Flächen beidseits der Basislinie so, dass netto weniger als die Hälfte bleibt, gibt es kein Ergebnis; ab 10 % steht ein Hinweis.

## UV-Vis-(ε)-Tab

### Auswertung

Lambert-Beer: A/d wird gegen c aufgetragen und je Bande gefittet. Angegeben werden ε mit Standardfehler und 95-%-Konfidenzintervall.

### Konzentrationen aus dem Namen

- Erkannte Einheiten: `mgml`/`mg_ml`/`mg/ml`, `mM`, `uM`/`µM`. `p` steht für das Dezimalkomma.
- Eine führende Null (`05mgml`) gilt als unklar.
- Eine Schichtdicke wie „1mm cell“ zählt nicht als Konzentration.
- Stehen mehrere verschiedene Konzentrationen im Namen, trägst du die richtige ein.
- Bei Komma als Spaltentrennzeichen muss das Dezimalzeichen ein Punkt sein oder die Zahl in Anführungszeichen stehen.

### Struktur

Ohne gleichnamige SVG-, PDF- oder PNG-Datei neben der CDXML zeichnet Elucida die Struktur neu (ACS-1996-Stil). Mit ihr kommt die Zeichnung unverändert aus dieser Datei, die Molmasse aus der CDXML.

### Molmasse und spezifischer Koeffizient

Die Molmasse wird nur bei mg/mL verwendet, nicht bei mM oder µM. Aus CDXML wird sie automatisch berechnet, Isotope wie D eingeschlossen. Ohne Molmasse gibt Elucida statt ε den spezifischen Absorptionskoeffizienten *a* in L g⁻¹ cm⁻¹ aus.

### Basislinie

- **Automatisch (Reihe)** (Standard): Das Fenster liegt, wo die konzentrierteste Probe am wenigsten absorbiert. Abgezogen wird nur der Teil des Fensterwerts, der nicht mit c skaliert (Geräte- oder Küvettenoffset). Ein zu c proportionaler Rest gilt als echte Absorption.
- **Automatisch (einfach)** zieht den ganzen Fensterwert ab.
- **Manuelles Fenster** zieht von jedem Spektrum den Mittelwert im gewählten Bereich ab.
- Die Basislinie nutzt immer den vollen Datenbereich, unabhängig vom gezeigten λ-Bereich.

Verbindungen, die früher mit manuellem Fenster ausgewertet wurden, rechnen nach der damaligen Regel weiter (Median, ohne den zu c proportionalen Anteil). Erst **Neu auswerten** im Hinweis unter der Abbildung ändert das.

### Fit und Banden

- Punkte über dem Grenzwert (Standard A = 1.0) gehen nicht in den Fit ein.
- Banden werden im gezeigten λ-Bereich gesucht oder als Liste vorgegeben.
- Weniger als 3 Punkte: kein ε.

### Warnungen

- weniger als 4 Fitpunkte
- signifikanter Achsenabschnitt (> t(0.975; n−2)·SE)
- R² unter der Schwelle (Standard 0.98, **min. R² fürs Bild**; 0 = alle zeigen)

Eine Bande unter der Schwelle bleibt in Tabelle (R²-Zelle rot), CSV und Excel-Report und fehlt nur im Bild. Bei 4 Punkten sagt R² allein wenig: Prüf vor dem Absenken das Konfidenzintervall.

### Rundung und Konventionen

- ε (M⁻¹ cm⁻¹) und seine Fehler sind ganzzahlig (z. B. 7264 ± 318), gleich in Tabelle, Bild, SI-Zeile, Methodentext und Excel.
- *a* wird auf die Genauigkeit seines Standardfehlers gerundet.
- Gerundet wird kaufmännisch (7264.5 → 7265). Die Ergebnis-CSV enthält die vollen Werte.
- R² ist auch beim Fit durch den Ursprung auf den Mittelwert bezogen (1 − RSS/SST). Excel-LINEST ohne Konstante nennt dort einen größeren Wert.
- R² steht mit zwei Nachkommastellen. **R²-Stellen** (Karte **Im Bild**) ändert das für alle Tabs der Verbindung. CSV und Excel behalten den vollen Wert.

### Platzierung der Labels

λ-Labels stehen knapp über ihrer Bande, wenn dort Platz ist (auch in SEC und Fluoreszenz), sonst in einer Reihe oben. Liefen sie nicht nach λ von links nach rechts oder lägen auf der Legende, nimmt die ganze Abbildung die Reihe. Ein gezogenes Label bleibt, wo es ist.

### Vorhergesagte Farbe

Transmission 10^(−A) unter Tageslicht, CIE-1931-Farbmetrik. Konzentration und Schichtdicke sind wählbar (Lambert-Beer, Standard: höchste gemessene Konzentration in 1 cm). Fluoreszenz und Streuung bleiben unberücksichtigt, Bildschirme sind nicht kalibriert.

### Darstellung zurücksetzen

**Darstellung zurücksetzen** ändert Farben, Achsen und Beschriftungen, nichts Wissenschaftliches. Daten, Auswertung (Bereiche, Basislinie, Fit, Schwellen, Auswahl), Messangaben, Bildunterschrift und Exportgröße bleiben. Begrenzt der Achsenbereich auch die Auswertung (hier die Peaksuche), bleibt er ebenfalls. X-Ray und DFT haben zusätzlich **Auf Standard** neben **Startansicht**.

### Excel-Report

`<Serie>_report.xlsx` hat drei Blätter:

- **Ergebnisse:** die Tabelle der App (λ, ε ± SE, 95-%-Intervall, R², n, Hinweise). Daneben ε, unabhängig mit Excel-Formeln nachgerechnet. Darunter zwei Diagramme (Spektren; A/d gegen c mit Geraden) und die Angaben zur Messung: Einheit, Schichtdicke, Molmasse, Modell, Cutoff, Basislinienfenster, Messdateien.
- **Rechnung:** alle Banden nebeneinander, mit den Messpunkten (A, A/d, „im Fit“) und der Regression als Excel-Formeln: n, m, b, R², ε, SE, Konfidenzintervall, darunter x̄, ȳ, Sxx, Sxy, RSS, s, SE(m), SE(b), t. Gelbe Zellen „im Fit“ (1 oder 0) lassen sich ändern. Das Diagramm zeigt den Stand beim Export, als Zahlen, daher auch in der geschützten Ansicht.
- **Spektren:** A(λ) aller Proben, korrigiert und roh, mit dem je Probe abgezogenen Offset.

Die Zellen enthalten den vollen Wert, nur das Zahlenformat rundet wie in der App.

## TD-DFT-Tab

### Verbreiterung

Übergänge werden mit Gaußfunktionen in der Energie verbreitert. FWHM (Standard 0.3 eV) und eine empirische Verschiebung sind je Rechnung einstellbar. ε folgt aus den Oszillatorstärken wie in GaussView:

ε(ν̃) = 1.306·10⁸ · Σ f/σ · exp(−((ν̃−ν̃ᵢ)/σ)²)

### Striche und Normierung

Kurve und Striche haben immer denselben Skalierungsfaktor. Jeder Strich ist die Höhe seiner eigenen Gaußbande, die Kurve ihre Summe. Als **Bezug** dient das Kurvenmaximum oder der stärkste Strich. **f an der rechten Achse** zeigt die Oszillatorstärke als zweite Skala. Sie entfällt mit Hinweis, wenn die Rechnungen verschiedene Maßstäbe haben.

Bei ε und Absorbanz stehen „(scaled)“ bzw. „(offset)“ im Achsentitel und Faktor und Versatz je Kurve in der Bildunterschrift. Die CSV enthält die echten Werte. Ein eigener Achsentitel bleibt, der Tab erinnert an den Zusatz.

Der automatische y-Bereich enthält immer alle Kurven.

### SEC-Spektren

Als Serie wird alles mit einem gemeinsamen Faktor auf das Startspektrum normiert. Isosbestische Punkte bleiben erhalten. Zwischenspektren sind grau, Anfang blau, Ende rot, die Legende nennt die Potentiale. Ein ε gibt es nicht, weil Schichtdicke und umgesetzte Konzentration der Dünnschichtzelle nicht genau bekannt sind.

### ESD, SOC, Tripletts

- Die x-Einheit von `.spectrum` kommt aus `%ESD UNIT` der Eingabe daneben oder aus dem Wertebereich und ist änderbar.
- Triplettmarken (ohne SOC, f = 0) haben eine feste Höhe und tragen nicht zur Kurve bei (ORCA 4–6, Gaussian).

### Kombinierte Rechnungen

Die Übergänge werden zusammengeführt und gemeinsam verbreitert, mit einem Gewicht je Rechnung (Standard 1 = Summe, z. B. 0.7/0.3 für Konformere). Gleiche Zustände in beiden Rechnungen lösen eine Warnung aus, weil sie doppelt zählen würden.

### Farbe in Lösung

A = ε·c·d mit der eingestellten Verbreiterung, Standard 1 mM in 1 cm. Nur qualitativ: TD-DFT-Energien liegen oft 0.2–0.3 eV daneben.

### Tabelle der Anregungen

- Spalten: Zustand (S1, T1 … wie gelesen), E in eV, λ in nm (ganzzahlig), f, Hauptanteile (Orbital → Orbital, Gewicht in %).
- Die Namen relativ zu HOMO/LUMO folgen aus den Besetzungen der Ausgabe.
- Gewichte: ORCA wie unter den angeregten Zuständen gedruckt. Gaussian 2c² aus den gedruckten Koeffizienten c (geschlossene Schale) bzw. c² je Spin (offene Schale). Abregungen zählen nicht.
- Ausgaben ohne Zusammensetzung (alte Tabellen, SOC, Spin-Flip) ergeben die Tabelle ohne Anteile.
- Einstellbar sind Schwelle für f, Schwelle der Anteile und „nur Zustände im gezeigten λ-Bereich“.
- Die Werte sind die der Rechnung, ohne die Verschiebung der Abbildung.
- In der Gesamt-SI steht die Tabelle im Kapitel Rechnungen, sonst nach den Abbildungen.

### NTO

- Paare und Gewichte kommen aus dem Block „NATURAL TRANSITION ORBITALS FOR STATE N“ der TD-DFT-Ausgabe, zugeordnet über die Energie. Ohne diesen Block wird die Molden-Datei abgelehnt.
- Bei Cubes ist das Loch die kleinere MO-Nummer (z. B. orca_plot, Gaussian cubegen mit `Pop=(NTO,SaveNTO)`). Das Gewicht kommt aus dem NTO-Block, sonst wie in der Rechnung angegeben eintragen oder leer lassen.
- Isowert leer: 80 % der Orbitaldichte.
- Die Drehung gilt je Zustand für Export und SI. Die Anordnung (neben- oder übereinander) folgt der automatischen Ansicht.

### Bildunterschrift und CSV

Die Unterschrift richtet sich nach den sichtbaren Einträgen: „Experimental and calculated (TD-DFT) UV-Vis spectra of …“, nur Messungen „UV-Vis spectra of …“, nur Rechnungen „Calculated (TD-DFT) UV-Vis spectra of …“.

`…_transitions.csv` enthält Zustand, E in eV, λ in nm, Oszillatorstärke, Multiplizität, ohne Verschiebung und Gewicht der Abbildung. Dazu alle gedruckten Anteile (ohne Schwelle) und die Rechenregel.

### Ältere Verbindungen

Abbildungen mit einer Struktur je Spektrum (bis 1.1, damals „UV-Vis-Overlay“) bleiben erhalten, lassen sich aber nicht neu einrichten.

## UV-Vis-Kinetik-Tab

### Zeiten und Reihen

Die Zeit stammt nur aus der Messdatei (Cary-CSV „Collection Time“ je Probe, nach Spaltenreihenfolge zugeordnet, amerikanisches und deutsches Datumsformat). Dateiname und Dateidatum zählen nie. Gerätebasislinien („Baseline 100%T/0%T“) werden nicht angeboten. Die Reihe ist nur vorbelegt, wenn der Probenname eine Konzentration eindeutig nennt („…-20uM“).

### Zerfall

A(t) = A0·exp(−k·t), kleinste Quadrate an die gemessenen Absorbanzen, ab drei Punkten. Angegeben werden k mit 95-%-Intervall und t½ = ln 2/k. Steigt die Absorbanz, ist k < 0 und es gibt keine Halbwertszeit.

### Titration

- Äquivalente werden aus dem Probennamen vorgeschlagen (bei einer Datei mit einem Spektrum auch aus dem Dateinamen), z. B. „…_0.5eq“, „1,5 equiv“, „0p25eq“.
- Isosbestische Punkte werden nur markiert, wenn alle Spektren dort innerhalb der Toleranz übereinstimmen (max − min, Standard 0.01) und sich die Änderung zwischen erstem und letztem Spektrum umkehrt. Sonst gibt es keinen.
- Absorbanz wie gemessen, ohne Verdünnungskorrektur. Nur der Bindungsfit rechnet mit den Volumina.
- Die SI enthält beide Titrationsbilder mit eigener Unterschrift.

### Bindungskonstante

Exaktes 1:1-Modell H + G ⇌ HG (Thordarson, Chem. Soc. Rev. 2011, 40, 1305; Hibbert, Thordarson, Chem. Commun. 2016, 52, 12792), ohne Überschussannahme. Eine gemeinsame Konstante K für alle Wellenlängen, die Signalbeiträge je λ linear. Keine linearisierten Auftragungen.

- Volumina werden additiv angenommen. Absorbanzen werden zwischen den Messpunkten linear interpoliert.
- Nötig sind mindestens sechs verschiedene Gastkonzentrationen.
- Automatische Wellenlängen: stärkste Zu- und Abnahme dort, wo alle Spektren unter A = 1.5 liegen. Die schwächere nur ab einem Fünftel der stärkeren. Das Bild zeigt höchstens fünf.
- 95-%-Intervall von log K: Residuen je Lösung zusammengefasst, mit Hebelkorrektur (Liang, Zeger, Biometrika 1986, 73, 13; MacKinnon, White, J. Econometrics 1985, 29, 305). Es ist breiter als bei Programmen, die jede Wellenlänge einzeln zählen.
- Weichen eingetragene Äquivalente und Volumina um mehr als 5 % ab, gibt es einen Hinweis.

Ob K bestimmt ist, prüft ein F-Test gegen „keine Bindung“ (Niveau 0.01) und das Profil der Fehlerquadrate (Bates, Watts, Nonlinear Regression Analysis, 1988):

- nach einer Seite offen: nur eine Schranke
- Intervall weiter als Faktor 5: nur der Bereich, kein Wert
- K·[Wirt] über 100: Ablehnung; über 20: Hinweis
- systematische Residuen oder weniger als 50 % Bindung: Hinweis

Geprüft mit erfundenen Titrationen (14 Lösungen, 1 bis 101 λ, Fehler der Gastmenge 0–2 %): Das Intervall überdeckt K in 90–99 % der Fälle.

### Eyring

ln(k/T) = −ΔH‡/(R·T) + ln(k_B/h) + ΔS‡/R, mit Transmissionskoeffizient 1 (Eyring, J. Chem. Phys. 1935, 3, 107; Lente et al., New J. Chem. 2005, 29, 759).

- Mindestens vier verschiedene Temperaturen.
- Ungewichtet in ln k. Stehen u(k) in allen Zeilen, wird mit (k/u)² gewichtet.
- 95-%-Intervalle mit t(0.975; n−2) aus der Streuung um die Gerade. Die Unsicherheit der Temperatur fehlt darin.
- ΔG‡ = ΔH‡ − T·ΔS‡ mit voller Kovarianz. Standardtemperatur 298.15 K.
- Bei M⁻¹ s⁻¹ gelten die Werte für 1 mol L⁻¹.
- Hinweise bei weniger als 20 K Temperaturbereich und wenn ΔS‡ nicht von null verschieden ist.

### Ergebnisdateien

`…_results.csv`: Reihe, Name, Zeit, A, relativ (bis 1.3 `…_kinetics.csv`). `…_summary.csv`: je Reihe erster und letzter Wert, Rest in %, Dauer, k, t½. `…_titration.csv`: Äquivalente, Name, A.

## Fluoreszenz-Tab

### Normierung und Stokes-Verschiebung

Absorption und Emission werden auf 1 normiert, die Absorption auf das Maximum in der Bande von Interesse.

Δν̃ = 1/λabs − 1/λem in cm⁻¹, auf 10 cm⁻¹ gerundet: Peaklagen aus Spektren mit ~1 nm Raster sind nicht genauer.

### Emissionsbereich und Streulicht

In **Bande** bei **Emission** wird λem gesucht und auf 1 normiert, die Bildunterschrift nennt den Bereich. „auto“ nimmt das ganze Spektrum. Liegt λem höchstens 12 nm von λex oder 2·λex entfernt, warnt der Tab. Der Wert ändert sich dadurch nicht.

### Innenfilter

Ab A = 0.1 bei λex verzerrt der Innenfiltereffekt das Emissionsspektrum und senkt Quantenausbeuten. Das gilt nur, wenn Absorption und Emission von derselben Lösung stammen.

### Abklingkurve lesen

- Erste Spalte Zeit, zweite Intensität, Kopfzeilen werden übersprungen.
- Trenner Tab, Semikolon, Komma oder Leerzeichen, Dezimalpunkt oder -komma.
- Die Zeiteinheit (ps, ns, µs) kommt aus dem Spaltenkopf, sonst wählst du sie.
- Mindestens 10 Punkte, Zeit streng steigend.

### Lebensdauerfit

I(t) = Σ A_i·exp(−t/τ_i) + B mit ein oder zwei Exponentialen.

- Mit IRF: IRF (Fläche 1, Verschiebung mitgefittet) über die ganze Kurve gefaltet.
- Ohne IRF: Schwanzfit ab einer wählbaren Zeit nach dem Maximum, keine Entfaltung. Der Methodentext sagt das.
- Ganzzahlige Werte (Zählraten): Poisson-Gewichte 1/max(N, 1) und reduziertes χ². Sonst ungewichtet, ohne χ².
- 95-%-Intervalle von τ aus der Kovarianz des Fits.

Mittlere Lebensdauern: amplitudengewichtet ΣA_iτ_i/ΣA_i, intensitätsgewichtet ΣA_iτ_i²/ΣA_iτ_i. Bei negativer Amplitude (Anstieg) gibt es keine.

### Kennwerte

k_r = Φ/τ, k_nr = (1 − Φ)/τ, nur aus vorhandenen Angaben (leere Spalten entfallen). Φ muss zwischen 0 und 1 liegen (0 < Φ ≤ 1 oder in %). Bei zwei Exponentialen wählst du die mittlere Lebensdauer, ein Hinweis nennt sie.

### Relative Quantenausbeute

Φ_x = Φ_s·(S_x/S_s)·(n_x/n_s)²

S ist die Steigung der integrierten, korrigierten Emission in Photonen gegen den Absorptionsgrad 1 − 10^(−A) (Brouwer, Pure Appl. Chem. 2011, 83, 2213; Würth et al., Nat. Protoc. 2013, 8, 1535).

- Spektren in Strahlungsleistung werden mit λ in Photonen umgerechnet.
- Je Reihe mindestens vier Lösungen mit A < 0.1. Höhere bleiben sichtbar, zählen aber nicht.
- Probe und Standard brauchen dieselbe Anregungswellenlänge und dieselben Geräteeinstellungen.
- Integriert wird im gemeinsamen Bereich aller Spektren, außer du gibst Grenzen vor. Ein Lösungsmittelblank wird nicht abgezogen.
- Die Unsicherheit enthält die Standardfehler der Steigungen und eingegebene Unsicherheiten, z. B. von Φ_s.
- Absorptionsspektren werden nach Name, sonst nach Konzentration den Lösungen zugeordnet.

### SI

Die SI bekommt eine zweite Abbildung (Abklingkurve mit Residuen) mit eigener Unterschrift. Der Methodentext nennt Modell, Gewichtung, Intervalle und Ergebnisse. `…_decay.csv` enthält Zeit, Messwert, Fit und Residuum.

## CV-Tab (Cyclovoltammetrie)

### Dateien

- Gamry .DTA: Framework 6/7, beide Tabellenvarianten; der Strom ist nach IUPAC aufgezeichnet (anodisch positiv). Scanrate, Elektrodenfläche und Zyklen kommen aus der Datei.
- Dazu EC-Lab (.mpt), CH Instruments, Autolab NOVA und PSTrace.
- Bei nicht erkannten Textdateien ordnest du die Spalten zu. Der Strom behält das Vorzeichen der Datei; **Vorzeichen umkehren** gilt je Messung.
- Pulsverfahren (DPV, Square-Wave): Gamry-Tabellen mit den Spalten „Vstep“ und „Idif“ ergeben eine Kurve Differenzstrom gegen Potential, die Unterschrift nennt Verfahren und Pulsparameter. Geprüft mit einer echten Square-Wave-Datei, noch nicht mit einer echten DPV-Datei. Andere Tabellen werden abgelehnt.

### Redoxpaare

Je Potentialfenster: E_pa (Strommaximum im Hinlauf), E_pc (Minimum im Rücklauf), E½, ΔE_p, i_pa, i_pc und das Peakstromverhältnis nach Nicholson. Es berücksichtigt den abklingenden Strom des Hinlaufs; ≈ 1 heißt chemisch reversibel.

- Peaks am Fensterrand werden rot markiert.
- Fenster mit zwei Wellen (mehr als ein Maximum im Hinlauf oder Minimum im Rücklauf) werden rot markiert. Solche Zeilen zählen nirgends: nicht in Regressionen, Beschriftung oder Vergleich.
- Als zweite Welle zählt nur, was 3 % des größten Stroms der Kurve erreicht, dieselbe Mindesthöhe wie bei der Suche.
- **Automatisch finden** endet jedes Fenster höchstens auf halbem Weg zur Nachbarwelle, sonst bei 0.25 V.
- In der Ergebnistabelle nennt der Name die Scanrate („50 mV s⁻¹“; ein eigener Name ohne sie bekommt sie angehängt). Die Kacheln E½ und ΔE_p zeigen die erste gültige Zeile.

### Basislinie

Vorgabe an. i_p wird gegen eine Gerade durch den Strom vor dem Hinpeak (Ladestrom und Untergrund) bestimmt, extrapoliert unter den Peak. Für den Rückpeak wird sie um den Sprung des Ladestroms am Umkehrpunkt (2·C·v) verschoben; den abklingenden Hinlaufstrom korrigiert Nicholson. Peakpotentiale bleiben unverändert.

- Der **Abstand** zum Peak ist einstellbar. Vorgabe 0.20 V; vor Version 1.1 angelegte Verbindungen behalten 0.15 V.
- Bei einer ideal reversiblen Welle liegen 0.20 V vor dem Peak noch etwa 0.3 % des Peakstroms. i_p fällt dadurch höchstens 1 % zu klein aus (mit 0.15 V waren es 1–3 %, D entsprechend 2–6 %).
- Reicht der Vorlauf im Fenster nicht, endet die Basislinie 0.15 V vor dem Peak. Das Programm meldet es; i_p kann dann bis etwa 6 % zu klein sein.
- Fehlt der Vorlauf ganz, wird das markiert, und die Messung geht nicht in die Regressionen ein.

### Referenzierung

- Wie gemessen (Referenzelektrode, z. B. Ag/AgNO₃), intern (Fc- oder Ac₂Fc-Paar in einer Messung) oder Verschiebung von Hand.
- Intern gilt E_Fc = E − (E½,Ref − E°Ref). E½ der Referenz gegen Fc⁰/⁺ ist änderbar.
- Die Vorgabe Ac₂Fc +0.49 V ist ein Wert für CH₂Cl₂ (Connelly, Geiger, Chem. Rev. 1996, 96, 877). In anderen Lösungsmitteln den eigenen Wert eintragen.
- Beim Klicken springt jeder Klick auf den Peak in ±80 mV um die Stelle (dieselbe Parabel wie bei den Paaren); E½ ist der Mittelwert. **Esc** bricht ab, und das Ganze ist ein Rückgängig-Schritt. Die Referenzmessung muss eingeblendet sein.
- Gespeichert wird ein Referenzfenster wie ein eingetipptes; Fenster älterer Verbindungen gelten weiter.
- Je Messung ist ein eigener Standard (auch das Paar in derselben Datei, z. B. „mit Ac₂Fc“) oder eine eigene Verschiebung möglich.
- Reine Referenzmessungen gehen nicht in die Scanraten-Analyse ein.
- Die Struktur des Standards (Ferrocen bzw. 1,1'-Diacetylferrocen als Sandwich) steht mit der Bindungslänge der Verbindungsstruktur über seinem Oxidationspeak. Vorgabe an; im CV-Stapel eines Vergleichs gibt es denselben Schalter, dort Vorgabe aus. Die Bildunterschrift nennt den internen Standard ohnehin.

### Scanraten-Regressionen

Ab drei Scanraten je Gruppe und Paar: i_p gegen √v (Randles–Ševčík) und log i_p gegen log v (Steigung 0.5 diffusionskontrolliert, 1 adsorbiert), jeweils mit 95-%-Konfidenzintervall. Sie stehen als zweite Tabelle unter den Peakdaten, eine Zeile je Paar und Peak; N ist die Zahl der Messungen.

E½ ist nur bei gleichen Diffusionskoeffizienten beider Formen das Formalpotential. ΔE_p enthält auch den iR-Abfall (vor allem in THF). Der Trumpet-Plot wird nicht gefittet.

### Diffusionskoeffizient

i_p = 0.4463·n·F·A·c·√(n·F·v·D/RT) für ein reversibles, frei diffundierendes Paar, aus der Steigung des Hinpeaks. Ohne Fläche oder Konzentration gibt es kein D. Das Intervall trägt nur die Unsicherheit der Steigung, nicht die von A und c.

D gilt nur als Ergebnis, wenn ΔE_p bei **jeder** Scanrate höchstens 10 mV über ΔE_p des internen Standards liegt. Der Standard stammt aus derselben Messung oder aus einer eigenen mit derselben Scanrate (ΔE_p wächst mit v durch den iR-Abfall).

Ohne Standard oder bei anderer Scanrate gilt 2.22·RT/(nF) + 10 mV (57 mV + 10 mV bei 25 °C). Der Methodentext nennt, bei welchen Scanraten das so war. Sonst ist D nur „scheinbar“; Tabelle, CSV und Methodentext nennen die nicht reversiblen Scanraten.

### k⁰

Heterogene Standardgeschwindigkeitskonstante aus ΔE_p je Scanrate, mit D_O = D_R = D (**D für k⁰**, sonst Randles–Ševčík).

- n·ΔE_p 66–160 mV: Nicholsons ψ in der Näherung von Lavagnini (Electroanalysis 2004, 16, 505).
- Darüber: Klingler–Kochi (J. Phys. Chem. 1981, 85, 1731); er braucht α, das nie vorbelegt ist.
- Unter 66 mV kein Wert (zu nah am reversiblen Fall).
- Angegeben wird nur der Bereich über die Scanraten, nie ±. An simulierten Kurven geprüft: −14 bis +17 % (Lavagnini), −7 bis +7 % (Klingler–Kochi).
- „(scheinbar)“, wenn eine Messung ohne iR-Kompensation aufgenommen wurde (Gamry-Datei, sonst Projektangabe), ΔE_p des internen Standards über der D-Schwelle liegt oder D aus einem nicht reversiblen Paar stammt.
- Fällt k⁰ mit steigender Scanrate um mehr als 25 %, weist eine Warnung auf unkompensierten Widerstand hin.

### Elektronenzahl n

n = [(i_p/i_p,Std)·(D_Std/D)^½·(c_Std/c)]^⅔ je Welle, aus den basislinienkorrigierten Hinpeakströmen von Probe und internem Ein-Elektronen-Standard (Fc, Ac₂Fc) im selben Voltammogramm. Nicht gerundet.

- Konzentrationen und beide D gelten nur wie eingegeben, nie aus der CV geschätzt.
- Ein Standard in einer anderen Messung oder ein eigener Standard gibt kein n.
- Gründe statt einer Zahl sind z. B.: Standard getrennt, Basislinie fehlt, Wellen überlappen, nicht reversibel, c oder D fehlt.
- Bei irreversibler Standardwelle (ΔE_p über 2.22·RT/F + 10 mV) ist n nur „scheinbar“.
- Weicht n vom eingetragenen n ab, erscheint ein Hinweis.
- Coulometrie: n = Q/(F·N), Q mit abgezogenem Hintergrund, nur aus deinen Angaben.

### Konventionen

Das Nicholson-Verhältnis rechnet mit basislinienkorrigierten Strömen (im Original gegen die Nulllinie). Es streut auch bei ideal reversiblen Paaren um etwa ±3 %, je nach Umkehrpotential.

### Messbedingungen und Text

- Felder: Arbeits- und Gegenelektrode, Spülgas, Gerät (Hersteller, Modell), Politur der Arbeitselektrode.
- Projektkarte: Gerät, Arbeitselektrode, Fläche, Politur, Gegen- und Referenzelektrode, Atmosphäre, iR-Kompensation, Konvention, weitere Angaben als freie Sätze. Im CV-Tab stehen dann nur Verweis und Text.
- Die Bildunterschrift bleibt kurz: iR-Kompensation und Auftragungskonvention (IUPAC oder polarographisch nach **US-Konvention**) nur, wenn sie nicht schon im Kapitelabsatz des Projekts stehen oder die Messung abweicht.
- Im Projekt entsteht aus der Karte **Cyclovoltammetrie: Messaufbau** ein Fließtext, der erste Absatz des Kapitels „Cyclic Voltammetry“ der Gesamt-SI. Leere Felder lassen ihren Satzteil weg; eine Fläche ohne Einheit gilt als cm², „mm2“ wird zu mm². Ohne Projekt steht der Aufbau am Anfang des Methodentexts.
- Der Methodentext (Englisch) beschreibt Referenzierung, Peakbestimmung, Basislinie, Nicholson und Regressionen und nennt die Ergebnisse je Redoxpaar.

### Export

- `…_results.csv`: Dateiname, Zyklus, Scanrate, ΔE_p des internen Standards, |E_p − E_p/2|, Kennzeichen für Fensterrand, zwei Wellen, kurze Basislinie und ungültiges Verhältnis, Gruppe, Referenzverschiebung, iR-Eintrag der Gamry-Datei, Ströme mit und ohne Basislinie, Ladestromsprung, T. Leere Zelle heißt kein Wert.
- `…_rate_fits.csv`: je Paar und Peak Steigungen und Achsenabschnitte mit Intervallen, R², log-log-Steigung, D mit Grenzen und Status, k⁰-Bereich, Status und Verfahren.
- `…_electrons.csv`, ein Blatt der Mappe, und `…_methods.txt`.
- Die CSV-Dateien sind Maschinenformate: Komma, Dezimalpunkt, UTF-8, englische ASCII-Köpfe „Name [Einheit]“ (z. B. „E_pa [V]“, „v [mV s^-1]“), volle Rohwerte.

## SEC-Tab (Spektroelektrochemie)

### Zeiten und Potentiale

BWSpec-Wellenlängen kommen aus den Kalibrierkoeffizienten der Datei. Das Potential folgt aus Spektrumzeit − Start der Gamry-Messung, plus Zeitversatz.

### Zusammengeführte Exporte

`Merged spectral data` mit zwei Spalten:

- Der ganze Bereich wird gezeigt, in Dateireihenfolge.
- Absorbanz und Rohsignal werden in einer Serie nie gemischt und weder korrigiert noch geglättet.
- Lücken in den Nummern und Sprünge in den Dateizeiten werden gemeldet. Dateizeiten bestimmen nie ein Potential.
- Eine Zuordnung gilt nur nach Bestätigung. Spektren außerhalb der Messung fallen weg, statt das Endpotential zu bekommen.
- Die Tabelle liest je Zeile „Nr; Wert“ oder „von-bis; Wert“, z. B. `1-31; 0.95` für gehaltene Stufen.
- Die Herkunft der Zuordnung steht in Unterschrift und Methodentext.

### Darstellung

λ-Labels tragen die Farbe des passenden Spektrums. Der Nullpunkt ist das Mittel 780–820 nm. Die Unterschrift lautet z. B. „Color coding: **neutral** (blue), **radical cation** (green), **dication** (red).“

### Nernst-Fit

Der Fit A gegen E liefert ein scheinbares E½ und n. Bei kontinuierlichem Scan hinkt die Elektrolyse in der Dünnschichtzelle nach (E½ verschoben, n < 1). Echte Nernst-Werte brauchen Potentialstufen im Gleichgewicht. CV-Werte haben Vorrang.

### Heatmap

x = Wellenlänge, y = Spektren in Messreihenfolge von unten nach oben. Farbe = Absorbanz wie gemessen oder ΔA zum ersten gezeigten Spektrum (divergierend, 0 in der Mitte).

Die y-Achse ist mit dem Potential beschriftet (auch bei Hin- und Rücklauf), ohne Potentiale mit der Zeit seit dem ersten Spektrum, sonst mit der Nummer. Skalen: viridis, cividis, magma bzw. RdBu, PuOr, coolwarm. Rohsignal-Serien heißen „raw signal“. Die CSV enthält die Matrix (Zeilen = Spektren, Spalten = λ).

### Referenz aus dem CV-Tab

Das Feld heißt nach der Referenz des CV-Tabs und zeigt deren E½, z. B. „E½ Fc (CV)“, bei Verschiebung von Hand „Verschiebung (CV)“. Findet der CV-Tab keine Referenz, bleibt die Achse gegen die Elektrode des SEC-Tabs, und die Ergebnisse nennen das.

### Zahlenfelder

„350,5“ ist 350.5 nm, „373,432“ sind zwei Wellenlängen. Eine Wellenlänge außerhalb der gemessenen Spektren wird nicht gezeichnet.

## H-Cell-Tab (Laden und Entladen)

### Dateien

- Gamry „Cyclic Charge Discharge“: Hauptdatei mit der Kapazitätstabelle, dazu `CHARGE_#n.DTA`/`DISCHARGE_#n.DTA` aus `CHARGE_DISCHARGE`. Andere Dateien in diesem Ordner gehören zu anderen Experimenten und werden nicht übernommen.
- Andere Gamry-Arten lehnt der Tab mit Meldung ab. Jede Messung bekommt einen eigenen Ordner `data/hcell/<Name>/`.
- Eine fehlende Schrittdatei steht unter der Vorschau; gezeichnet wird nur, was da ist.

### Kapazität und Effizienz

- Kapazität je Halbzyklus aus der Spalte „Charge“ (C → mAh: /3.6).
- Theoretische Kapazität aus dem Dateikopf (CAPACITY); ein eigener Wert gilt nur für diese Messung.
- Coulomb-Effizienz = Q_Entladen/Q_Laden desselben Zyklus.
- Erhalt = letzte/erste ausgewertete Entladekapazität; bei nur einem ausgewerteten Zyklus gibt es keinen.
- Mittlere Effizienz über die ausgewerteten Zyklen, Dauer über alle. Keine Glättung.
- Eine Messung: schwarze Quadrate, rote Kreise, blaue Dreiecke wie in der SI der Gruppe. Mehrere: eine Farbe je Messung (Laden gefüllter, Entladen offener Kreis, Effizienz Dreieck), in der Legende ein Block je Messung.

### Ausgelassene Zyklen

- Neue Messungen: der erste Zyklus zählt nicht (**Ersten Zyklus auslassen**), Bezug ist der nächste.
- Endete die Messung vor der eingestellten Zyklenzahl (weniger als 2 × CYCLES Halbzyklen), zählt auch der letzte nicht (**Abgebrochenen letzten Zyklus auslassen**).
- Ausgelassene Zyklen bleiben im Bild blass, in der Tabelle grau, in der CSV mit „evaluated“ = 0. Sie zählen auch nicht für Spannungs- und Energieeffizienz und den Fit.
- Ältere Auswertungen ohne diese Angaben zählen alle Zyklen, bis du **Neu auswerten** drückst.

### Kapazitätsverlust (Fit)

Ungewichtete lineare Regression der Entladekapazität über die ausgewerteten Zyklen mit Entladung; Standardfehler der Steigung s/√Sxx mit s² = SSR/(n − 2).

- Linear: Q = a + b·x, Verlust = −100·b/Q_fit(x₀). Bezug ist der Fitwert am ersten gefitteten Zyklus, als exakt genommen.
- Exponentiell: ln Q = a − k·x, Verlust = 100·(1 − e^(−k)), bezogen auf die jeweilige Kapazität. Der Fehler von k ist linear fortgepflanzt.
- Pro Zyklus ist x die Zyklusnummer. Pro Tag ist es ein eigener Fit gegen die Zeit am Ende der Entladung, keine Umrechnung.
- R² gilt in der gefitteten Größe (Q bzw. ln Q).
- **Letzte** nimmt so viele der letzten Zyklen (Vorgabe 5, mindestens 3), sonst **Alle ausgewerteten**.
- Ohne Fit steht der Grund da: „kein Fit, nur … ausgewertete Zyklen mit Entladung (mindestens 3).“ bzw. „kein Fit, eine Entladekapazität oder ihr Bezugswert ist nicht größer als null.“
- Ohne Zeiten: „Verlust nur pro Zyklus, das Ende der Entladung fehlt in den Daten.“
- `…_fade.csv`: Messung, Modell, je Zyklus oder Tag, Zyklen, n, Verlust [%], Standardfehler [%], R², Achsenabschnitt, Steigung, gefittete Größe.

### Spannungs- und Energieeffizienz

Je Halbzyklus Q = |∫I dt|, W = |∫E·I dt| und die ladungsgemittelte Spannung W/Q (Trapezsumme, keine Glättung). VE = Ē_Entladen/Ē_Laden, EE = W_Entladen/W_Laden = CE·VE (z. B. Yao, Lei, Shi, Ai & Lu, Nat. Energy 2021, 6, 582).

- Nur die Zellspannung ergibt eine Energie. Gegen eine Referenzelektrode gibt es nur die mittleren Potentiale und ihren Abstand.
- Weicht die Ladung aus der Schrittdatei um mehr als 1 % von der Kapazitätstabelle ab, wird der Halbzyklus nicht verwendet.
- Gemittelt wird über die gezählten Zyklen, ohne Standardabweichung (Zyklen sind keine Wiederholungen).

### Potential gegen Zeit

Ladekurven schwarz, Entladekurven rot, über die echte Zeit in h; die Achse ist zwischen nicht benachbarten Zyklen unterbrochen (Zahlen = echte Zeit), jeder Zyklus trägt „#n“. Automatisch: erster, zweiter und gleichmäßig verteilt bis zum letzten, höchstens fünf.

### Elektrolyse

- Q = ∫I dt als Trapezsumme, Vorzeichen wie aufgezeichnet.
- Untergrund nur als gemessene Blindkurve über dasselbe Zeitfenster: Q_netto = Q − Q_blind (Ladungen, nicht Punkt für Punkt).
- Die Blindkurve muss das Fenster abdecken und beim selben Potential (±5 mV) gemessen sein.
- Faraday-Ausbeute = z·n·F/|Q| (IUPAC Gold Book „current efficiency“; Bard & Faulkner, Electrochemical Methods, 2. Aufl. 2001, Kap. 11). F aus CODATA 2018.
- Mit der Stoffmenge des Edukts zusätzlich F/mol.
- Restströme werden nie geschätzt; Unsicherheit nur aus der eingetragenen der Stoffmenge.
- Das Potential kommt aus der Datei, wenn es dort konstant ist, sonst von dir.

## EPR-Tab (CW-EPR)

### Dateien lesen

- Bruker BES3T (.dsc + .DTA, z. B. Magnettech ESR5000/ESRStudio, Elexsys); 2D-Dateien ergeben ein Spektrum je Zeile.
- Zweispaltiger Text (Magnettech-MS400-Export). Nennt er keine Feldeinheit („[mT]“ oder „[G]“ im Kopf), wird sie angenommen: Feldwerte über 1500 gelten als G. Du kannst sie ändern (nötig z. B. für W-Band in mT).
- Mikrowellenfrequenz aus dem Dateinamen: `9p40GHz`, Zahlen mit mindestens drei Nachkommastellen (`…-9p412345-…`) und frei stehende Zahlen ab 8 (`-9p40`). Mengen wie `1p5mM` oder `1p0eq` sind keine Frequenz; ein Hinweis nennt sie.

### Dunkelspektrum und Verarbeitung

Hell − k·dunkel, auf dasselbe Feldraster interpoliert; Warnung, wenn Frequenz, Modulation oder Leistung abweichen. Reihenfolge danach: Basislinie, Bereiche ausblenden (z. B. das scharfe Radikalsignal), gleitender Mittelwert.

- **Polynom:** Grad 0–5, aus den Rändern des Sweeps oder gewählten signalfreien Bereichen.
- **Glatt:** Whittaker-Glätter (kleinste Quadrate mit Strafterm auf den zweiten Differenzen) mit einem robusten Gewichtungsschritt. Was schmaler als die Breite ist, bleibt Signal; das Rauschen bleibt das der Einzelmessung. Einseitige Linien verlieren etwas Höhe: bei einem Zwölftel der Breite Gauß bis etwa 4 %, Lorentz bis etwa 10 %. Der Methodentext nennt Verfahren, Breite und Literaturstelle.
- **Spline:** natürlicher kubischer Spline durch die Mittel der signalfreien Bereiche (mindestens zwei, kurz wählen), wie mit gesetzten Punkten in der Gerätesoftware.
- Ein Dunkelspektrum verdoppelt die Rauschleistung (Faktor √2 im Rauschen) und entfernt, was schon in ihm an Signal steckt.

### Simulationen

- EasySpin-Simulationen (B in mT, Intensität) werden per kleinsten Quadraten angepasst oder von Hand skaliert und sind gestrichelt. Aus einer Parameterdatei werden D und |E| in cm⁻¹ umgerechnet.
- Mehrere Simulationen einer Messung werden gemeinsam linear skaliert; Anteile aus dem Doppelintegral. Gestapelt liegt eine Simulation auf ihrer Messung; darunter gezeichnet ist der Abstand ein Vielfaches des Stapelabstands.
- Eigene S = ½-Simulation (Lösung, erste Ordnung): g, Gruppen äquivalenter Kerne (z. B. `2 14N 0.65; 4 1H 0.32`, a in mT; Isotope von ¹H bis ²⁰⁹Bi, z. B. ¹¹B, ⁷Li, ²³Na, ²⁷Al, oder `I=3/2`), ΔB_pp und Lorentz-Anteil.
- Fit: Levenberg–Marquardt nach einer Grobsuche, Amplitude linear. Beim gemeinsamen Fit (eine lineare Amplitude je Spezies) starten die aktuellen Werte, ohne Grobsuche. Keine Unsicherheiten.
- Kopplungen in MHz = a [mT] · (µ_B/h) · g mit dem gefitteten g (EasySpin rechnet mit g_e; der Unterschied ist g/g_e).
- Pseudo-Voigt: Summe aus Gauß- und Lorentz-Ableitung gleicher ΔB_pp, keine Faltung. Der Lorentz-Anteil ist nicht mit EasySpin-Breiten vergleichbar.
- Hyperfeinmuster nur erster Ordnung (bei großen Kopplungen, z. B. ⁵¹V, ⁵⁵Mn, Cu, verschieben sich g und a), keine Gewichtung von Isotopologen.
- Ein g, das vor einer Änderung der Feldkalibrierung oder Referenzfrequenz gefittet wurde, wird erst nach erneutem Fit wieder berichtet.
- Wird die Messung eines Fits entfernt, bleiben seine Zahlen gespeichert, stehen aber nicht mehr in Tabelle, Unterschrift und Methodentext.

### Feldkalibrierung

ΔB = B(g_fit) − B(g_lit) wird von allen anderen Messungen abgezogen; deren Fits liefern kalibrierte g-Faktoren. Die Kalibrierung gilt auch weiter, wenn ihre Messung entfernt wurde.

### Intensität, Zerfälle, Arrhenius

- Doppelintegral oder Peak-zu-Peak im Feldfenster, nach Dunkelspektrum und Basislinie; optional × T (Curie) und normiert. Die Zeit zählt ab dem frühesten Spektrum im Tab.
- Isotherm: I(t) = I₀·exp(−k·t), kleinste Quadrate auf den Intensitäten, 95-%-Intervall von k mit t-Quantil.
- Eine Serie sind die Messungen, deren Temperatur aus der Messdatei auf 1 K gerundet gleich ist; ab drei Spektren wird gefittet. **Fit bis Verlust** 15 % fittet, bis die Intensität 15 % unter dem ersten Punkt liegt.
- Arrhenius: ln k gegen 1000/T, ungewichtete Gerade, ein Punkt je Temperatur. Ein 95-%-Intervall gibt es erst ab drei Temperaturen; die Striche an den Punkten sind die Intervalle von k.
- Peak-zu-Peak unterschätzt k, sobald das Signal im Rauschen verschwindet; dann Doppelintegral oder **Fit bis Verlust** nehmen.
- Die Bildunterschrift dieser Ansichten sagt, was aufgetragen ist (Größe, Feldfenster, Normierung, Temperaturen), und nennt nur Werte gezeigter Fits.

### Thermischer Zerfall bei konstanter Heizrate

Nachbau des MATLAB-Skripts der Gruppe. Intensität als Peak-zu-Peak, Doppelintegral oder Gauß + Gerade an ein Merkmal (z. B. das X-Merkmal bei 487 mT), × T, Feld auf eine Referenzfrequenz skaliert (z. B. 9.3 GHz), Temperaturkorrektur (z. B. −1.5 K). Dann E_a und A aus I(T) = exp(−A·∫exp(−E_a/RT)/β dT), β aus dem mittleren Temperatur- und Zeitschritt.

Zielfunktion: kleinste Quadrate (Vorgabe, belastbares 95-%-Intervall mit t-Quantil) oder „wie Skript“ (√|r|, nur zum Vergleich mit alten Zahlen; empfindlich gegenüber dem Optimierer, das Intervall unterschätzt die Unsicherheit stark). E_a und ln A sind fast vollständig korreliert.

### Spinzählung

Referenzen sind die Messungen mit bekannter Konzentration. Ihr Doppelintegral gegen c gibt ab drei verschiedenen Konzentrationen eine Ausgleichsgerade mit Achsenabschnitt, mit einer oder zwei eine Gerade durch den Ursprung. Nur Doppelintegral, ohne I·T. Keine Unsicherheiten und keine Umrechnung; alle Spektren brauchen gleiche Modulation, Leistung, Temperatur, Füllhöhe und dürfen nicht gesättigt sein.

### Spindichte und Hyperfein aus einer Rechnung

- Gaussian 16, offenschalig: Mulliken-Spinpopulationen und Fermi-Kontakt-Kopplungen stehen in jeder Ausgabe, Dipolkopplungen mit `Prop=EPR`.
- Aus einer Molden-Datei werden Spindichte und SOMO gerechnet; ein Cube wird gezeigt, wie er ist. Dateien mit anderen Atomen oder Koordinaten (± 0.02 Å) und Ausgaben anderer Programme werden abgelehnt.
- ORCA (`.out`): 4.0–4.2, 5.0 und 6.0 an echten Ausgaben geprüft. 6.1 wird mit dem 6.0-Layout gelesen (laut ORCA-6.1-Dokumentation unverändert), noch nicht an einer echten Ausgabe geprüft; beide Reiter zeigen einen Hinweis, Werte gegen die Ausgabe vergleichen. Andere Versionen und abweichende Nucleus-Zeilen oder Tabellenköpfe werden mit Meldung abgelehnt.
- Spinpopulationen aus dem letzten Block „MULLIKEN ATOMIC CHARGES AND SPIN POPULATIONS“; Kopplungen aus dem Hyperfeinblock (nur mit `%eprnmr`, je Element eine Zeile). Ohne ihn werden nur die Spindichten gelesen; der Reiter **Hyperfein** nennt die fehlende Eingabe.
- Isotrope Kopplung = A(FC) (wie in der Gaussian-Ausgabe), G aus MHz mit g_e. Dipol-Hauptwerte aus A(SD) nur für Kerne ohne `aorb` (mit `aorb` stünde A(SD) im Achsensystem des Gesamttensors). Bei mehreren Jobs zählt das Rechenniveau des Jobs mit Hyperfeinblock. Kerne ohne Ausgabe bleiben leer.
- Molden-Dateien: `orca_2mkl Name -molden`; Cube-Dateien: `orca_plot`.
- Spinpopulation je Atom in Prozent der Summe aller Atome, mit Vorzeichen (zusammen 100 %). Im Bild stehen Werte ab der Schwelle, in ganzen Prozent.
- Zugeordnete Kerne einer Gruppe werden mit Vorzeichen gemittelt („avg.“); bei Kernen an einem gemeinsamen Atom (Methyl) zeigt der Pfeil auf dieses Atom. Im Bild stehen Beträge, mit **Vorzeichen** vorzeichenbehaftet. Experimentelle Werte haben keines. Weicht die Zahl der Kerne von der Simulation ab, steht ein Hinweis.
- Nicht zugeordnete Kerne stehen einzeln, ab **Ab Kopplung** und nur für die Elemente unter **Kerne** (leer: die der Simulation, ohne Simulation alle außer C und O). Die CSV enthält immer MHz, G und Dipolwerte.

### EasySpin-Skript

Startskript für `garlic` (isotropes Lösungsspektrum, `.m`): Kerne, Anzahl und Kopplungen in MHz der zugeordneten Gruppen (ohne Zuordnung die einzeln im Bild stehenden), g aus dem S = ½-Fit, Frequenz und Feldbereich aus dessen Messung.

Ohne gültigen Fit bleibt `Sys.g` ein auskommentierter Platzhalter, es wird kein Wert geraten; ebenso Frequenz und Bereich ohne Messung. `Sys.lwpp` ist immer selbst zu setzen. Anisotrope Tensoren werden nicht ausgegeben. Der Dateiname enthält nur Buchstaben, Ziffern und Unterstriche (z. B. `S3_1_EPR_easyspin.m`).

### Export und Bildunterschrift

- Je Messung zweispaltiger Text in voller Auflösung nach Dunkelspektrum, Basislinie und Glättung, ohne Normierung und ausgeblendete Bereiche, mit `%`-Kopfzeilen zu Frequenz, Temperatur und Verarbeitung.
- `…_intensity.csv`: Spalte `role` (Referenz, Probe, Messung), x und y mit Einheiten, Kalibriergerade und Zerfalls-/Arrhenius-Fits als Zeilen mit Parameter, Wert und Intervall.
- Export und SI enthalten beide Abbildungen der Rechnung; die Unterschrift nennt Isowert und Rechenniveau.
- **Kopplungen in:** MHz mit dem gefitteten g, mT oder G als Aufspaltung; G gilt auch im Methodentext.
- **Messparameter** („Experimental conditions: …“) nennt nur, was in allen gezeigten Messungen steht und gleich ist (Bruker BES3T; Textdateien enthalten diese Angaben nicht).

## X-Ray-Tab

### CIF lesen

Elucida liest die CIF selbst: Zelle, Koordinaten, U_iso/U_ij, Besetzung, PART, Symmetrieoperationen sowie `_geom_bond`, `_geom_angle` und `_geom_torsion`.

### ORTEP-Abbildung

- Mercury-Stil: schattierte Schwingungsellipsoide, Vorgabe 50 % Aufenthaltswahrscheinlichkeit, exakt projiziert, mit den Hauptachsen-Ellipsen.
- Schwarze Bindungen, fette Labels, H-Atome als kleine schattierte Kugeln.
- Der flache Olex2-Stil gilt auch in PDF, SVG, PNG und Word.
- Atomfarben sind je Element wählbar, Vorgabe sind die Olex2-Farben.
- Die Startansicht überdeckt möglichst wenige Atome.

### Standardabweichungen

Standardabweichungen kommen nur aus der CIF. Aus Koordinaten berechnete Werte, zum Beispiel Diederwinkel ohne `_geom_torsion`, erhalten keine.

### Tabellen und Bildunterschrift

- Zahlen stehen genau wie in der CIF, die Raumgruppe kursiv mit Tiefstellung, die Restelektronendichte mit echtem Minuszeichen.
- In der Parametertabelle stehen gleichnamige Atome nebeneinander. Der Export schreibt zusätzlich CSV und Excel.
- Beispiel für die Unterschrift: „… Displacement ellipsoids are drawn at the 50 % probability level; co-crystallised THF omitted, Dipp groups shown as wireframe without hydrogen atoms for clarity. …“

### Vergleich mit Rechnung

- **Zuordnung:** gleiche Summenformel, gleiche Verknüpfung der Schweratome, gleich viele H an jedem Schweratom. Passt etwas nicht, nennt der Hinweis die Stelle, und es gibt keine Zuordnung.
- **Mehrdeutigkeit:** Bei gleichwertigen Zuordnungen (Symmetrie) gilt die mit der kleinsten RMSD der Schweratome nach Überlagerung. Ergeben gleich gute Zuordnungen verschiedene Werte, nennt der Hinweis die Parameter.
- **Spalte:** Der Kopf ist die Methode, bei einer reinen xyz „calc.“. Bindungslängen haben 3, Winkel 1 Nachkommastelle, ohne Standardabweichung. Δ ist Rechnung − Kristall.
- **Excel, CSV, Word:** dieselben Werte. Word nennt in einer Fußnote die Geometrie (Gasphase oder solvatisiert, wie die Rechnung angibt) und die RMSD.
- Mit Rechnung stehen die Werte immer in der Tabelle, nicht in der Bildunterschrift.

### Packung

- Gezeigt wird die Elementarzelle mit ganzen Molekülen: entweder mit dem Schwerpunkt in der Zelle oder mit mindestens einem Atom darin.
- Gezeichnet werden Zellkanten und Achsen *a*, *b*, *c*; die Achse zum Betrachter bleibt unbeschriftet. Ellipsoidstil, Farben und Hintergrund wie im Molekülbild. Drehen mit der Maus schaltet auf „Frei gedreht“.
- **Kontakte:** je Molekülpaar der kürzeste Abstand unter der Summe der van-der-Waals-Radien (Bondi 1964) plus Toleranz. Elemente ohne Bondi-Radius werden nicht vorgeschlagen.
- **Ringe:** Schwerpunktabstände ebener 5- bis 7-Ringe (Cg···Cg bis zum eingestellten Wert, mit Versatz). Ebenenabstände nur für parallele Ringe (innerhalb „Parallel bis“), sonst der Winkel.
- Die Unterschrift nennt Blickrichtung, Regel und Abstände; mehr als acht Abstände kommen in eine Tabelle.
- In der SI und im Export (`…_packing`) folgt das Packungsbild dem Molekülbild. Die Karte ist im Tab **Export** zunächst nicht gewählt.

### Pulverdiffraktogramm

- Reflexlagen aus der Zelle. Intensitäten |F|²·Lp jedes einzelnen Reflexes, die Multiplizität ist damit enthalten.
- F aus allen Atomen der Elementarzelle: Symmetrieoperationen der CIF, Besetzung fehlgeordneter Teile, isotrope oder anisotrope Auslenkungsparameter.
- Atomformfaktoren aus den International Tables Vol. C (Cromer–Mann-Koeffizienten), ohne anomale Dispersion.
- Lorentz-Polarisationsfaktor für Bragg–Brentano ohne Monochromator.
- Strahlung Cu (Vorgabe), Mo, Co, Fe, Cr oder Ag Kα; Kα2 mit halber Intensität an- oder abschaltbar.
- Profil Pseudo-Voigt mit eingegebener Halbwertsbreite (° 2θ) und Lorentz-Anteil η. Bereich „auto“ ist der Bereich der Messung.
- Skaliert wird auf das stärkste Maximum. Die Messung bleibt unverändert.
- Temperatur der Strukturbestimmung wird genannt. Zellausdehnung und bevorzugte Orientierung werden nicht korrigiert.
- Die Abbildung zeigt Reflexmarken (Kα1). SI: Abbildung, Unterschrift und ein Methodensatz mit der Quelle der Formfaktoren nach dem Packungsbild. Export: `…_pxrd` mit CSV der Reflexe und des berechneten Diffraktogramms.

### HOMA

- HOMA = 1 − (1/*n*) Σ α (*R*opt − *R*i)², Bindungslängen aus den Atomkoordinaten.
- *R*opt und α je Bindungstyp nach Krygowski (J. Chem. Inf. Comput. Sci. 1993; CC, CN, CO, CP, CS, NN, NO) oder HOMAc (Arpa, Stafström, Durbeej, J. Org. Chem. 2025; nur CC, CN, NN, CO).
- Für Ringe mit nur einem Bindungstyp stehen EN und GEO daneben (HOMA = 1 − EN − GEO, Krygowski & Cyrański 1996).
- Ein Ring mit einem Bindungstyp ohne Literaturparameter (z. B. C–B, C–Si, Metall) bekommt keinen Wert, sondern den Hinweis, welche Bindung fehlt.
- Für HOMA wird keine Standardabweichung angegeben.
- Die SI-Karte bringt die Tabelle mit Formel und Zitaten; sie ist zunächst nicht gewählt. Der Export enthält `…_HOMA.csv` unabhängig von dieser Wahl.

## DFT-Tab

### Dateien und Messen

- Dateien aus einer PowerShell-Umleitung (UTF-16) werden erkannt.
- Gemessene Werte stammen aus der Geometrie: Abstände mit 3, Winkel mit 1 Nachkommastelle.
- Atomradius und Bindungsdicke wirken in den Kugel-Stab-Stilen relativ zum Standard. Zählung ab 0 (ORCA) ist wählbar.

### Nummerierung von einer Vorlage

Schweratome werden über das Bindungsnetz zugeordnet, symmetrische Moleküle über die kleinste Abweichung nach Überlagerung. H-Atome folgen ihrem Nachbaratom. `xyz speichern …` lässt die Zeilen unverändert und sortiert nur um.

### Ladungen

ORCA: Mulliken und Löwdin. Gaussian: Mulliken. Gelesen wird der letzte Block (Endgeometrie), je vorhandenem Schema eine Spalte, in der Nummerierung des Tabs. Die Tabelle zeigt drei Nachkommastellen, `…_charges.csv` alle gedruckten Stellen. Hirshfeld fehlt, weil keine geprüfte Ausgabe vorliegt.

### SI-Text

- Inhalt: Name, Abbildung, Ladung, Multiplizität, Punktgruppe, kartesische Koordinaten, E_el, H, G (ZPE-Spalte optional).
- Wahlweise Eingabezeile (je Struktur oder einmal als „Computational details“), Konvergenztabelle des letzten Zyklus und Frequenzergebnis.
- Alle Werte exakt wie in der Ausgabe.
- Gewarnt wird bei abgebrochenen Rechnungen, nicht konvergierter Optimierung und imaginären Frequenzen.
- Bei CPCM steht nur der dielektrische Beitrag da; eine Solvatationsenergie braucht die Gasphasenrechnung.

### Energietabelle

- Je Rechnung N_imag, E_el, Kernabstoßung E_nuc, H, G, thermische Korrektur H_corr und Entropiekorrektur −TS in Hartree, dazu Programm mit Version.
- ORCA druckt keine H-Korrektur, Gaussian kein −TS in Hartree; dann steht ein Strich.
- Die Tabelle kommt über die ganze Breite in die Word-SI und als `…_energies.csv` in den Export.
- Die xyz-Datei `…_structures.xyz` enthält Name und E_el in der Kommentarzeile. Im Datenpaket liegt sie als `DFT/structures.xyz`.
- Vorhandene Eingabedateien kommen ins Datenpaket.

### Orbitalflächen

Die Schwellen folgen IboView: Anteil der Dichte (Fläche umschließt diesen Anteil von |ψ|², Vorgabe 80 %) oder fester Isowert ±ψ in a.u. (Vorgabe 0.01, üblich 0.02–0.05). Stellen und Schrittweite wie in IboView.

### Orbitalübersicht und aktiver Raum

- Jedes Orbital hat Ansicht, Größe, Fläche und Farbe der Einzelansicht. α und β stehen getrennt.
- Die SI-Unterschrift nennt Bereich, Isowert oder Dichteanteil und, bei geladener Ausgabe, die Methode.
- In der SI richtet sich die Spaltenzahl nach der Satzbreite, die Schrift wird nie verkleinert. Passt die Tafel nicht auf eine Seite, wird sie zwischen zwei Zeilen geteilt („Figure S1 (continued)“). Spalten und Breite des Tabs gelten nur für den Bildexport.
- Der Export enthält die Orbitale als eingebettete Bilder.
- Aktiver Raum: Bei State-Averaged CASSCF gehören Orbitale und Besetzungen zur gemittelten Dichte. Die Unterschrift nennt die berechneten Zustände nur, wenn die Ausgabe sie vollständig auflistet.

### Energieprofil

- G mit Einzelpunkt: G = E(SP) + (G − E_el).
- ΔG, ΔH, ΔE in kcal mol⁻¹, wahlweise kJ mol⁻¹ oder eV (umgerechnet für Bild, Achse und Unterschrift), eine Nachkommastelle. Stufen mit gestrichelten Verbindungen.
- Unterschrift: „… calculated at the <Einzelpunkt>//<Geometrie> level of theory“.
- **Multireferenz** (ORCA 6 CASSCF, NEVPT2, SORCI, als Einzelpunkt oder selbst): Vorgabe ist die höchste Theorie der Datei, NEVPT2 vor CASSCF, Root 0. Genommen wird nur die elektronische Gesamtenergie des Zustands.
- G und H addieren die thermische Korrektur der eigenen Frequenzrechnung des Plateaus. Fehlt sie, zeigt das Plateau die elektronische Energie, mit Hinweis und Satz in der Unterschrift. Die Unterschrift nennt Methode und Root.
- **IRC** (ORCA): x ist die Reaktionskoordinate in Å (Summe der kartesischen Verschiebungen, nicht massengewichtet; TS = 0) oder eine Bindungslänge. Mehrere IRCs stehen nacheinander, Barrieren beziehen sich auf den Übergangszustand.
- Ein früher im DFT-Tab einer Verbindung gespeichertes Profil bleibt in der Projektdatei; bearbeiten lässt es sich nur im Reaktionspfad.
- Atome und Ladung müssen über den ganzen Pfad gleich sein. Ändert sich die Teilchenzahl, nennt die Unterschrift den Standardzustand.

### Zusammengesetzte Energien

- Jede Datei wird nach Geometrie, Lösungsmittel und Methode zugeordnet.
- Geprüft werden Atome, Geometrie, Ladung, Multiplizität, gleiche Methode je Summand und doppelt gezähltes Lösungsmittel.

### NICS

- NICS und NICSzz (entlang der Normalen der Ringebene) je Punkt, Mittel ober- und unterhalb.
- Die Unterschrift beschreibt den Scan aus den Koordinaten der Bq: parallel zur Molekülebene in einer Höhe, entlang der Ebenennormalen (Höhenbereich) oder neutral „along the scan path“.
- 3D-Gitter: ab 200 Bq je Datei, auch über Teilrechnungen wie `…_3D_NICS_0001.log` bis `…_0016.log`. Fehlt eine oder passen die Geometrien nicht, wird das Gitter abgelehnt und die Zahl der Punkte genannt.
- Sind Scan und Gitter geladen, bestimmt die Wahl in der Ansicht nur die Vorschau; Export und SI enthalten beide. Das Gitter wird zusätzlich als Cube-Datei exportiert (NICS in ppm).

### ACID

- Gelesen wird nur der Aufbau, den AICD 3.0.4 mit geglätteter Fläche schreibt (Netz aus `smooth_triangle`, Pfeile als Zylinder und Kegel). Andere Dateien werden abgelehnt.
- `Isoober.inc` enthält Fläche, Pfeile, Magnetfeld und Aufruf, `Molekuel.inc` die Atome.
- Bei `IOp(10/93=2)` steht in der Unterschrift „considering only the selected orbitals“.
- Der Isowert kommt aus dem Aufruf in der Datei, nur wenn die Magnetfeldrichtung dort zum Feldpfeil passt. Sonst fehlt er in der Unterschrift.
- Pfeile werden um ihren Anfang skaliert. Pfeildichte dünnt nur aus, nichts wird neu berechnet.
- Magnetfeld B erscheint unten links als Pfeil oder Kreis mit Punkt (zum Betrachter) bzw. Kreuz (vom Betrachter weg).
- Cube-Variante: Vorgabe-Isowert 0.045, Fläche gelb. Ein Cube mit negativen Werten (Orbital, Spindichte) wird abgelehnt. Sind AICD-Dateien geladen, gelten diese.
- Export und SI enthalten die Abbildung mit Isowert, Rechenniveau und den Zitaten der ACID-Methode.

### NBO

- Die CML-Datei wird mit in die Verbindung kopiert.
- Das Bild zeigt natürliche Ladungen an den Atomen und gesamte NRT-Bindungsordnungen an den Bindungen; Bindungen zu H nur mit „H beschriften“.
- Die NBO-Liste lässt CR und RY weg. E(2) ist absteigend sortiert. NRT zeigt Gewichte mit den Änderungen gegenüber RS 1 und Bindungsordnungen ab der Schwelle.
- Wiberg: Bindungen ab der Schwelle und Summen je Atom; die CSV enthält die volle Matrix.
- Weder NRT-Bindungsordnungen noch die Wiberg-Indizes der NBO-Analyse sind die IAO-Wiberg-Bindungsordnungen, die das Orbitalbild aus einer Molden-Datei berechnet.
- Offenschalig: NPA bekommt die Spalte „Spindichte (NPA)“, im Bild mit Vorzeichen. NBO-Liste und E(2) gibt es nur je Spin; „Gesamt“ zeigt α und β untereinander. Laut Hinweis der App sind diese beiden nur am Layout von NBO 6 (Gaussian) geprüft: vergleiche die Werte mit der Ausgabe.
- Nicht gelesen: andere NBO-Versionen, Gaussian- und GENNBO-Ausgaben, NRT offenschaliger Rechnungen, Multiplizität 3 und höher.
- „Darstellung zurücksetzen“ setzt auch die NBO-Darstellung zurück; Dateien, Schwellen der Tabellen und der Spin der Wiberg-Tabelle bleiben.

### Multireferenz

- Energien, Konfigurationsgewichte und Besetzungen stehen wie in der Ausgabe.
- SORCI: gezeigt wird der abschließende DDCI3-Schritt. Die Energien enthalten ORCAs Korrekturen, CI-Energie und Korrektur stehen daneben.
- ΔE_ST wird zwischen gewähltem Singulett und Triplett desselben Blocks gebildet.
- Der Diradikalindikator ist y₀ = n(LUNO), nur für natürliche Orbitale eines konvergierten Singulettzustands.
- Unvollständige oder abgebrochene Ausgaben werden gemeldet.
- Im TD-DFT-Tab sind MR-Spektren nach Methode und Block wählbar. SORCI nur, wenn die Ausgabe für den DDCI3-Schritt eine Absorptionstabelle druckt; Anregungsenergien und Oszillatorstärken wie gedruckt.
