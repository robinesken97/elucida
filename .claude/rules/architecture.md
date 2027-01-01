---
paths:
  - "elucida/**"
  - "tools/**"
  - "tests/**"
  - "Elucida.py"
---

# Architektur

Module im Paket `elucida/` (Pfade in der Tabelle relativ dazu, außer `Elucida.py` und `tools/`); Importe absolut
(`from elucida.tabs import cv as CV`).

| Datei | Inhalt |
|---|---|
| `Elucida.py` | Startdatei (`python Elucida.py`, auch `python -m elucida`); Einstieg für PyInstaller. |
| `elucida/__init__.py` | `APP_NAME`, `APP_VERSION` (nur hier pflegen), `ROOT` (Repo-Wurzel; gebaut `sys._MEIPASS`). |
| `app/main_window.py` | Hauptfenster, ε-Tab, Projektlogik, Undo/Redo (JSON-Snapshots von `get_state`), Autosave, `si_char_parts` (Zeilen mit Art). |
| `selftest.py` | `selftest()`, `make_selftest_inputs` (nur Selbsttest; das Beispielprojekt erzeugt seine Daten selbst in `app/demo.py`). Neue Funktion → eigener Abschnitt. |
| `core/uvvis.py` | `DEFAULTS`, Reader (Cary CSV, DSW/BSW/FBSW via `parseuv_lite`, Eclipse CSV), Basislinie, Peak-/Schultersuche, `linfit`, `evaluate`, `Figure` (Platzierung über FreeSpace-Raster, gespeicherte Positionen zuerst reservieren), Export, `Dragger`. |
| `tabs/base.py` | `CanvasHost` (Vorschau maßstabsgetreu, dynamische DPI), `FigureTab` (Basis inkl. `methods_text`/`methods_button`, Export `_methods.txt`), Overlay- und Fluoreszenz-Tab. |
| `core/tddft.py` | TD-DFT-Parser (ORCA/Gaussian), Verbreiterung, `SimpleFigure`, Fotopaar mit Pfeil. |
| `core/images.py` | Bilder laden (HEIC, EXIF), Hintergrund entfernen (ISNet-ONNX → GrabCut → Rand), Struktur-Rendering (PyMuPDF), Vektor-Overlay in PDF/SVG. |
| `core/chem.py` | CDXML über RDKit: Formel, Molmasse, Ersatzzeichnung. |
| `app/project.py` | Projektordner (siehe `project.md`): `data_sub`, `STRUCTURES`, Exporte über `staging` → `place_exports` (Art nach `export_kind`), Namen `export_stem`, `work_dir` (.elucida), relative Pfade, Backup. |
| `app/demo.py` | Beispielprojekt (Hilfe-Menü, künstliche Daten). |
| `si/excel.py` | Excel-Report (openpyxl, neu aufgebaut 1.0, Nutzerwunsch „übersichtlich“): drei Blätter – Ergebnisse (Tabelle wie in der App, ε aus Excel-Formeln zur Kontrolle, zwei Diagramme im Stil der Abbildung: Farben/Achsen/Bereiche aus `cfg`), Rechnung (alle Banden nebeneinander, „im Fit“ änderbar, Regression als Formeln, Zwischenwerte grau), Spektren (Daten). Kein Gitter, Aussehen nur über die Konstanten oben im Modul; Diagrammdaten in verborgenen Spalten (`visible_cells_only = False`) als Zahlen, nicht als Formeln (openpyxl schreibt keine Formelergebnisse, die geschützte Ansicht rechnet nicht); das Diagramm folgt einem geänderten ‚im Fit‘ darum nicht; alle Regressionsgeraden als **eine** Reihe (Excel blendet einzelne Legendeneinträge nicht aus, geprüft). Sprache = Programmsprache. In Excel prüfen: Datei öffnen, Formelwerte gegen die App. |
| `tabs/cv.py` | Cyclovoltammetrie: Gamry-.DTA-Leser (CURVEn oder CURVE+Cycle), `analyze_couple` (E_pa/E_pc/E½/ΔE_p, Nicholson), `suggest_couples`, Randles-Ševčík, `CVTab`. |
| `tabs/sec.py` | Spektroelektrochemie: BWSpec-Leser (λ aus coefs_a0…a3), Potential je Spektrum über Uhrzeit (Gamry DATE/TIME + T), scheinbarer Nernst-Fit (Raster E½/n), `SECTab`. |
| `tabs/hcell.py` | H-Zelle (Laden/Entladen): `cycle_rows`/`summary` (Kapazität, % von Q_theo je Messung, CE), `auto_cycles`/`parse_cycles`, `ref_axis`, `HCellFigure` (zweite Skala rechts, unterbrochene Zeitachse, Punktlegende), `HCellTab`. Leser in `formats/gamry_cycling.py`. |
| `tabs/uvkin.py` | UV-Vis-Kinetik: `UVKinTab` (Zeilen je Spektrum mit Reihe, Ansichten Spektren über die Zeit / Absorbanz gegen Zeit, Fit erster Ordnung über `EPR.fit_first_order`, Ergebnisseite, `_kinetics.csv`), `value_at`, `auto_unit`, `series_from_name`; Zeiten aus `core.cary_times`. |
| `tabs/fluo_tau.py`, `core/lifetime.py`, `formats/decay.py` | Fluoreszenz zeitaufgelöst: `TauPart` (Karten Abklingkurve/Lebensdauer, Reiter Abklingkurve/Kennwerte, SI-Abbildung, Export `_decay`), `fit_decay` (1–2 Exponentiale, IRF-Faltung oder Schwanzfit, Poisson-Gewichte), `rates`, `make_test_decay`; Textleser `read_decay`. |
| `tabs/epr.py` | CW-EPR: BES3T-Leser (.dsc/.DTA, LIT/BIG, D/F/I, 2D+YGF), ASCII (MS400, EasySpin), EasySpin-Parameter (`Sys.D` MHz → cm⁻¹), Dunkelspektrum, Basislinie (`baseline`: Polynom, glatt nach Whittaker, Spline), Ausblenden, Glätten, S = ½-Simulation und -Fit (`iso_spectrum`, `fit_iso_joint`), `EPRTab`. Felder intern in mT. |
| `tabs/epr_calc.py` | EPR-Tab, Rechnung: `SpinPages` (Karten „Rechnung (DFT)“, „Hyperfein-Zuordnung“, „Spindichte und Hyperfein“; Reiter Spindichte/Hyperfein), `percents`, `hfc_items`, `group_targets`, `place_outside`, `write_gaussian_epr` (erfundene Testdatei). Leser `parse_gaussian_epr` in `formats/calc.py`, Spindichte `spin_density_grid` in `core/orbitals.py`. |
| `core/color.py` | Farbe der Lösung: T = 10^(−A) × Planck 6504 K, CIE-1931-Kurven (Näherung Wyman 2013), Bradford → sRGB; Kanäle > 1 gemeinsam skalieren. |
| `app/update.py` | Update-Prüfung: neuestes GitHub-Release (API), Versionsvergleich, Paketname je System. Automatisch max. 1×/Tag, im Selbsttest ohne Netz. |
| `app/updater.py`, `app/update_ui.py` | Update in der App (2.0.1), Logik ohne Qt und Oberfläche (`UpdateFlow`) getrennt: laden (nur https, nur das eigene Repo, SHA-256 aus der GitHub-API) → neben der App entpacken → Helfer (PowerShell bzw. sh) tauscht nach dem Beenden aus. Startet die neue Version nicht, kommt die alte zurück, sonst wird sie nach `KEEP_MS` (1 min) entfernt (Robin 2026-12-23: ersetzen). Fremde Dateien im Programmordner, keine Schreibrechte oder Quelltext: `Refused` mit Grund, es bleibt beim Link. Nie während Export oder Hintergrundarbeit, vorher speichern. Prüfung an der gebauten App: `tools/check_update.py` (`--selftest-update`). |
| `app/panel.py`, `app/panel_pages.py` | Bausteine der Oberfläche (Chips, Leiste, schwebende Karte, Felder als Spiegel): siehe `ui.md`, Abschnitt „Heutige Oberfläche“. |
| `tabs/panel_tab.py`, `tabs/hand_panel.py`, `tabs/file_panel.py`, `tabs/<tab>_panel.py` | Heutige Oberfläche je Tab (`PanelTab` vor der Tab-Klasse). Rechnung, Zustand, Abbildung, Export und SI bleiben im Modul des Tabs (`tabs/cv.py` …). `auto_panel.py` zeigt vorhandene Karten als Themen; `panel_move.py` = Elemente ohne Maus verschieben. |
| `app/exporting.py`, `app/export_popup.py`, `app/tiles.py`, `app/outputs.py` | „Exportieren“ in jeder Ansicht gleich (Popover oben rechts), Kachelraster und Ausgabekarte der beiden Export-Seiten. |
| `app/removal.py` | Einziger Weg, Daten samt Dateien zu entfernen (rückgängig machbar, siehe `project.md`). |
| `app/compare_ui.py`, `app/compare_panels.py`, `app/nmr_stack.py`, `app/quick_compare.py` | Vergleiche: Oberfläche, Zusammenstellung (Felder a, b, c), NMR gestapelt, Schnellvergleich abgelegter Dateien. |
| `core/broken_axis.py` | Unterbrochene x-Achse für NMR-Tab und Vergleiche (`cfg["x_breaks"]`): Daten behalten ihre x-Werte, nur die Skala staucht jeden Schnitt; alle Teile im selben Maßstab. |
| `core/` (Rechenkerne) | Ohne Qt, Unterbau `calc_common.py` (`Refused`, Hinweise), Texte `calc_texts.py`: `binding`, `eyring`, `quantum_yield`, `cell_efficiency`, `electrolysis`, `chromatography`, `qnmr`, `dosy`, `evans`, `composite`, `conformers`, `energy_axis`. Neue Rechnungen hierher, nicht in die Tabs. |
| `core/orbpanel.py`, `tabs/dft_orbpanel.py` | Orbitalübersicht (Bereich oder aktiver Raum als Tafel, für die SI auf A4 geteilt). |
| `tabs/hplc.py`, `core/lab_curves.py`, `formats/chrom_text.py`, `formats/thermal_text.py`, `formats/report_tables.py` | Tab „HPLC + TGA“: Chromatogramme, TGA, DSC, Peaktabellen aus Berichten (Zahlen immer bestätigen: `tabs/report_pick.py`). |
| `tabs/nmr_web.py`, `tabs/nmr_web2d.py`, `frontend/opennmr/` | Auswertung eigener NMR-Spektren in der Oberfläche von openNMR. |
| `si/items.py`, `si/document.py`, `si/presets.py`, `si/checks.py`, `app/si_*.py`, `tabs/si_panel.py` | SI-Aufbau (Verbindung und Projekt): Elemente, Dokument, Vorgaben der Verlage, Prüfung; Seite mit Liste, Vorschau und Karten. |
| `selftest_*.py` | Selbsttest-Gruppen; `selftest.py` läuft in der früheren Oberfläche (`PANEL.BY_SETTING`), die Gruppen mit der heutigen. Neue Oberfläche deshalb in einer Gruppe prüfen. |
| `tabs/ir_ea.py` | IR + MS: OPUS-Leser (Blockverzeichnis, T als Anteil → %), OPUS-PDF-Peaks, Peaksuche (Parabel, w/m/s/br), MS-Bericht (docx: Text + EMF-Beschriftungen, CDX-Objekt), Bruker-.d-Leser (BAF-Linienspektren, eigene Kalibrierung), `lc_found`, Ionenmassen, SI-Zeilen, `IRMSTab`. |
| `tabs/xray.py` | X-Ray: eigener CIF-Leser (`Block`, Werte als Text), `Structure` (Zelle, U_kart, Symmetrie, geom-Tabellen), `Molecule` (Vervollständigung, Fehlordnung, Fragmente), `measure`, `project`/`pick` (ORTEP-Projektion), Tabellen-Markup (`runs` → HTML/Unicode/openpyxl), `XrayFigure`, `XrayMouse` (Drehen mit Blitting), `XrayTab`, `make_test_cif`. Tabellen als Excel im Stil des UV-Vis-Reports (`_sheet` nutzt die Helfer aus `si/excel.py`). |
| `tabs/hrms.py` | Tab HRMS: Chromatogramm (TIC/XIC, LC-Bereich per `SpanSelector`), gemitteltes Linienspektrum (`averaged_spectrum`, 5 ppm), Peak per Klick, Isotopenmuster (`isotope_pattern`, Isotope aus RDKit, Feinstruktur bis m/20000 zusammengefasst). Leser/Ionenmassen in `tabs/ir_ea.py`. |
| `tabs/dft.py` | Tab DFT: xyz-Leser (mehrere Bilder, Ordnungszahlen), `read_text` (UTF-16), `parse_orca`/`parse_gaussian`/`read_calc`, `si_parts`/`computational_details` (SI-Block, englisch), `match_reference`/`kabsch` (Vergleichsmodus), `bonds_of` (kovalente Radien wie X-Ray), `XyzMolecule`, `renumber`, `write_xyz`, `DFTTab` (Klick-Nummerierung, SI kopieren, Word), `make_test_xyz`/`make_test_orca`/`make_test_gaussian`. Zuschnitt der SI-Bilder: `XRAY.save_tight`. |
| `tabs/nmr.py` | Tab NMR: `svg_info`/`svg_peaks` (Mnova-SVG), Bruker `acq_params`, `parse_mnova`/`nmr_line`, `caption_html`, Strukturplatzierung (`occupancy`, `auto_place`, `compose_structure`), `NMRTab`, `make_test_svg`/`make_test_acqus`. |
| `tabs/dft_pages.py` | DFT-Reiter Energieprofil (Stufen, Einzelpunkte, IRC) und NICS: `level_of_theory`, `species_energies`, `profile_rows`, `irc_curve`, `nics_points`/`nics_pairs`, `DftPages` (Oberfläche, Abbildungen, Export, SI). Leser `parse_irc`/`parse_nics` in `formats/calc.py`. |
| `tabs/other.py` | Tab „Weitere“: fremde Abbildungen (`render_rgba`, `natural_cm`, `word_image`), `OtherTab` (Kapitel/Überschrift, `chapter_blocks`). |
| `tabs/compound.py` | Tab „Verbindung“ (früher Dialog): `CompoundTab` – Felder → `main.set_compound`, Zeichner auf der CDXML der Verbindung, Bilddatei als Vorschau. `compound_from_structure` bleibt in `app/main_window.py`. |
| `tabs/synthesis.py` | Tab Synthese: `parse_amounts`/`check_amounts` (Rundung), `row_amounts`/`amount_text`, `scheme_files`/`scheme_molecules`/`scheme_drawing`, `doc_to_html`, `SynthTab`. |
| `formats/` (Leser) | Dateiformate ohne Qt/Tabs (nur `i18n` für Fehlertexte), seit 2.2 aus den Tabs herausgelöst; die Tab-Module leiten die alten Namen weiter (`CVMOD.read_gamry` usw. bleibt gültig): `gamry.py` (.DTA), `gamry_cycling.py` (Cyclic Charge Discharge + Schrittdateien), `bwspec.py` (SEC-Spektren), `epr.py` (BES3T, ASCII, EasySpin), `echem_text.py`/`echem_any.py` (Elektrochemie als Text), `jcamp.py`/`ir_text.py`/`ir_any.py` (IR), `mzml.py`, `textdata.py` (Bausteine der Textleser), `spectra_kind.py` (Art einer Textdatei), `opus.py` (OPUS + PDF), `ms_report.py` (MS-Bericht .docx, EMF-Texte, CDX), `bruker_ms.py` (Bruker .d/BAF), `topspin.py` (acqus, Experimentart), `mnova.py` (SVG/EMF), `cif.py` (`Block`, `num`), `calc.py` (xyz, ORCA, Gaussian), `orbital_files.py` (Cube, Molden), `elements.py` (`ELEMENTS`, `BOHR`, `COV`, `element_of`). Neue Leser hierher, nicht in die Tabs. Cary/DSW/Eclipse bleiben in `core/uvvis.py` (Meldungen über `core.LOG`). |
| `formats/cdxml.py` | CDXML selbst zeichnen (`render_svg`: Bindungen, Labels, Formelstil, Pfeile, Texte; Labels für CDXML ohne `<t>`), `scheme_texts`/`scheme_reagents`. |
| `formats/ole.py` | OLE-Container (CFB v3) für bearbeitbare ChemDraw-Objekte in Word (`chemdraw_streams`, `write_cfb`). |
| `si/lines.py` | SI-Zeilen: Elementaranalyse (mittlere Atommassen, Solvat, Grenze 0.4 %), UV-Vis-Zeile aus den ε-Ergebnissen, Absatz (`join_lines`) und eigener docx-Schreiber (`write_docx`, ohne Zusatzpaket; Dreilinien-Tabellen, OLE, Seitenumbruch), `two_per_page`, `chem_html`. |
| `app/macos.py` | macOS ohne Titelleiste (Qt `ExpandedClientAreaHint`, Titel aus + leere kompakte NSToolbar per ctypes, Ampelknöpfe auf der Werkzeugleiste, Einzug `INSET`, im Vollbild NSToolbar aus), `TitleDrag` (freie Stellen ziehen/Doppelklick); nur mit Cocoa (`enabled()`, nie offscreen). Windows/Linux bewusst normal (rahmenlos hieße Snap nachbauen). |
| `app/style.py` | Erscheinungsbild: Fusion + eigene Palette (hell/dunkel/System, Menü Format), zentrales Stylesheet, Karten (`card`), SVG-Symbole (`icon`), Maße des Entwurfs (`LABEL_W`, `COL_PAD`, `CARD_PAD`, `ROW_GAP`, `BAR_H` …, siehe `ui.md`), `tidy` (linke Spalte: Raster, Abstände, Listenknöpfe), `ColumnFit` (feste Spaltenbreite `COLUMN_W`), `hint_when_disabled` (Detailkarte erst nach Auswahl). Betrifft alle Tabs, nicht die Abbildungen. |
| `tools/release_notes.py` | Release-Titel/-Notes für GitHub aus `CHANGELOG.md` + `CHANGELOG.de.md` (Release-Job in `build.yml`; fehlt die Version, scheitert das Release). |
| `app/i18n.py` | Texte DE/EN; `T(_key, **kw)` (Parameter heißt `_key`, damit `key=` als Format-Argument geht). |
| `formats/parseuv_lite/` | Vendorte parseuv-1.0.4-Version (BSD-3), angepasst. |
| `exchange/datapack.py` | Datenpaket je Verbindung (Zip wie die TUDOdata-Datensätze der Gruppe: `<Name>/NMR/1H/10`, `NMR/HSQC + HMBC/12`, IR, MS, UV-Vis, Fluorescence, CV/<Lösungsmittel>, SEC, EPR; DFT/Elucida-Ergebnisse Standard aus; nie die CIF (geht an die CCDC) und nie Synthese; PXRD-Messung und berechnete Vergleichsgeometrie der X-Ray-Stufe gehören hinein, Nutzerentscheidung 2026-11-14): `collect` nur aus Zustandspfaden, `find_codes` (Laborkürzel `CODE_RE`), `write_zip` (Nutzerwunsch: „ausschließlich Compound XX und sonst unveränderte Rohdaten, Datum überall weg“: Namen immer ersetzen; Inhalt wahlweise, Standard an – Textdateien = keine Nullbytes inkl. TopSpin-Parameter/Titel/audita; Datum (`DATE_RE`) → 1980-01-01 **im selben
Format**, Uhrzeit bleibt (Nutzerwunsch P8 R2: Dateien lesbar, kein Projektverlauf; Hinweis `SCRUB_NOTE` im README),
`##$DATE=` → 0; Nutzer-/Kontonamen (`find_users`: ##OWNER, user@host, audita, BES3T OPER, Benutzerpfade, OPUS CNM)
→ „user“ (R1); Zip-Zeitstempel fest 1980; im Dateinamen wird das Datum gelöscht; PDF nur Eigenschaften auf gleicher
Länge (Datum, Autor); MS-Bericht `scrub_docx` (Absätze über Runs hinweg, docProps-Personen/-Daten, EMF gleiche Länge); OPUS `scrub_binary_strings` gleiche Länge; Messwerte bytegleich; PDF/Mnova/.d nicht bearbeitbar, Kürzel darin im Bericht `kept`). Dialog `app/datapack_dialog.py` (Auswahl je Projekt in QSettings). |
| `app/publication.py` / `app/publication_view.py` | Publikation: Index `publication.elucida`, `sync`/`add_compound`/`move_compound`/`remove_compound`, `publication_of`, `readme_text`/`license_file`; Seite `PublicationPage` (Zentrum Index 2), `PublicationRow` (Startbildschirm), Seite „Angaben“ (`PublicationInfoPage`, früher Dialog), Dialoge SI-Texte/Datenpakete/Gesamt-SI. |
| `si/publication_si.py` | Gesamt-SI: `SECTIONS` (Kapitelfolge der Gruppen-SI), `assemble`, `merge_crystal`; Blöcke `title`/`toc`/`section` in `write_docx`. |
| `app/drawing_editor.py`, `app/drawing_clipboard.py`, `app/canvas_theme.py` | Zeicheneditor (ReShiki) im Qt-Host: WebEngine + Brücke, `save_bundle` (CDXML/CDX/SVG, Backups), Zwischenablage, dunkler Canvas (nur Anzeige). |
| `app/reaction_paths.py`, `app/path_composition.py`, `tabs/diagram_layout.py`, `tabs/profile_*.py` | Projektweite Reaktionspfade: eigener Projektordner je Pfad, freie Komposition, Diagrammlayout (maßstäblich/schematisch), Bildanker, Orbitalansichten. |
| `app/comparison.py` | Vergleich auf der Projektseite: Stand je Verbindung (`.elucida/compare.json`, in der Pause nach dem Speichern), CV-Stapel, Spektren-Overlay und Eigenschaftstabelle als `FigureTab` im Gastgeber `CompareHost`; Regeln in `project.md` |
| `formats/multireference.py`, `tabs/multireference.py` | ORCA-6-CASSCF/NEVPT2-Ergebnisse (Text wie in der Ausgabe), Auswahl, SI-Zeilen. |
| `formats/reagent_labels.py` | Mengenzusätze in Reagenzbeschriftungen; chemische Klammern bleiben. |
| `frontend/reshiki/` | Gastseite des Zeicheneditors (ReShiki); `tools/build_drawing.py` holt die festgelegten Pakete und baut nach `assets/reshiki/`. |
| `tools/build.py` | PyInstaller-Build (wechselt selbst in die Repo-Wurzel; `--collect-submodules elucida`). |
| `core/orbitals.py` | Orbitale (DFT-Tab): Cube-Leser/-Schreiber, Molden-Leser + `Basis` (Überlappung Obara–Saika, Konventionsprüfung, Auswertung), `molden_grid`, Orbitalenergien ORCA/Gaussian, `iso_for_fraction`, `Volume`, `render` (Raycasting), `occluder_depth`, `OrbitalImage`, IboView-Konstanten, `make_test_cube`/`make_test_molden`. |
| `core/gpu3d.py` | GPU-Vorschau der 3D-Raster: `QRhiWidget` in eigenem verstecktem Top-Level (nie im Hauptfenster, sonst legt macOS das NSWindow neu an), lazy beim ersten 3D-Bild, Freigabe in `release_widgets`; Absturzmarke `gpu/pending` vor Start und Selbstprüfung (liegt sie beim Start, bleibt die GPU aus). Ohne GPU rechnen sichtbare Vorschauen im Hintergrund (`ORB.background`, ein Worker, Generationszähler, `cancel`, nur numpy-Daten); Export, SI, Word, Kacheln synchron. Jeder GPU-Fehler fällt auf den Worker zurück, nie synchron in den GUI-Thread. Neu aufgebaute 3D-Figur übernimmt das alte Flächenbild nur bei gleicher Drehung, sonst sofort grob die neue Ansicht. Shader nach Änderung mit `tools/make_shaders.py`. |
| `core/minao.py` | Minimalbasis MINAO (Daten aus PySCF, Apache-2.0) für IAO-Bindungsordnungen im Orbitalbild. |
| `formats/bruker_nmr.py` | Bruker fid/ser/1r/2rr, Ablehnungsliste. |
| `formats/mnova_doc.py` | Mnova-Dokument (.mnova): FID + acqus/procs der 1D-Spektren in der Form von bruker_nmr (`read_document`, `write_experiment`), Mnova-Referenzierung nur als Vorschlag `ref_shift`, Versionslinien nur mit Beleg (`CHECKED_LINES`), 2D und Ungeprüftes abgelehnt. |
| `core/nmr_proc.py` | FT, Phase, Basislinie, Referenzvorschlag. |
| `core/nmr2d.py` | 2D aus ser. |
| `core/nmr_analysis.py` | Integrale, Multiplett-Fit, Status. |
| `core/nmr_report.py` | SI-Zeilen-Modell, Parser, Formatierer. |
| `core/nmr_impurities.py` | Fulmer 2010 (Lösungsmittel/Verunreinigungen). |
| `tabs/nmr_view.py` | Mnova-artige Spektrumansicht, Tasten. |
| `si/pptx.py` | Eigener PPTX-Writer. |

Ausgelassene Teile laufen über `si_part`/`skip_part` in die Exportmeldung, nie nur ins Protokoll; jeder Tab muss sich mit einer
unlesbaren gespeicherten Datei bauen lassen.

## Tempo-Messwerte und Prüfstand (aus CLAUDE.md)
- Seit 1.2.0 neu und nur an öffentlichen oder erfundenen Dateien geprüft (echte Dateien des Nutzers stehen aus; jeder Punkt
  steht mit Quelle in der passenden Regeldatei): ORCA-Leser für Spindichten/Hyperfein (4.0–6.0 an echten öffentlichen
  Ausgaben, 6.1 mit dem 6.0-Layout und Hinweis), NBO 7 (geschlossenschalig an echten ORCA-6.0-Ausgaben; Wiberg und
  Dubletts an öffentlichen Ausgaben, α/β-Listen nur am NBO-6-Layout), AICD-Ausgabe (`Isoober.inc`/`Molekuel.inc`, eine
  öffentliche Datei), Gamry-Pulsleser (an einer Square-Wave-Datei, DPV selbst nicht), NTO-Bilder aus echter Molden-Datei,
  Raman-/PXRD-/Lebensdauer-Messungen (nur allgemeiner Textleser, kein Geräteformat), Bruker-Rohdaten im FID-Paket.
  PXRD-Rechnung gegen eigene Referenzen, nicht gegen Mercury/VESTA verglichen. Bondi-Radien (Packungskontakte) und die
  HOMA-Parameter für CP/CS/NO stammen aus Sekundärquellen: gegen die Originalarbeiten prüfen.
- Messwerte 1.2.0 (Beispielprojekt, offscreen, Median): Öffnen S3 0,3 s, erste Verbindung 1,0 s (Zeichner); Wechsel zu
  einer anderen Verbindung mit gebauten Tabs 0,5 s; erster Klick auf einen Tab 0,15–0,55 s (DFT 2,0 s), zweiter < 0,1 s;
  Rechenseiten (NTO, NICS, ACID, Hyperfein) beim ersten Anzeigen 0,6–1,7 s; Rückgängig 0,33 s (der geänderte Tab wird neu
  gebaut); Sprache/Theme 1,0/1,6 s; Gesamt-SI ~29 s; Speicher mit allen Tabs ~1,6 GB. Messskript:
  `tools/measure_speed.py`.

## Seit 2.1.0 (2027-01, neue Zählung; geht abweichenden älteren Sätzen oben vor)
- Neue Module: `app/first_project.py`, `app/folder_*.py`, `app/export_run.py`, `app/warm.py`, `app/pace.py`, `app/places.py`, `app/compare_*.py`, `core/band_position.py`, `core/first_order.py`, `core/raman_blank.py`, `core/nmr_calc_eval.py`, `core/mathcache.py`, `core/memory.py`, `core/progress.py`, `core/epr_couplings.py`, `core/theory_level.py`, `app/provenance.py`, `tabs/stated.py`, `tabs/nmr_temp.py`, `tabs/raman_blank.py`, `tabs/scheme_object.py`, `formats/xrdml.py`, `tabs/curve_pick.py`, `tabs/nmr_calc*.py`, `formats/bruker_dosy.py`. qNMR, Evans und DOSY haben jetzt eine Oberfläche.
- Tempo: Vorschaubilder und Vergleichsstand folgen dem Speichern 2,5 s später in Schritten; wer sie liest, ruft vorher `main.save_extras()` auf. Vorarbeit in Pausen (`app/warm.py`) nur in `main()` (`WARM.ON`, der Selbsttest baut wie bisher) und nur mit 4 GB freiem Speicher. Projektseite (`pub_page`) und ε-Bild entstehen erst, wenn sie jemand braucht. Zeichnen nach Eingaben über `RenderTimer` (`app/pace.py`). Lange Exporte über `app/export_run.py`, in Schleifen `core/progress.tick()`; `Cancelled` ist eine `BaseException`, nie abfangen. Formate einer Abbildung nie umsortieren (Selbsttest `file_order`). Messen mit `tools/measure_speed.py`, Exporte vergleichen mit `tools/compare_exports.py`.
- Vor dem Löschen „toter“ Funktionen nach Aufrufen über den Namen suchen (`getattr(self, "_" + …)`): SI-Vorschau, `nmr_calc`, `file_panel`, `nmr_web`.
- Bauen nur, was zu sehen ist (ein Tab hatte zwanzigmal mehr Bedienelemente als sichtbare):
  - Tab-Module lädt `_tab_class` erst beim Bau (`main_window._TABS`, `_Later`); die Karten des ε-Tabs entstehen beim ersten Zeigen (`_build_eps`), sein Bild, wenn es jemand liest.
  - Gemeinsame Themen (Achsen, Kurven, Texte, Schrift, Größe) entstehen beim Öffnen (`fill_later`, `build_topic`). Wer `axis_topics[i].axis`, `size_rows`, `sw_text` oder `role_swatches` braucht, ruft vorher `build_topics()`. `label_card` kann ein `LateLabels` sein: `rows` und `fill` gehen ohne Bau.
  - Ergebnisseiten des DFT- und X-Ray-Tabs füllen sich über `tabs/late_page.py` beim Zeigen. Attribute, die Export, SI, Excel oder Vergleich lesen, als `Filled` anlegen; `ensure_rendered` füllt alle. Texte einer solchen Seite vor der Bildgröße setzen.
  - Behälter zuerst leer an ihren Platz hängen, dann füllen: jedes Umhängen gestaltet den ganzen Inhalt neu. Verborgenes mit `STYLE.stays_hidden` vor und `STYLE.unpolished` nach dem Füllen.
- Rückgängig: `take_back(new)` übernimmt im offenen Tab, was kein Bedienelement zeigt (Lage und Text im Bild, im DFT-Tab auch Ansicht und Darstellung: `TAKES`, `TAKES_ENTRY` nur zusammen mit `sync_widgets` erweitern). Alles andere baut den offenen Tab neu; verborgene werden Platzhalter (`_replace_or_drop`).
- Fehler in `paintEvent`, `eventFilter` usw. meldet Qt nur im Protokoll; `tools/run_selftest.py` wertet sie als Fehlschlag.
