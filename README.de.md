<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/icon-dark.png">
    <img src="assets/icon.png" alt="Elucida" width="104">
  </picture>
</p>

<h1 align="center">Elucida</h1>

<p align="center">Von der Messdatei zur Supporting Information.</p>

<p align="center">
  <a href="https://github.com/robinesken97/elucida/releases/latest"><img src="https://img.shields.io/github/v/release/robinesken97/elucida?label=aktuelle%20Version" alt="aktuelle Version"></a>
  <img src="https://img.shields.io/badge/Windows%20%7C%20macOS%20%7C%20Linux-informational" alt="Windows, macOS, Linux">
  <a href="LICENSE"><img src="https://img.shields.io/badge/Lizenz-AGPL--3.0-blue" alt="AGPL-3.0"></a>
  <a href="https://doi.org/10.5281/zenodo.25569725"><img src="https://img.shields.io/badge/DOI-10.5281%2Fzenodo.25569725-blue" alt="DOI"></a>
</p>
<p align="center">
  <a href="#herunterladen">Herunterladen</a> &nbsp;·&nbsp;
  <a href="#zur-ersten-abbildung">Erste Schritte</a> &nbsp;·&nbsp;
  <a href="docs/manual.de.md">Handbuch</a> &nbsp;·&nbsp;
  <a href="CHANGELOG.de.md">Änderungen</a> &nbsp;·&nbsp;
  <a href="README.md">English</a>
</p>

<p align="center">
  <img src="docs/screenshots/welcome_dark_de.png" alt="Startbildschirm mit einem Projekt und seinen Verbindungen" width="900">
</p>

Elucida ist ein Desktop-Programm für Chemikerinnen und Chemiker, die neue Verbindungen herstellen und charakterisieren.
Es liest die Dateien der Messgeräte, wertet sie aus, zeichnet Abbildungen für Publikationen und setzt daraus die
Supporting Information als Word- oder PDF-Datei zusammen. Jede Verbindung hat ihren Ordner, ein Projekt fasst die Verbindungen
einer Veröffentlichung zusammen. Alles läuft auf dem eigenen Rechner, Rohdaten werden nicht verändert.

## Was es kann

| Methode | Auswertung |
|---|---|
| Synthese | Reaktionsschema, Vorschrift, Prüfung der Mengen |
| NMR | Verarbeitung von 1D- und 2D-Daten, Signale, Integrale, Kopplungen, MNova-Abbildungen |
| IR, Raman, Elementaranalyse, HRMS | Banden und Zuordnung, Prüfung der Analyse, Isotopenmuster |
| HPLC, TGA, DSC | Peakflächen, ee und dr, Massenverlust, Schmelzenthalpie |
| UV-Vis, Fluoreszenz, Kinetik | ε aus Verdünnungsreihen, Quantenausbeute, Lebensdauer, Bindungskonstante, Eyring |
| TD-DFT | Messung und Rechnung in einem Bild, Übergangsorbitale |
| CV, SEC, H-Zelle, Elektrolyse | E½, Diffusion und k⁰, Spektroelektrochemie, Zyklen, Faraday-Ausbeute |
| EPR | Korrektur, Simulation, Hyperfeinkopplungen, Kinetik |
| X-Ray, DFT | Molekülbilder, Packung, Pulverdiffraktogramm, Orbitale, Energien, NICS, ACID, NBO |
| Projekt | Vergleiche über Verbindungen, Reaktionspfade, Gesamt-SI, Datenpakete fürs Repositorium |

Abbildungen gibt es als SVG, PDF, PNG und PowerPoint, Werte als CSV und Excel. Die SI folgt wahlweise den Vorgaben
eines Verlags. Die Oberfläche ist deutsch oder englisch, hell oder dunkel.

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/eps_dark_de.png" alt="UV-Vis-Tab"><br><sub>UV-Vis: ε aus der Verdünnungsreihe</sub></td>
    <td width="50%"><img src="docs/screenshots/cv_dark_de.png" alt="CV-Tab"><br><sub>Cyclovoltammetrie</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/dft_dark_de.png" alt="DFT-Tab"><br><sub>DFT: Geometrie mit HOMO</sub></td>
    <td><img src="docs/screenshots/project_dark_de.png" alt="Projektseite"><br><sub>Projekt mit seinen Verbindungen</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/nmr_dark_de.png" alt="NMR-Tab"><br><sub>NMR: Spektren und ihre Abbildung</sub></td>
    <td><img src="docs/screenshots/si_dark_de.png" alt="SI-Aufbau"><br><sub>SI-Aufbau mit Vorschau der Word-Seiten</sub></td>
  </tr>
</table>
<sub>Alle Bilder zeigen das Beispielprojekt mit erfundenen Daten.</sub>

## Herunterladen

Die Datei für das eigene System aus dem [aktuellen Release](https://github.com/robinesken97/elucida/releases/latest)
laden und entpacken. Installation und Python sind nicht nötig.

| System | Datei | Starten |
|---|---|---|
| Windows | `Elucida-windows-x64.zip` | `Elucida\Elucida.exe` |
| macOS, Apple Silicon | `Elucida-macos-arm64.zip` | `Elucida.app` |
| macOS, Intel (ab macOS 14) | `Elucida-macos-x64.zip` | `Elucida.app` |
| Linux | `Elucida-linux-x64.AppImage` oder `.tar.gz` | ausführbar machen, dann starten |

Hauptsächlich genutzt und getestet wird Elucida unter Windows. Die Pakete für macOS und Linux durchlaufen automatische
Prüfungen, von Hand ist 2.0.0 dort noch wenig erprobt.
Die App ist nicht signiert, deshalb warnt das System beim ersten Start. Wie man sie trotzdem öffnet, steht im
[Handbuch](docs/manual.de.md#herunterladen-und-starten).

## Zur ersten Abbildung

1. **Neu → Neue Verbindung** auf dem Startbildschirm, Projekt wählen und Namen eingeben.
2. Im Tab **Verbindung** die Struktur zeichnen oder eine ChemDraw-Datei laden.
3. Messdateien ins Fenster ziehen. Elucida legt sie in den passenden Tab.
4. Unter der Abbildung ein Thema wählen und einstellen. Texte, Strukturen und Legende lassen sich im Bild ziehen.
5. Oben rechts **Exportieren**.

Zum Ausprobieren ohne eigene Daten: **Hilfe → Beispielverbindung ansehen**.

## Unterstützte Daten

| Methode | Dateien |
|---|---|
| Strukturen | ChemDraw CDXML, Zeichnungen aus dem Programm |
| NMR | Bruker TopSpin, MNova (`.mnova`, SVG, EMF, Bericht) |
| IR, Raman | Bruker OPUS, JCAMP-DX, Text |
| HRMS | Bericht als `.docx` oder PDF, Bruker `.d`, mzML |
| HPLC, TGA, DSC | LabSolutions, ChemStation, Chromeleon, Empower, NETZSCH, TA Instruments, Mettler-Toledo, PerkinElmer (TGA), Text |
| UV-Vis, Fluoreszenz | Cary (CSV, TXT, `.DSW`, `.BSW`), Cary Eclipse (CSV, `.FBSW`) |
| CV, SEC, H-Zelle | Gamry `.DTA`, EC-Lab `.mpt`, CH Instruments, Autolab NOVA, PSTrace, B&W Tek BWSpec, Text |
| EPR | Bruker BES3T, Magnettech-Text, EasySpin-Simulationen |
| X-Ray | CIF, gemessene Pulverdiffraktogramme als Text |
| Rechnungen | xyz, ORCA, Gaussian, Molden- und Cube-Dateien |

Welche Varianten gelesen werden und wo die Grenzen liegen, steht im
[Handbuch](docs/manual.de.md#unterstützte-daten). Unbekannte Varianten lehnt Elucida ab, statt zu raten.

## Dokumentation und Rückmeldung

Das [Handbuch](docs/manual.de.md) beschreibt alle Tabs und Einstellungen. Formeln, Schwellen und Literatur stehen in
[Wie Elucida rechnet](docs/methods.de.md), kurze Abläufe in den [Anleitungen](docs/manual.de.md#anleitungen).

Fehler und fehlende Formate bitte als
[Issue](https://github.com/robinesken97/elucida/issues) melden, mit Gerät und Softwareversion. Keine unveröffentlichten
Messdaten anhängen.

## Zitieren

Wer Elucida für eine Veröffentlichung nutzt, kann es so zitieren (die Version steht unter **Hilfe → Über**):

> R. Esken, *Elucida*, Version 2.0.2, Zenodo, 2026, https://doi.org/10.5281/zenodo.25627649

Diese DOI gehört zu genau dieser Version. Jede Version hat ihre eigene; alle zusammen stehen unter
[10.5281/zenodo.25569725](https://doi.org/10.5281/zenodo.25569725).

## Aus dem Quelltext bauen

Python 3.12. `tools/build_drawing.py` holt einmal den Zeicheneditor (mit Prüfsummen), `tools/build_nmr.py` baut die
NMR-Seite (Node.js 22 oder neuer).

```bash
pip install -r requirements.txt
python tools/build_drawing.py
python tools/build_nmr.py
python Elucida.py                                             # aus dem Quelltext starten
QT_QPA_PLATFORM=offscreen python Elucida.py --selftest out    # Selbsttest, muss mit „OK“ enden
python tools/build.py                                         # fertige App in dist/ (braucht pyinstaller)
```

## Lizenz

© 2026 Robin Esken. Elucida steht unter der [AGPL-3.0](LICENSE), ohne Gewährleistung. Mitgelieferte Bestandteile anderer, darunter der
Zeicheneditor ReShiki, Teile von openNMR und die Schrift Inter, stehen mit ihren Lizenzen in
[THIRD-PARTY-NOTICES](THIRD-PARTY-NOTICES.md).
