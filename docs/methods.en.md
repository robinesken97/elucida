**English** | [Deutsch](methods.de.md) · [Manual](manual.en.md) · [Overview](../README.md)

# How Elucida calculates

Formulas, thresholds, reading rules, literature and tested accuracy, sorted by tab. This is a reference; how to use the tabs is in the [manual](manual.en.md).

## Download and start

### How an update runs

- The automatic check runs at most once in 24 hours and stays silent on errors (e.g. offline). The check from the Help menu also reports errors.
- The package comes over https only from the releases of the Elucida repository. Its SHA-256 checksum must match.
- The app does not restart during an export or a calculation. It saves first.
- If the new version does not start, the previous one is restored. Once the new one has run for a minute, the old one is removed.
- The app only replaces itself if its program folder looks like an unpacked release and holds no other files.

### Older versions and names

Elucida was called Spectravolt before, and UVVisTool before that. Compounds, settings and downloaded data are taken over automatically. Versions before 1.0 (numbered up to 2.7.1) do not offer 1.0 as an update: download it once by hand.

The tar.gz and the AppImage need glibc 2.35 or newer.

## Compounds, projects, export

### Compound folder

```
S2/
  project.elucida        settings (paths relative to the folder)
  SI/                    Word files and SI texts: S2_SI.docx, S2_NMR.docx, S2_UV-Vis_methods.txt …
  figures/               figures (PDF/SVG/PNG): S2_CV.pdf, S2_X-ray.svg, <series>_UV-Vis.png …
  tables/                tables and data files: S2_CV_results.csv, S2_DFT_tables.xlsx, <series>_UV-Vis_report.xlsx, xyz …
  data/nmr/ data/cv/ …   copies of the measurement data, one folder per technique
  structures/            ChemDraw structures (with their exports), schemes, photos
  .elucida/              intermediate images for Word, cache, backup (hidden)
```

- Loaded files are copied to `data/<technique>/` or `structures/`. ChemDraw exports with the same name as a CDXML come along. Files already inside the compound are not copied again.
- Export file names start with the compound name, or with the folder name if there is none. Folders appear only when something goes into them.
- A backup `.elucida/project.elucida.bak` is made when the compound is opened.
- Folders from older versions (`project.uvvis`) open as before and are saved as `project.elucida`. The file name keeps "project" for compatibility.
- Folders from versions before 2.1 (`data/`, `images/`, `exports/`) keep their files. New ones use the new layout.
- `publication.elucida` holds the order of the compounds, the details and the SI texts of the project.

### Recognizing dropped files

| File | Goes to |
|---|---|
| CIF | X-Ray |
| SVG from MestReNova, MNova document, TopSpin folder | NMR |
| xyz, ORCA and Gaussian output, Molden, cube | DFT |
| MS report (.docx), Bruker .d, mzML | HRMS |
| OPUS, JCAMP-DX | IR + EA |
| PDF | only on the HRMS or IR + EA tab (or HPLC + TGA) |
| SEC spectra | SEC |
| Gamry .DTA | CV or H-Cell |
| Bruker .DTA/.DSC | EPR |
| HPLC/GC, TGA/DSC | HPLC + TGA |
| Text files with number columns, Cary files | by content (column headers, units, sample names, times) |

- If a file is ambiguous, Elucida asks "Which measurement is this?". The file name never decides the kind of measurement.
- Measurement data dropped on the UV-Vis kinetics tab stays there.
- On the fluorescence tab you choose absorption or emission yourself in the card.
- ORCA .gbw cannot be read; Elucida gives the command for the Molden file.

### Tables and curve data

- Every result table on a right-hand page (results, summaries, checks) is also a file.
- **CSV:** `tables/<compound>_<tab>_<table>.csv`, e.g. `S3_H-Cell_summary.csv`. Comma as separator, dot as decimal point, UTF-8 with BOM.
- **CSV headers:** English, as `name [unit]`. Units such as `M^-1 cm^-1`, sub- and superscripts as `_` and `^`. Greek letters, Å and ° are kept, minus is the plain character.
- **CSV values:** full raw values. Rounding happens only on screen, in the figure and in Word.
- **Excel:** `tables/<compound>_<tab>_tables.xlsx`, one sheet per table with the numbers on screen, as numbers with a matching format.
- **Exceptions:** `<series>_UV-Vis_report.xlsx` stays as it is (spectra in the "Spectra" sheet). X-Ray writes into its own `…_tables.xlsx`.
- **Sheet "data":** curve data (`…_data.csv`, `…_decay.csv`, `…_sticks.csv`, `…_pxrd_calculated.csv`, NICS scan) with the same columns and raw values. A tab with curves but no result table gets only this sheet.
- **`…_data.csv`:** TD-DFT, UV-Vis Kinetics, Fluorescence, CV, SEC and EPR write exactly the plotted curves, one x/y column pair per curve, without stacking offset.
- **Copy:** Word receives a three-line table with a typographic minus, Excel numbers with a decimal point. The target decides.

### Overwriting, trash and locked files

- Exports into the compound folder overwrite files of the same name. If a target file is open, nothing is saved.
- In a folder you chose (quick evaluation), a file of the same name goes to the trash. If that fails, the export gets a free name (`…_2`).
- If a complete export of a tab no longer writes a file (e.g. `…_results.csv` after switching kinetics to titration), the old one goes to the trash and is reported.
- This only affects files written by this compound's exports (list in `.elucida/exports.json`). Individually picked files, quick evaluations and incomplete exports remove nothing.
- The export message counts per folder (`SI/ 1 · figures/ 3 · tables/ 4`) and offers **Open tables/**.
- Removed files stay in `.elucida/removed` until you close the compound, then go to the trash. A file another entry still needs stays.
- If a file of the compound is open in another program, removing or moving changes nothing.
- For another drive, Elucida copies, checks the copy and puts the original into the trash.
- If the project file was changed outside, the version you did not pick stays as `project.elucida.<time>.bak` in `.elucida`.

### Further compound functions

- **File → Save compound copy …** writes a complete copy.
- Compounds from older versions without a project are offered for assignment when opened. Their folder is then moved into the project folder.
- The search also covers reference, project, sample number and lab codes from file names and procedures.
- With **Sample left**, missing analytics show yellow instead of red.
- When a card changes a page that is not open (e.g. NICS figure, lifetime, hyperfine), it names the tab. That tab gets a dot until you view it.
- In the tabs of a compound, defaults, presets, undo, language and theme keep page and scroll position (not yet inside a comparison).
- Reaction paths: profiles are to scale by default. A schematic display has to be chosen explicitly and is then stated in figure and SI. Energies are never edited.

### Checklist

- It counts what is recorded in the project file.
- Required: ¹H, ¹³C, 2D NMR, HRMS, IR, m.p. For compounds known from the literature only ¹H and ¹³C.
- **Oil** counts as melting point and gives "m.p. <25 °C" in the SI.
- Elemental analysis, UV-Vis and X-Ray are shown but not required.

### Data packages

- One zip per compound, e.g. `3b.zip` with `3b/NMR/1H/10/` (complete TopSpin experiments), `NMR/HSQC + HMBC/12/`, `IR/`, `MS/` (report, Bruker .d), `UV-Vis/`, `Fluorescence/`, `CV/<solvent>/`, `SEC/`, `EPR/`. Also HPLC, TGA/DSC, H-Cell and PXRD if present.
- DFT and Elucida's figures/SI are optional. X-ray (CCDC) and synthesis are not included.
- The file selection is remembered per compound.
- Lab codes are replaced by the compound (`3b`) in file and folder names, and by "Compound 3b" in the contents. Both can be changed.
- Dates and times are deleted in text files (CSV, Gamry DTA, EPR, TopSpin parameters, title and audit trail), in the MS report (text, author, dates, labels in its spectra) and in OPUS files (same length).
- Measured values (FID, ser, spectra) stay byte-identical. PDF, MNova and Bruker .d stay unchanged; the log names codes left in them.
- Project-wide: one zip per compound, all DFT calculations in `CompChem.zip`, plus `README.txt` from the details and the license text (CC BY 4.0 or CC0), by default in `datapack/`. A code belongs to the compound whose file names contain it.

### FID for Publication

- Extra `FID for Publication.zip`: one folder per compound, inside one folder per NMR experiment named by kind (1H, 13C, DEPT135, HSQC …; a second one of the same kind gets `_2`).
- Contents: the complete TopSpin experiment (fid/ser, parameters), the structure as MolFile and `NMR_parameters.txt` (pulse program, solvent, frequency, temperature, instrument, probe, TopSpin version from acqus).
- Only experiments assigned in the NMR tab, as copies. Codes and dates are replaced as above.

### Data Availability Statement

- Contains repository and DOI/link (without a link, the DOI of the dataset), CCDC numbers from the X-Ray entries (each separately, standard CCDC/FIZ sentence), the hint on "FID for Publication" once written, and free text.
- Only parts you filled in appear.

### Complete SI

- Title page, table of contents and chapters in this order: Materials and Methods, Synthetic Procedures and Characterization Data, NMR Spectra, IR and Mass Spectra (off by default), Chromatography and Thermal Analysis, UV-Vis Spectroscopy, EPR Spectroscopy, Cyclic Voltammetry, Spectroelectrochemistry, H-Cell Cycling, X-Ray Characterization Data, Computational Section.
- Empty chapters are left out. Groups become sub-chapters of synthesis and NMR (2.1, 2.2 …).
- Compounds follow the project order, figures two per page and numbered throughout, crystal data in common tables.
- Set the paper title in italics with `<i>…</i>`.
- The labels apply to captions and references ("see Figure S3" becomes "see Supplementary Figure 3"; "Figure 3" of the article stays).
- The table of contents has estimated page numbers. Word updates them on opening, ONLYOFFICE via "Update table of contents".

| Template | Title page | Label |
|---|---|---|
| Group | "Supplementary Materials for" | Figure S1: |
| Wiley | "Supporting Information for" | Figure S1. |
| ACS | "Supporting Information for", pages S1, S2 … | Figure S1. |
| RSC | "Supplementary Information for" | Fig. S1 |
| Nature | "Supplementary Information for" | Supplementary Figure 1 \| |

Only title page, labels and page numbers differ. Chapters, font and page layout stay the same. Angewandte requires a table of contents at the start, JOC one with page numbers. The SI of a single compound keeps the group's style.

## Reaction path

### Sums and comparability

A level can be the sum of several calculations. Atoms and charge must be the same along the whole path. If the number of particles changes, the caption states the standard state.

### Conformers

**Lowest G** uses only the most stable conformer. **Boltzmann** calculates G = −RT ln Σ g exp(−G_i/RT) over all. The degeneracy g is 1 unless you enter it.

The sum exists only for G. It requires distinguishable conformers with the same atoms, charge, multiplicity, method, temperature, pressure, bonds and number of imaginary frequencies. The same geometry must not appear twice; enter equivalent conformers as degeneracy. If something does not fit, there is no value, and the reason is given below the figure.

Caption, methods text and the **Conformers** page (all values and populations) state the chosen way.

### Single points

With single points, the value is the single-point energy plus the thermal correction of the frequency calculation. A single point is only assigned to a level with the same geometry (atoms and coordinates ± 0.02 Å).

### Barriers

The value of an arrow is the difference of the unrounded levels. You decide with the symbol which level is a transition state; the program does not.

### Structures

When you take calculations from a compound, the structure comes along if the calculation is exactly this molecule (same atoms and bonds). Otherwise you only get a suggestion. If only the formula agrees, Elucida asks you to check: a transition state has the formula of its starting material. All structures have the same bond length.

### SI and older paths

The diagram is always part of the project SI, as is the equation of composite energies with all terms. If there is a canvas, it goes into the SI as a picture.

Paths from earlier versions open with their canvas. They stay unchanged until you change something. A removed canvas is kept as a file; **Draw freely** brings it back.

## Comparison (project)

### The snapshot of a compound

When saved, each compound writes a small snapshot to `.elucida/compare.json`: thinned curves and values as text, exactly as in the tab. λ and ε are integers as in the table of the ε tab, E½ and ΔE_p as in the CV results, g has four decimals.

The comparison reads only these snapshots and opens no compound. A snapshot is missing e.g. if a tab was not opened in the session or the compound comes from an older version. **Refresh** opens the compounds concerned one after another and writes it again.

**Earlier rule** means: the values are still valid, but a newer version would evaluate them differently. **Re-evaluate** renews the snapshot. If raw files are missing, the last snapshot stays.

NMR needs no snapshot: spectra are computed as in the NMR tab from the stored settings.

The comparisons themselves are stored in `publication.elucida`.

### CV stack

- Compounds on a different reference scale than the first are not shown, never converted.
- The snapshot holds the first ten cycles and the evaluated one. Peak numbers exist only for the evaluated cycle.
- The number at the peak comes from the results of the CV tab.
- If a number does not fit between two curves, they are spaced a little further apart there.
- The y axis has no numbers. An arrow shows the scan direction.
- Scale bar (e.g. "5 µA"): one for all, or one per curve in its colour when normalized or with own factors, always with the measured current.
- The caption states normalization and factors.
- If several curves belong to one compound, its structure appears once, in black.
- The caption is built from solvent, electrolyte, concentration and scan rate: common details once, differing ones per compound.

### Spectra

- UV-Vis (ε) uses the same measurement and baseline as the TD-DFT tab. Emission is normalized as in the fluorescence tab and dashed when shown together with UV-Vis.
- One legend entry per compound. Structures sit at the highest point of their own curve, or, when stacked, on the right above their own baseline.
- **Normalization [nm]:** a compound without a band in the range is not shown. The caption states the range.
- IR: wavenumber falls to the right. A compound with the other display is never converted.
- EPR: **Scale to frequency** scales to a reference frequency as in the EPR tab (B·ν_ref/ν). EPR (g) plots against g = hν/(µ_B·B).
- SEC uses the end spectrum of the SEC tab, TD-DFT the calculation of the TD-DFT tab. A raw SEC signal is not shown.

Whatever does not fit is named in a note below the figure.

### NMR stack

- Spectra with a different reference substance for the δ scale than the first are not shown.
- The ppm range is kept per nucleus.
- **Gap** counts in multiples of the highest signal.
- Scaling uses the highest absolute value in the shown or chosen range. It must exceed 6σ of the noise.
- **Ignore solvent signal** excludes only the single lines of the residual signal, not the whole pattern. A signal of the compound between them stays. A note tells you if the solvent is not recognized.
- **Break Axis** cuts out the widest stretch between two signals and leaves 15% of the gap as baseline at both ends. Without two signals, or with a gap below 5% of the range, it is the middle third.
- All ranges of a broken axis have the same scale. Ranges that overlap or touch are merged.
- With a broken axis, only the ranges shown count for the scaling.
- With scaling on, a spectrum without a signal above the noise is not shown.
- Caption and methods text state ranges and factors. CSV and Excel keep all points unscaled, with the factor in the column header.

### Table

**From the Tabs** offers these values:

- Compound and synthesis: formula, molar mass, melting point, yield [%].
- Spectroscopy: UV-Vis (λ_max, ε, solvent), fluorescence (λ_abs, λ_em, Stokes shift), EPR (g, hyperfine couplings, D, |E/D|), HRMS (ion, m/z calculated and found, Δ [ppm]), kinetics (λ, remaining [%], t½).
- Electrochemistry: CV (E½, E_pa, E_pc, ΔE_p per redox couple, reference), SEC (apparent E½, reference), H-Cell (Q_theo, discharge capacity of first and last cycle, retention, mean CE, cycles, duration).
- Structure and calculation: X-ray, DFT (method, E(el), G, HOMO, LUMO), TD-DFT (λ, f, E of the strongest transition).

- HRMS Δ above 5 ppm is marked.
- X-ray: every parameter selected in the X-Ray tab with its standard uncertainty from the CIF. One column per atom labels, e.g. "C6–C7 / Å", filled for all compounds with the same labels. Also space group and crystal system.
- IR and NMR tolerance: default IR ±15 cm⁻¹, ¹H ±0.5 ppm, other nuclei ±2 ppm. Without a hit the cell stays empty.
- If a compound has several structures or calculations, choose one in the compound's card. Default is the first.
- Own quantities appear in the header as "quantity / unit".

### Composite figure

All panels share font size and line width. **Shared x axis** applies to panels above each other with the same x quantity and reference; numbers appear only at the bottom. The export is vector graphics throughout, plus one CSV per panel. The caption is assembled from those of the panels.

### Quick comparison

What is not recognized is never guessed. Reasons include an unknown format, UV-Vis without concentrations (so no ε) or an H-cell without its `CHARGE_DISCHARGE/` folder. A PDF may be an HRMS report or an IR spectrum; then you choose.

### Complete SI

Included comparisons come after the compounds in the chosen chapter, numbered on as "Figure Sn" or "Table Sn". Default chapter: CV stack → Cyclic Voltammetry, NMR → NMR Spectra, spectra by content UV-Vis, IR or EPR, table → own heading at the end as in the **Other** tab. The export message names comparisons without a current snapshot. Exports overwrite files of the same name.

## Compound

### Formula and molar mass

- Both follow the drawing, isotopes such as D included, unless you change them by hand.
- A new drawing or formula sets the molar mass. A molar mass you entered yourself stays.
- The molar mass is kept with two decimals.
- UV-Vis (ε), Fluorescence, IR + EA and HRMS follow the compound. A change replaces values entered there; a replaced molar mass is reported and can be undone.
- Nothing is entered twice in the UV-Vis (ε) tab: **Edit …** next to the molar mass opens the compound. The structure can be hidden there per series.
- Every compound starts with empty ChemDraw files: `structures/<name>.cdxml` and `…_scheme.cdxml` (document settings ACS 1996).

### Salts and charges

- Recognized counter-ion labels: PF6, SbF6, AsF6, BF4, ClO4, OTf, NTf2, BArF, BPh4, OAc, OTs, NO3, HSO4, SO4, I3, N3, also "[BArF4]−". The charge may be only in the text ("Br−").
- A number before the charge sign is the charge only on a monatomic ion: metal with + ("Fe2+"), O/S/Se/Te with − ("O2-"). Otherwise it is an index ("NH4+", "BF4-", "O2+").
- "SO42-" is ambiguous and only reported. "SO4 2-" (space), superscript and "[SO4]2-" are clear, also in a typed formula.
- An unknown label is named; formula and molar mass stay empty.

### Melting point, purity, internal details

- The tab carries the SI number, otherwise the lab notebook no. The name appears in the window title.
- The melting point starts the characterization paragraph of the SI.
- The purity sentence reads e.g. "Purity was established by ¹H and ¹³C NMR spectroscopy and elemental analysis." (ACS, Angewandte). Without an entry there is no sentence.
- Suggestion: if the elemental analysis is within 0.4 % for all elements, it is suggested, otherwise the ¹H/¹³C nuclei from the NMR line. Nothing is entered without **Use suggestion**.
- The lab notebook no. is shown in the overview and found by the search, never in the SI, Word or data package. **Sample number** appears with **Sample left**.

## SI section (Word)

### Characterization paragraph

Structure: **m.p. …; IR …; HR-MS …; UV-Vis …; Elemental analysis …**. UV-Vis line: *λ*_max: 350 nm (*ε* = 12000 cm⁻¹ M⁻¹), … with the bands as in the figure, ascending, ε as an integer. Non-breaking spaces join numbers and units, so Word never separates "298 nm" or "ε = 8440".

It is followed by the crystal-data table, selected parameters and captions of the X-Ray tab, and the DFT calculations, each in its chapter.

### Figures on the page

Every chapter starts on a new page with its methods text, and the data follow on the next page. If the text is shorter than 3 cm, they are placed directly below it.

The figures of all tabs with data (UV-Vis (ε) per series, IR, HR-MS, TD-DFT, UV-Vis kinetics, fluorescence, CV, SEC, EPR) and the NMR spectra come two per page. If figure and caption do not fit, both are scaled down, keeping the aspect ratio. Below a longer text one more figure follows on the same page as long as it stays at least 7 cm high.

Figures are at most 16 cm wide. Word file and PDF are made from the same finished layout; the page numbers in the table of contents of the PDF are the printed ones.

### Captions

UV-Vis: "UV-Vis spectra of **X** in THF, measured in 0.1 cm quartz cuvettes." The solvent is set under Analysis in the ε tab. CV, SEC and EPR take scan rate, iR compensation, reference, potential range, band, g and couplings from the data, and concentration, solvent, electrolyte or species from the fields on the **SI Text** page. Formulas there already show subscript digits. The texts are justified.

### Methods texts

Each methods text is an English paragraph with exactly the evaluation steps and settings used, followed by the results. Examples: ε with baseline window, OLS model, cut-off, SE/95% CI; EPR with baseline polynomial, field calibration, S = 1/2 fit, kinetics. The export writes the same text as `…_methods.txt`.

The setup text is stored neither in the compound nor in the repository.

### Font

The font applies to the SI and all Word exports, default Arial as in the group's SI. The size stays 11 pt because "two figures per page" is calculated with this line height. Word files open in normal mode (Word 2013+).

### What is stored where

- This computer remembers parts and font.
- The compound stores the figure selection; it can be undone and also applies to the complete SI.
- A compound without its own selection takes the earlier selection of this computer.
- The structure of one compound is stored in the compound.
- The structure of the complete SI is in `si.elucida` in the project folder; the file is created with the first change. Undo on that page applies to the structure.

### Complete SI

It reads saved files only. The message after **Data packages** states the number of files and what is deselected per compound. Deselected figures are missing there as in the compound SI; both messages name them, the complete SI per compound. The message after the SI export also names tables with their own "In the SI" (IR calculation, excitations, NTO).

### Publisher presets

Each preset states when its source was read. According to the sources, the dimensions apply to figures in the main text. The figure style changes only the files of the SI and of exports. The data rules set when HRMS and elemental analysis are shown as a warning; measured values never change.

A project keeps its values even if the preset is changed or deleted later. Sizes and fonts are checked only after exporting the SI or with **Check figures now**.

## Synthesis tab

### Amount check

Amounts such as "(1.03 g, 5.00 mmol, 1.0 eq.)" or "(99%)" are compared with the reagent table: M or formula, mass, volume, concentration, density. Deviations beyond the rounding of the given digits are flagged.

Labels in the scheme such as `NaBH4 (1.5 eq.)` or `Pd(PPh3)4 (5 mol%)` count as equivalents. Explicit amounts win.

### Drawing and files

The editor keeps up to 20 earlier versions in `structures/.editor-backups/`. If a drawing comes from another program, its last state stays there for good as `…-original`. The canvas follows the canvas button (light or dark, display only); switching restarts the undo history.

Only the topmost reaction with its conditions goes into the SI, in the preview as well as in the embedded CDX. From a CDXML alone Word cannot create an editable object; that needs the .cdx. ChemDraw opens the snapshots in `<name>_structures/` on any system.

## NMR tab

### Reading files

- The nucleus of an MNova SVG comes from the axis label. Order of the spectra: ¹H, ¹³C, other nuclei by mass number, then 2D (COSY, HSQC, HMBC, NOESY …).
- An MNova text is also read with decimal commas, with "¹H NMR" and without the final full stop. The text in the field stays as it is. A hint names ambiguous parts.
- The temperature is 298 K, or comes from `acqus` (with an overview of frequency, O1P, pulse program, scans).

### Bruker folders

- Accepted are an experiment, a dataset (10, 11, …) or a folder with several datasets; by drag and drop also a single file of the experiment (fid, ser, acqus …) or its pdata folder.
- Each experiment is copied completely into the compound, sorted by kind (`data/nmr/1H`, `13C`, `DEPT135`, `HSQC` …).
- If exactly one experiment fits a spectrum, it is assigned (parameters, temperature).
- A 1D folder without a matching MNova spectrum becomes an own spectrum, not chosen for the SI.
- Experiments whose processing is not checked (e.g. a window other than EM, linear prediction) appear as TopSpin's 1r with a message.

### MNova documents

- The file is kept unchanged in `data/nmr/mnova`.
- With MNova installed, MNova exports a copy in the background. Every page with a spectrum becomes `<document>_<page>.svg` in `data/nmr/mnova/<document>/`; MNova's reports are in `manifest.json`.
- Identical spectrum objects on one page (inset, zoom) are one spectrum. Different ones are named and give no line.
- ¹H lines come from the multiplet report only. Other nuclei: from the multiplets, otherwise from the peak labels. 2D never goes into the line. Per nucleus the first report counts, further ones are named.
- The FIDs attach as raw data to the one matching spectrum. The source stays MNova until you choose own processing; MNova's referencing is then a suggestion. FIDs without a unique match stay as folders (**Bruker folder …** in the card of the spectrum).
- Without MNova, after the time limit or on an error (also a path with a comma), Elucida reads the document itself: every readable 1D spectrum with an FID becomes an own spectrum, 2D spectra and unchecked MNova versions are named. The message gives the reason.
- Dropped together with SVG files, a document only adds its FIDs to them.
- Temperature and type of a 2D spectrum come from the acquisition data in the document.
- **Read Again** matches by the measurement (acquisition time and original file), not by page number. Temperature, solvent, structure and assignment stay. New pages are added, deleted ones leave the list. One undo step brings the old state back.
- If you drop a file of the same name changed elsewhere again and it contains one of the measurements, it replaces the old version in the list (whose file stays).

### Processing own spectra

- The spectrum is computed from the FID, the phase comes from procs.
- **Baseline:** the default for ¹H and ¹³C is a fifth-order polynomial through the signal-free points (Golotvin–Williams), with broad signals (20 to 500 Hz) included in the fit as Lorentzian lines and not subtracted.
- **Fifth-order polynomial** alone is like TopSpin ABSG 5 (checked against TopSpin) and takes area from broad signals (about 40 % at 200 Hz).
- **Third-order Bernstein polynomial** matches the model of MNova's "Advised" setting. MNova's choice of points is not rebuilt and not checked.
- **Subtract broad background** (other nuclei) also removes broad signals.
- **Without TopSpin processing:** exponential window of 0.3 Hz (¹H, ¹⁹F) or 1 Hz (other nuclei), zero filling to the next power of two from TD. The card says so.
- After a change of window, phase, baseline, reference or number of nuclei, confirmed signals are set to "check" and are printed only after confirming them again.
- Older compounds with measurements stored as raw data only: choose **As spectrum** in the card **Raw Data**.

### Phase and reference

- TopSpin's calibration is never taken over. The suggestion is the solvent residual signal (Fulmer 2010, ¹H and ¹³C).
- The phase from procs starts as "not confirmed" (TopSpin's phase is often poor for ¹³C).
- **Auto phase** looks for the smallest negative area at the signals. It is valid for spectra with positive signals only and is a suggestion, often not accurate for ¹³C. There is none for DEPT and APT.
- By hand: left mouse button PHC0, right button PHC1, with a movable pivot.
- DEPT: the solvent does not appear, so there is no reference suggestion.
- If no singlet stands alone, Elucida lists candidates; click the right peak in mode L.
- **Unified scale:** X nuclei are converted to the IUPAC scale via the own ¹H of the same sample on the same magnet (reference confirmed there). Without it the axis stays nominal, not calibrated on the sample. ¹⁵N: against MeNO₂ or NH₃ as chosen.

### Signals, integrals and peaks

- **Find multiplets** (¹H only) finds first-order signals (Hoye 1994), uncertain ones as "m", without the lines of the residual signal. Signals below **Smallest Area** (share of the largest signal area, card of the spectrum under **Evaluation**) are left out; the number is shown.
- For DEPT and APT the sign matters, the phase comes from procs only, and there are no integrals. ¹³C has no integrals.
- Without scaling the first integral is 1; numbers of nuclei exist only after scaling.
- **Find peaks:** for ¹³C from 5σ without the residual signal, for other nuclei except ¹H from 6σ and 1 % of the highest line, for ¹H the lines of the signals found.
- With a confirmed phase only the highest maximum within ±1 Hz is suggested. The number of further maxima left out is shown.
- δ and J are printed for confirmed signals only, otherwise range + m. Open suggestions are counted. An unresolved J is printed only with **Keep J as typed**.

### The SI figure of own spectra

- Its range is set only by the field **Range** (card **Axes**). Auto = 9…0 ppm (¹H) or 200…0 ppm (¹³C), widened until every signal of the NMR line lies inside with a margin (¹H 0.5, ¹³C 5 ppm), rounded to whole ppm or 10 ppm (hydride at −8 ppm: 9…−9; carbene at 250 ppm: 260…0). Other nuclei: the whole spectrum.
- Free peaks, impurities and solvent never widen the range. An own range stays; a signal outside it is reported.
- The figure shows confirmed results only: the lines of the signals at the top, integral bracket and measured value below. If not all shifts fit, middle lines of dense multiplets have no number.
- Peak labels are 4 pt like the MNova template and can only be made larger. In the view the multiplet labels are at least 12 px high; the SI figure keeps the template size.
- **Height** above 100 % cuts tall signals at the top. **Apply to all spectra** does not copy range, height, size and insets.
- Insets: parts are separated by a "//" break, each cut is one undo step, the labels stand in groups above their part. If labels do not fit even at the smallest font, you only get a note; nothing is changed. A suggested inset without a free area is left out of the SI figure, with a note.

### 2D spectra

Contours (positive red, negative blue) with traces at the edges: own 1D spectra with confirmed phase and reference from the same magnet, otherwise the projection. The cross peak search runs in the part shown, without diagonal and streaks. Unconfirmed suggestions do not go into the figure.

### Additions to MNova images

- Structure as vector graphics: **Automatic** looks for the free spot nearest the top left. Alternatively top left, centre, right or by hand. The size is in % of a figure 16 cm wide and applies to all spectra.
- ACS and Angewandte ask for the number and conditions below the structure on every spectrum.
- Usual ranges are at least −1…10 ppm (¹H) and 0…200 ppm (¹³C, Angewandte −10…200). If the labels do not reach 0 or 10/200 or a signal of the line lies outside, you get a note. The image itself comes from MNova.

### Nucleus count against the molecular formula

¹H: sum of the H counts. Other nuclei: number of signals against the atoms of the element. Symmetry or exchangeable H can explain fewer. A hint only.

### Impurities

Basis: Fulmer et al., Organometallics 2010, 29, 2176, with table value and substance.

- **¹³C:** signals within 0.02 ppm (plus half the last given digit) of a residual solvent signal or an impurity in this solvent. A substance with several carbons counts only when all its C bearing H match.
- If the solvent signal is labelled in the ¹³C SVG ("77.00 CDCl3"), the comparison is shifted by its difference to the table (a sentence names it; more than 0.5 ppm: no comparison). Without a label there is no shift.
- Recognized names: CDCl3, Chloroform-d, DMSO-d6, (CD3)2SO, C6D6, CD3CN, CD3OD, D2O, THF-d8, Toluene-d8, C6D5Cl, TFE-d3. Others give no hint.
- **¹H:** only free peaks are compared, i.e. outside every multiplet of the ¹H line (centre ± half the first-order width from multiplicity and J, or the range of an "m", plus 0.01 ppm). Signals of the line are never marked.
- The ¹H peaks come only from MNova's peak report. Own spectra have no ¹H comparison, because automatic peaks hit the right and a wrong solvent column equally often. Without a peak list a sentence says so.
- A substance with several signals counts only when each hits its own free peak. One-signal substances (water, acetone …), the residual signal and the undeuterated solvent (toluene in toluene-d8) are listed in grey as "possible". No reference offset for ¹H.

### Decimal places

- **Digits of δ** (own spectrum): 0 to 3; Auto = two for ¹H, one for other nuclei.
- **Decimals in the SI:** affects only nuclei other than ¹H from the MNova text or peak list. Only the output is rounded; signals that would become equal keep one more decimal.
- **Decimals** under **Display** concerns the numbers above the spectrum (default: as SI line).

### Comparison

- Only own 1D spectra (Bruker FID or FID from `.mnova`) of the same nucleus and solvent. MNova images cannot be overlaid.
- The mode is saved, each switch is one undo step. The first switch adds the selected spectrum.
- The view shows the selected spectrum in front or on top. **Offset** 20–150 %.
- Label per trace: your own text, otherwise the temperature if it differs, otherwise the file name.
- Caption = "¹H NMR (500 MHz, THF-d₈, 193–298 K) of **X**." (temperatures as a range) plus your sentence.
- **Export** writes `<compound>_NMR_comparison_<nucleus>` (SVG, PDF, PNG) to `figures/`. The Word files put the comparisons after the spectra under the **SI heading** (default "NMR Comparisons"), the complete SI as a subchapter at the end of the NMR chapter.
- One range for all traces (union), without structure and analysis. Not in the slides (PPTX), like all NMR figures.

### Prediction

Positions only (medians from nmrshiftdb2 for CDCl₃), no couplings, no NH/OH signals; with another solvent a note says so. It is not saved and never appears in the project file, SI, Word, PPTX, data package, "Copy figure" or SVG/PDF/PNG. The licence note of nmrshiftdb2 is below the view. If a shown reference is not confirmed, a note warns that the position is uncertain.

## IR + EA tab

### IR data and bands

- Elucida recognizes the OPUS print-out by its layout: axis titles "Wavenumber cm-1" and "Transmittance"/"Absorbance", peak values vertical at the peaks. With only the PDF, the spectrum is read from it too.
- Other PDFs and images (e.g. a table with "1713.5") give integers (x.5 rounded up) between 350 and 4500, with line and crop in the tooltip. Nothing is preselected.
- Range: the default is the whole measured range.
- Intensities relative to the strongest band: s from 60 %, m from 30 %, otherwise w; br from a full width at half maximum of 120 cm⁻¹. They need the spectrum file.
- Output: integers, descending.
- **Subtract baseline** computes a concave rubberband like OPUS method 3, in absorbance (points and iterations from the OPUS history, otherwise 128/50). It affects figure and peak search. With an OPUS PDF its peak values apply.
- Showing absorbance (A = −log₁₀(T/100)) does not change peak search or SI line.

- **Threshold as a line:** peaks are minima (%T) or maxima (A) beyond the line. While points exist it replaces the **Peak threshold**.

### IR calculation

- ORCA (5–7.0) or Gaussian, with IR intensities ("IR SPECTRUM" in km/mol or "IR Inten").
- Line spectrum or, with **Broaden**, Lorentzian profiles with the chosen FWHM. It is scaled so that the strongest calculated band in the shown range is as deep (%T) or high (A) as the measured one; in %T only the calculated spectrum is converted.
- **Scaling** multiplies the calculated frequencies (default 1.000). The factor depends on method and basis set.
- A band is assigned automatically only if exactly one calculated mode (from 5% of the strongest) lies within ± tolerance and that mode lies at no other band. A manual assignment overrides the automatic one.
- The page gives Δṽ = measured − calculated and the mean |Δṽ|. In the SI the table follows the figures (complete SI: computational chapter); the caption names level of theory, scaling and broadening.
- With IR and Raman stacked, the calculation is not drawn.

### Raman

- Text files (`.txt`, `.csv`, `.dat`, `.xy`): header lines are skipped; tab, semicolon, comma or decimal comma.
- Maxima above a threshold relative to the strongest peak in the range; peaks can be unticked in the table.
- The Raman line follows the IR line in the characterization paragraph.
- Raman figure: axis "Raman shift [cm⁻¹]", intensity in arbitrary units without numbers. Stacked: IR above, Raman below, common axis, both scaled to their range.
- If the calculation contains Raman activities (ORCA "RAMAN SPECTRUM", Gaussian `freq=raman` "Raman Activ"), the Raman figure shows them too (**Raman calculation**, scaling and broadening as for IR). Activities are not converted to intensities.

### Elemental analysis

- Calculated with conventional mean atomic masses; for salts for the whole salt.
- Deviations above 0.4 % are flagged (the usual limit of journals). A project's data rules can change or switch off the warning limit; they never change measured values.
- Output like the HR-MS line: **Elemental analysis** (%) calc. C₁₈H₁₈N₂O: C 77.67, H 6.52, N 10.06; found C 77.41, H 6.59, N 9.87.
- Duplicate analysis (Angewandte asks for both sets and the average): the line gives both and "(average …)", and the average is checked.
- Without EA but with a reason, the SI reads "Elemental analysis: …". A missing EA is not reported.

## HRMS tab

### Reports

- From the Word report, formula, ionisation, polarity and the measured m/z (from the embedded spectra) are read. The formula is checked against the embedded ChemDraw object; if it differs from the compound, Elucida warns.
- Preselected is the report value closest to the calculated one.
- SmartFormula PDF: found is the value of the table row with the ion formula of the chosen ion; Elucida computes calc. itself and warns if it differs.
- Other PDFs with a text layer: numbers with at least three decimals within ± 2 Da of calc. appear as candidates with text line and Δ. A value equal to calc. is marked. Scans and images go through text recognition; here, too, only a click takes a value.
- Header data (sample, path, operator) are never taken over. Images offered as figure are unchanged, the caption says "image from the instrument report"; never whole pages or logos.

### Ions and salts

Salts: preselected is the part with carbon (otherwise the cation), a cation as [M]⁺ (dication [M]²⁺, m/z per charge), an anion as [M]⁻. Older projects with a report or a found value keep the whole salt.

calc. includes the electron mass and has four decimals.

### Raw data

- The instrument's line spectra are read, not profile curves, also on macOS. mzML 1.1: centroid spectra only.
- Automatic LC peak: contiguous scans around the maximum of the ion current (± 10 ppm around calc.) with at least 50 % of the maximum.
- found = intensity-weighted mean. Scan count, range of the single scans and scatter (± mDa/ppm) are shown, because single scans can differ in the 4th decimal.
- With a report its value stays preselected; without one, the raw-data mean.
- The chromatogram shows the total ion current grey and the ion current of the ion red. The isotope pattern is mirrored, with fine structure that the TOF does not resolve (e.g. ¹³C/¹⁵N) merged. The M+1, M+2 … ratios are listed, measured against calculated.

### Check against 5 ppm

Angewandte names 5 ppm as the limit of high resolution. Deviation = found − calc. It is shown for checking only, not in the line. A project's data rules can change the warning limit.

### Contaminants

Default window 5 ppm. Basis: Keller et al. 2008 and others, own entries (on this computer), starting materials and reagents of the synthesis scheme, fragments (−N2, −H2O, −CO, −CO2). Nothing is hidden, nothing goes into the SI line or the export.

### Older compounds

MS data of the former IR + MS tab are taken over automatically.

## HPLC + TGA tab

### Integration

- Area = ∫(signal − baseline) dt between the limits (trapezoidal sum). Terms after IUPAC (Ettre, Pure Appl. Chem. 1993, 65, 819). The baseline is never preset.
- **each peak:** straight line between the limits of each peak. **common, with drop:** one line from the first to the last limit, perpendicular drops. **through points:** line through peak-free times. **none:** signal as recorded, sensible only after blank subtraction.
- **Average at the limits:** baseline value as the mean within ± window; 0 = the data point itself.
- t_R = highest point. Area% = share of the sum of integrated areas; without response factors never a mass or mole fraction.
- "Not resolved": valley at a shared limit above 2 % of the smaller peak. "Below the baseline": negative area above 2 %.
- Overlapping limits are rejected.

### ee and dr

- ee = |A1 − A2|/(A1 + A2) (IUPAC Gold Book); enantiomers have the same response in an achiral detector.
- dr only with an entered factor f (first : second) or explicitly assumed equality: ratio of A1/f and A2.

### TGA

- Δm/% = 100·(m(T1) − m(T2))/m_ref. Reference: mass at T1 or first data point.
- Solvate content: w = 100·Σ n_i·M_i/(M + Σ n_i·M_i), with the same atomic masses as the EA.
- One heating run only; the temperature may step back by up to 0.5 K. A mass gain between the limits is rejected.

### DSC

- ΔH = ∫(Φ − Φ_base) dt/m with a straight line between two chosen temperatures; endothermic positive. Time comes from the file or from the **Heating rate**.
- Onset: intersection of the baseline before the peak (fitted line in the chosen range) with the steepest tangent of the leading edge (**Window of the tangent**). Extrapolated onset temperature as in ASTM E1356; terms: Lever et al., Pure Appl. Chem. 2014, 86, 545.
- If the areas on both sides of the baseline leave less than half as net area, there is no result; from 10 % there is a note.

## UV-Vis (ε) tab

### Evaluation

Beer–Lambert: A/d is plotted against c and fitted per band. ε is given with standard error and 95 % confidence interval.

### Concentrations from the name

- Recognized units: `mgml`/`mg_ml`/`mg/ml`, `mM`, `uM`/`µM`. `p` stands for the decimal point.
- A leading zero (`05mgml`) counts as unclear.
- A path length such as “1mm cell” does not count as a concentration.
- If a name contains several different concentrations, you enter the right one.
- With commas between the columns, the decimal sign must be a point, or the number must be in quotes.

### Structure

Without an SVG, PDF or PNG of the same name next to the CDXML, Elucida redraws the structure (ACS 1996 style). With one, the drawing is taken unchanged from that file and the molar mass from the CDXML.

### Molar mass and specific coefficient

The molar mass is used only for mg/mL, not for mM or µM. It is calculated from CDXML, isotopes such as D included. Without it, Elucida reports the specific absorption coefficient *a* in L g⁻¹ cm⁻¹ instead of ε.

### Baseline

- **Automatic (series)** (default): the window lies where the most concentrated sample absorbs least. Only the part of the window value that does not scale with c is subtracted (instrument or cuvette offset). A residual proportional to c counts as real absorption.
- **Automatic (simple)** subtracts the whole window value.
- **Manual window** subtracts the mean in the chosen range from every spectrum.
- The baseline always uses the full data range, independent of the shown λ range.

Compounds evaluated earlier with a manual window keep the former rule (median, without the part proportional to c) until you click **Re-evaluate** in the note below the figure.

### Fit and bands

- Points above the limit (default A = 1.0) are left out of the fit.
- Bands are searched within the shown λ range or given as a list.
- Fewer than 3 points: no ε.

### Warnings

- fewer than 4 fit points
- significant intercept (> t(0.975; n−2)·SE)
- R² below the threshold (default 0.98, **min. R² for figure**; 0 = show all)

A band below the threshold stays in the table (R² cell red), CSV and Excel report and is only missing in the figure. With 4 points, R² alone says little: check the confidence interval before lowering the threshold.

### Rounding and conventions

- ε (M⁻¹ cm⁻¹) and its errors are integers (e.g. 7264 ± 318), the same in table, figure, SI line, methods text and Excel.
- *a* is rounded to the precision of its standard error.
- Rounding is half up (7264.5 → 7265). The results CSV keeps the full values.
- R² refers to the mean also for a fit through the origin (1 − RSS/SST). Excel's LINEST without a constant reports a larger value there.
- R² has two decimals. **R² decimals** (card **In Figure**) changes this for all tabs of the compound. CSV and Excel keep the full value.

### Label placement

λ labels sit just above their band if there is room (also in SEC and fluorescence), otherwise in a row at the top. If they would not run left to right by λ, or would cover the legend, the whole figure uses the row. A dragged label stays where it is.

### Predicted colour

Transmission 10^(−A) under daylight, CIE 1931 colorimetry. Concentration and path length can be chosen (Beer–Lambert, default: highest measured concentration in 1 cm). Fluorescence and scattering are ignored, screens are not calibrated.

### Reset display

**Reset display** changes colours, axes and labels, nothing scientific. Data, analysis (ranges, baseline, fit, thresholds, selections), measurement details, caption and export size stay. Where the axis range also limits the analysis (here the peak search), it stays too. X-Ray and DFT also have **Reset display** next to **Reset view**.

### Excel report

`<series>_report.xlsx` has three sheets:

- **Results:** the table of the app (λ, ε ± SE, 95 % interval, R², n, notes). Next to it ε, recalculated independently with Excel formulas. Below, two charts (spectra; A/d vs. c with lines) and the measurement details: unit, path length, molar mass, model, cutoff, baseline window, measurement files.
- **Calculation:** all bands side by side, with the data points (A, A/d, “in fit”) and the regression as Excel formulas: n, m, b, R², ε, SE, confidence interval, below them x̄, ȳ, Sxx, Sxy, RSS, s, SE(m), SE(b), t.
  The yellow “in fit” cells (1 or 0) can be changed. The chart shows the state at export, as numbers, so it also appears in Protected View.
- **Spectra:** A(λ) of all samples, corrected and raw, with the offset subtracted per sample.

The cells hold the full value; only the number format rounds as in the app.

## TD-DFT tab

### Broadening

Transitions are broadened with Gaussians in energy. FWHM (default 0.3 eV) and an empirical shift can be set per calculation. ε follows from the oscillator strengths as in GaussView:

ε(ν̃) = 1.306·10⁸ · Σ f/σ · exp(−((ν̃−ν̃ᵢ)/σ)²)

### Sticks and normalization

Curve and sticks always share one scale factor. Each stick is the height of its own Gaussian, the curve is their sum. The **Reference** is the curve maximum or the strongest stick. **f on the right axis** shows the oscillator strength as a second scale. It is left out with a note if the calculations use different scales.

With ε and absorbance, the axis title says “(scaled)” or “(offset)”, and the caption gives factor and offset for each curve. The CSV contains the true values. Your own axis title stays; the tab reminds you of the addition.

The automatic y range always contains every curve.

### SEC spectra

As a series, everything is normalized with one common factor to the start spectrum. Isosbestic points are kept. Intermediate spectra are grey, start blue, end red, and the legend gives the potentials. There is no ε because path length and converted concentration of the thin-layer cell are not known exactly.

### ESD, SOC, triplets

- The x unit of `.spectrum` comes from `%ESD UNIT` of the input next to it or from the value range, and can be changed.
- Triplet marks (without SOC, f = 0) have a fixed height and do not contribute to the curve (ORCA 4–6, Gaussian).

### Combined calculations

The transitions are merged and broadened together, with one weight per calculation (default 1 = sum, e.g. 0.7/0.3 for conformers). Identical states in both calculations trigger a warning, because they would count twice.

### Colour in solution

A = ε·c·d with the chosen broadening, default 1 mM in 1 cm. Qualitative only: TD-DFT energies are often off by 0.2–0.3 eV.

### Table of excitations

- Columns: state (S1, T1 … as read), E in eV, λ in nm (integer), f, main contributions (orbital → orbital, weight in %).
- Names relative to HOMO/LUMO come from the occupations in the output.
- Weights: ORCA as printed under the excited states. Gaussian 2c² from the printed coefficients c (closed shell) or c² per spin (open shell). De-excitations are not counted.
- Outputs without a composition (old tables, SOC, spin flip) give the table without contributions.
- You can set an f threshold, a contribution threshold and “only states in the shown λ range”.
- Values are those of the calculation, without the shift of the figure.
- In the overall SI the table is in the computational chapter, otherwise after the figures.

### NTO

- Pairs and weights come from the block “NATURAL TRANSITION ORBITALS FOR STATE N” of the TD-DFT output, assigned by energy. Without that block the Molden file is refused.
- With cubes, the hole is the lower MO number (e.g. orca_plot, Gaussian cubegen with `Pop=(NTO,SaveNTO)`). The weight comes from the NTO block, otherwise enter it as given by your calculation or leave it empty.
- Empty isovalue: 80 % of the orbital density.
- The rotation applies per state to export and SI. The arrangement (side by side or stacked) follows the automatic view.

### Caption and CSV

The caption follows the visible entries: “Experimental and calculated (TD-DFT) UV-Vis spectra of …”, measurements only “UV-Vis spectra of …”, calculations only “Calculated (TD-DFT) UV-Vis spectra of …”.

`…_transitions.csv` holds state, E in eV, λ in nm, oscillator strength and multiplicity, without the shift and weight of the figure. It also lists every printed contribution (no threshold) and the weight rule.

### Older compounds

Figures with one structure per spectrum (up to 1.1, then called “UV-Vis overlay”) are kept but cannot be set up anew.

## UV-Vis kinetics tab

### Times and series

The time comes only from the measurement file (Cary CSV “Collection Time” per sample, assigned by column order, US and German date format). File name and file date never count. Instrument baselines (“Baseline 100%T/0%T”) are not offered. The series is prefilled only when the sample name states a concentration unambiguously (“…-20uM”).

### Decay

A(t) = A0·exp(−k·t), least squares on the measured absorbances, from three points. Given are k with its 95 % interval and t½ = ln 2/k. If the absorbance rises, k < 0 and there is no half-life.

### Titration

- Equivalents are suggested from the sample name (for a file with one spectrum also from the file name), e.g. “…_0.5eq”, “1,5 equiv”, “0p25eq”.
- Isosbestic points are marked only where all spectra agree within the tolerance (max − min, default 0.01) and the change between first and last spectrum reverses. Otherwise there is none.
- Absorbance as measured, no correction for dilution. Only the binding fit uses the volumes.
- The SI contains both titration figures with their own captions.

### Binding constant

Exact 1:1 model H + G ⇌ HG (Thordarson, Chem. Soc. Rev. 2011, 40, 1305; Hibbert, Thordarson, Chem. Commun. 2016, 52, 12792), without assuming an excess. One constant K for all wavelengths, signal contributions linear at each λ. No linearized plots.

- Volumes are taken as additive. Absorbances are interpolated linearly between data points.
- At least six different guest concentrations are needed.
- Automatic wavelengths: largest increase and decrease where all spectra are below A = 1.5. The weaker one only from a fifth of the stronger. The figure shows at most five.
- 95 % interval of log K: residuals pooled per solution, with leverage correction (Liang, Zeger, Biometrika 1986, 73, 13; MacKinnon, White, J. Econometrics 1985, 29, 305). It is wider than in programs that count every wavelength separately.
- If entered equivalents and volumes differ by more than 5 %, you get a note.

Whether K is determined is checked by an F-test against “no binding” (level 0.01) and the profile of the sum of squares (Bates, Watts, Nonlinear Regression Analysis, 1988):

- open on one side: only a limit
- interval wider than a factor of 5: only the range, no value
- K·[host] above 100: refused; above 20: note
- systematic residuals or less than 50 % bound: note

Tested with invented titrations (14 solutions, 1 to 101 λ, error of the guest amount 0–2 %): the interval covers K in 90–99 % of cases.

### Eyring

ln(k/T) = −ΔH‡/(R·T) + ln(k_B/h) + ΔS‡/R, with a transmission coefficient of 1 (Eyring, J. Chem. Phys. 1935, 3, 107; Lente et al., New J. Chem. 2005, 29, 759).

- At least four different temperatures.
- Unweighted in ln k. If every row has u(k), weights are (k/u)².
- 95 % intervals with t(0.975; n−2) from the scatter about the line. The uncertainty of the temperature is not included.
- ΔG‡ = ΔH‡ − T·ΔS‡ with the full covariance. Default temperature 298.15 K.
- With M⁻¹ s⁻¹ the values refer to 1 mol L⁻¹.
- Notes appear for a temperature range below 20 K and if ΔS‡ does not differ from zero.

### Result files

`…_results.csv`: series, name, time, A, relative (until 1.3 `…_kinetics.csv`). `…_summary.csv`: per series first and last value, remaining %, duration, k, t½. `…_titration.csv`: equivalents, name, A.

## Fluorescence tab

### Normalization and Stokes shift

Absorption and emission are normalized to 1, the absorption to the maximum in the band of interest.

Δν̃ = 1/λabs − 1/λem in cm⁻¹, rounded to 10 cm⁻¹: peak positions from ~1 nm data are not more precise.

### Emission range and scattered light

λem is searched and normalized to 1 within **Band** under **Emission**, and the caption gives the range. “auto” uses the whole spectrum. If λem lies within 12 nm of λex or 2·λex, the tab warns. The value itself does not change.

### Inner filter

From A = 0.1 at λex, the inner-filter effect distorts the emission spectrum and lowers quantum yields. This applies only if absorption and emission come from the same solution.

### Reading the decay

- First column time, second intensity, header lines are skipped.
- Separators tab, semicolon, comma or space, decimal point or comma.
- The time unit (ps, ns, µs) comes from the column header, otherwise you choose it.
- At least 10 points, time strictly rising.

### Lifetime fit

I(t) = Σ A_i·exp(−t/τ_i) + B with one or two exponentials.

- With IRF: the IRF (unit area, shift fitted) is convolved over the whole decay.
- Without IRF: tail fit from an adjustable time after the maximum, no deconvolution. The methods text says so.
- Integer values (counts): Poisson weights 1/max(N, 1) and reduced χ². Otherwise unweighted, without χ².
- 95 % intervals of τ from the covariance of the fit.

Average lifetimes: amplitude-weighted ΣA_iτ_i/ΣA_i, intensity-weighted ΣA_iτ_i²/ΣA_iτ_i. With a negative amplitude (rise) there is none.

### Photophysical properties

k_r = Φ/τ, k_nr = (1 − Φ)/τ, only from what is available (empty columns are left out). Φ must lie between 0 and 1 (0 < Φ ≤ 1 or in %). With two exponentials you choose the average lifetime, and a note names it.

### Relative quantum yield

Φ_x = Φ_s·(S_x/S_s)·(n_x/n_s)²

S is the slope of the integrated, corrected emission in photons against the absorption factor 1 − 10^(−A) (Brouwer, Pure Appl. Chem. 2011, 83, 2213; Würth et al., Nat. Protoc. 2013, 8, 1535).

- Spectra in radiant power are converted to photons by weighting with λ.
- At least four solutions with A < 0.1 per series. Higher ones stay visible but are not counted.
- Sample and standard need the same excitation wavelength and instrument settings.
- Integration covers the common range of all spectra unless you give limits. No solvent blank is subtracted.
- The uncertainty contains the standard errors of the slopes and entered uncertainties, e.g. of Φ_s.
- Absorption spectra are assigned to the solutions by name, otherwise by concentration.

### SI

The SI gets a second figure (decay with residuals) with its own caption. The methods text gives model, weighting, intervals and results. `…_decay.csv` holds time, measured value, fit and residual.

## CV tab (cyclic voltammetry)

### Files

- Gamry .DTA: Framework 6/7, both table variants; the current is recorded after IUPAC (anodic positive). Scan rate, electrode area and cycles come from the file.
- Also EC-Lab (.mpt), CH Instruments, Autolab NOVA and PSTrace.
- For unrecognized text files you assign the columns. The current keeps the sign of the file; **Reverse Sign** applies per measurement.
- Pulse voltammetry (DPV, square wave): Gamry tables with the columns "Vstep" and "Idif" give one curve of difference current against potential; the caption names technique and pulse parameters. Checked with a real square-wave file, not yet with a real DPV file. Other tables are refused.

### Redox couples

Per potential window: E_pa (current maximum in the forward scan), E_pc (minimum in the reverse scan), E½, ΔE_p, i_pa, i_pc and the peak-current ratio after Nicholson. It accounts for the decaying forward current; ≈ 1 means chemically reversible.

- Peaks at the window edge are marked red.
- Windows with two waves (more than one maximum in the forward or minimum in the reverse scan) are marked red. Such rows count nowhere: not in regressions, labels or comparison.
- A second wave counts only if it reaches 3% of the largest current of the curve, the same minimum height as in the search.
- **Find automatically** ends each window at most halfway to the neighbouring wave, otherwise at 0.25 V.
- In the results table the name states the scan rate ("50 mV s⁻¹"; an own name without it gets it appended). The E½ and ΔE_p tiles show the first valid row.

### Baseline

On by default. i_p is measured against a straight line through the current before the forward peak (charging current and background), extrapolated beneath the peak. For the reverse peak it is shifted by the step of the charging current at the switching potential (2·C·v); Nicholson corrects the decaying forward current. Peak potentials are unchanged.

- The **Gap** to the peak is adjustable. Default 0.20 V; compounds created before version 1.1 keep 0.15 V.
- For an ideally reversible wave about 0.3 % of the peak current remains 0.20 V before the peak. i_p comes out at most 1 % too small (with 0.15 V it was 1–3 %, D accordingly 2–6 %).
- If the range before the wave is too short, the baseline ends 0.15 V before the peak. The program says so; i_p can then be up to about 6 % too small.
- If there is no such range at all, this is flagged and the run is left out of the regressions.

### Referencing

- As measured (reference electrode, e.g. Ag/AgNO₃), internal (Fc or Ac₂Fc couple in one run) or a manual shift.
- Internal: E_Fc = E − (E½,ref − E°ref). E½ of the reference vs. Fc⁰/⁺ is editable.
- The default Ac₂Fc +0.49 V is a value for CH₂Cl₂ (Connelly, Geiger, Chem. Rev. 1996, 96, 877). Enter your own for other solvents.
- When clicking, each click snaps to the peak within ±80 mV (the same parabola as for the couples); E½ is their mean. **Esc** cancels, and it is one undo step. The reference run must be shown.
- A reference window is stored like a typed one; windows of older compounds keep working.
- Each run can have its own standard (also the couple in the same file, e.g. "with Ac₂Fc") or its own shift.
- Pure reference runs are left out of the scan-rate analysis.
- The structure of the standard (ferrocene or 1,1'-diacetylferrocene as a sandwich) stands above its oxidation peak at the bond length of the compound's structure. On by default; the CV stack of a comparison has the same switch, off by default. The caption names the internal standard anyway.

### Scan-rate regressions

From three scan rates per group and couple: i_p vs. √v (Randles–Ševčík) and log i_p vs. log v (slope 0.5 diffusion-controlled, 1 adsorbed), each with a 95 % confidence interval. They form a second table below the peak data, one row per couple and peak; N is the number of runs.

E½ equals the formal potential only if both forms have the same diffusion coefficient. ΔE_p also contains the iR drop (especially in THF). The trumpet plot is not fitted.

### Diffusion coefficient

i_p = 0.4463·n·F·A·c·√(n·F·v·D/RT) for a reversible, freely diffusing couple, from the slope of the forward peak. Without area or concentration there is no D. The interval carries only the uncertainty of the slope, not of A and c.

D counts as a result only if ΔE_p at **every** scan rate is at most 10 mV above ΔE_p of the internal standard. The standard comes from the same run or from a separate one at the same scan rate (ΔE_p grows with v through the iR drop).

Without a standard or at another scan rate the limit is 2.22·RT/(nF) + 10 mV (57 mV + 10 mV at 25 °C). The methods text names the scan rates where this applied. Otherwise D is only "apparent"; table, CSV and methods text name the non-reversible scan rates.

### k⁰

Heterogeneous standard rate constant from ΔE_p at each scan rate, with D_O = D_R = D (**D for k⁰**, otherwise Randles–Ševčík).

- n·ΔE_p 66–160 mV: Nicholson's ψ in the approximation of Lavagnini (Electroanalysis 2004, 16, 505).
- Above that: Klingler–Kochi (J. Phys. Chem. 1981, 85, 1731); it needs α, which is never prefilled.
- Below 66 mV no value (too close to reversible).
- Only the range over the scan rates is given, never ±. Checked against simulated curves: −14 to +17 % (Lavagnini), −7 to +7 % (Klingler–Kochi).
- "(apparent)" if a run was recorded without iR compensation (Gamry file, otherwise project setup), if ΔE_p of the internal standard exceeds the D threshold or if D comes from a couple that is not reversible.
- If k⁰ falls by more than 25 % with increasing scan rate, a warning points to uncompensated resistance.

### Electron count n

n = [(i_p/i_p,std)·(D_std/D)^½·(c_std/c)]^⅔ per wave, from the baseline-corrected forward peak currents of sample and internal one-electron standard (Fc, Ac₂Fc) in the same voltammogram. Not rounded.

- Concentrations and both D are used only as entered, never estimated from the CV.
- A standard in another run or a custom standard gives no n.
- Reasons shown instead of a number include: standard separate, no baseline, waves overlap, not reversible, c or D missing.
- For an irreversible standard wave (ΔE_p above 2.22·RT/F + 10 mV) n is only "apparent".
- A note appears when n differs from the entered n.
- Coulometry: n = Q/(F·N), Q with background subtracted, from your entries only.

### Conventions

The Nicholson ratio uses baseline-corrected currents (the original uses the zero-current axis). It scatters by about ±3 % even for ideally reversible couples, depending on the switching potential.

### Conditions and text

- Fields: working and counter electrode, purge gas, instrument (manufacturer, model), polishing of the working electrode.
- Project card: instrument, working electrode, area, polishing, counter and reference electrode, atmosphere, iR compensation, convention, further details as free sentences. The CV tab then shows only the reference and the text.
- The caption stays short: iR compensation and plotting convention (IUPAC or polarographic, following **US convention**) only if the chapter paragraph of the project does not state them or the run deviates.
- In a project, the card **Cyclic Voltammetry: Setup** becomes running text, the first paragraph of the chapter "Cyclic Voltammetry" in the combined SI. An empty field drops its part; an area without unit is in cm², "mm2" becomes mm². Without a project the setup opens the methods text.
- The methods text (English) covers referencing, peak determination, baseline, Nicholson and regressions and gives the results per couple.

### Export

- `…_results.csv`: file name, cycle, scan rate, ΔE_p of the internal standard, |E_p − E_p/2|, flags for window edge, two waves, short baseline and invalid ratio, group, reference offset, iR entry of the Gamry file, currents with and without baseline, charging-current step, T. An empty cell means no value.
- `…_rate_fits.csv`: per couple and peak slopes and intercepts with intervals, R², log–log slope, D with bounds and status, k⁰ range, status and method.
- `…_electrons.csv`, a sheet of the workbook, and `…_methods.txt`.
- The CSV files are machine formats: comma-separated, decimal point, UTF-8, English ASCII headers "name [unit]" (e.g. "E_pa [V]", "v [mV s^-1]"), full raw values.

## SEC tab (spectroelectrochemistry)

### Times and potentials

BWSpec wavelengths come from the calibration coefficients in the file. The potential follows from spectrum time − start of the Gamry run, plus the time offset.

### Merged exports

`Merged spectral data` with two columns:

- The whole range is shown, in file order.
- Absorbance and raw signal are never mixed in a series, and neither is corrected or smoothed.
- Gaps in the numbering and jumps in the file times are reported. File times never set a potential.
- An assignment applies only once confirmed. Spectra outside the measurement are left out rather than given the end potential.
- The table reads “no; value” or “from-to; value” per line, e.g. `1-31; 0.95` for held steps.
- The source of the assignment is stated in the caption and methods text.

### Display

λ labels take the colour of the matching spectrum. The zero point is the mean of 780–820 nm. The caption reads e.g. “Color coding: **neutral** (blue), **radical cation** (green), **dication** (red).”

### Nernst fit

The fit of A vs. E gives an apparent E½ and n. In a continuous scan the electrolysis in the thin-layer cell lags behind (E½ shifted, n < 1). True Nernst values need potential steps at equilibrium. CV values take precedence.

### Heatmap

x = wavelength, y = spectra in order of acquisition from bottom to top. Colour = absorbance as measured or ΔA to the first spectrum shown (diverging, 0 in the middle).

The y axis is labelled with the potential (also when it goes up and comes back), without potentials with the time since the first spectrum, otherwise with the number. Maps: viridis, cividis, magma or RdBu, PuOr, coolwarm. Raw-signal series are called “raw signal”. The CSV holds the matrix (rows = spectra, columns = λ).

### Reference from the CV tab

The field is named after the CV tab's reference and shows its E½, e.g. “E½ Fc (CV)”, with a manual shift “Shift (CV)”. If the CV tab finds no reference, the axis stays against the SEC tab's electrode and the results say so.

### Number fields

“350,5” is 350.5 nm, “373,432” is two wavelengths. A wavelength outside the measured spectra is not drawn.

## H-Cell tab (charge–discharge cycling)

### Files

- Gamry "Cyclic Charge Discharge": main file with the capacity table, plus `CHARGE_#n.DTA`/`DISCHARGE_#n.DTA` from `CHARGE_DISCHARGE`. Other files in that folder belong to other experiments and are not imported.
- Other Gamry types are rejected with a message. Each measurement gets its own folder `data/hcell/<name>/`.
- A missing step file is noted under the preview; only what exists is drawn.

### Capacity and efficiency

- Capacity per half cycle from the column "Charge" (C → mAh: /3.6).
- Theoretical capacity from the file header (CAPACITY); your own value applies to that measurement only.
- Coulombic efficiency = Q_discharge/Q_charge of the same cycle.
- Retention = last/first evaluated discharge capacity; with only one evaluated cycle there is none.
- Mean efficiency over the evaluated cycles, duration over all. No smoothing.
- One measurement: black squares, red circles, blue triangles as in the group's SI. Several: one colour each (charge filled, discharge open circle, efficiency triangle), one legend block per measurement.

### Cycles left out

- New measurements: the first cycle does not count (**Leave out the first cycle**); the next one is the reference.
- If the run ended before the set number of cycles (fewer than 2 × CYCLES half cycles), the last one does not count either (**Leave out the interrupted last cycle**).
- Such cycles stay pale in the figure, grey in the table, with "evaluated" = 0 in the CSV. They are also left out of voltage and energy efficiency and of the fit.
- Older evaluations without these settings count all cycles until you press **Re-evaluate**.

### Capacity loss (fit)

Unweighted linear regression of the discharge capacity over the evaluated cycles with a discharge; standard error of the slope s/√Sxx with s² = SSR/(n − 2).

- Linear: Q = a + b·x, loss = −100·b/Q_fit(x₀). The reference is the fitted value at the first fitted cycle, taken as exact.
- Exponential: ln Q = a − k·x, loss = 100·(1 − e^(−k)), relative to the respective capacity. The error of k is propagated linearly.
- Per cycle, x is the cycle number. Per day it is a separate fit against the time at the end of the discharge, not a conversion.
- R² refers to the fitted quantity (Q or ln Q).
- **Last** takes that many of the last cycles (default 5, at least 3), otherwise **All evaluated**.
- Without a fit the reason is shown: "no fit, only … evaluated cycles with a discharge (at least 3)." or "no fit, a discharge capacity or its reference value is not greater than zero."
- Without times: "loss per cycle only, the end of the discharge is missing in the data."
- `…_fade.csv`: measurement, model, per cycle or day, cycles, n, loss [%], standard error [%], R², intercept, slope, fitted quantity.

### Voltage and energy efficiency

Per half cycle Q = |∫I dt|, W = |∫E·I dt| and the charge-averaged voltage W/Q (trapezoidal rule, no smoothing). VE = Ē_discharge/Ē_charge, EE = W_discharge/W_charge = CE·VE (e.g. Yao, Lei, Shi, Ai & Lu, Nat. Energy 2021, 6, 582).

- Only the cell voltage gives an energy. Against a reference electrode you get only the mean potentials and their difference.
- If the charge from a step file deviates by more than 1 % from the capacity table, the half cycle is not used.
- Means are over the counted cycles, without standard deviation (cycles are not replicates).

### Potential against time

Charge curves black, discharge curves red, over true time in h; the axis is broken between non-adjacent cycles (numbers = true time), each cycle is labelled "#n". Automatic selection: first, second and evenly spaced up to the last, at most five.

### Electrolysis

- Q = ∫I dt by the trapezoidal rule, sign as recorded.
- Background only as a measured blank over the same time window: Q_net = Q − Q_blank (charges, not point by point).
- The blank must cover the window and be recorded at the same potential (±5 mV).
- Faradaic yield = z·n·F/|Q| (IUPAC Gold Book "current efficiency"; Bard & Faulkner, Electrochemical Methods, 2nd ed. 2001, ch. 11). F from CODATA 2018.
- With the amount of substrate you also get F/mol.
- Residual currents are never estimated; the uncertainty comes only from the one you enter for the amount.
- The potential is taken from the file if it is constant there, otherwise from you.

## EPR tab (CW EPR)

### Reading files

- Bruker BES3T (.dsc + .DTA, e.g. Magnettech ESR5000/ESRStudio, Elexsys); 2D files give one spectrum per row.
- Two-column text (Magnettech MS400 export). If it states no field unit ("[mT]" or "[G]" in the header), one is assumed: field values above 1500 count as G. You can change it (needed e.g. for W-band data in mT).
- Microwave frequency from the file name: `9p40GHz`, numbers with at least three decimals (`…-9p412345-…`) and free-standing numbers from 8 upwards (`-9p40`). Amounts such as `1p5mM` or `1p0eq` are not a frequency; a note names them.

### Dark spectrum and processing

Light − k·dark, interpolated onto the same field grid; a warning appears if frequency, modulation or power differ. Then: baseline, hidden ranges (e.g. the sharp radical signal), moving average.

- **Polynomial:** order 0–5, from the edges of the sweep or chosen signal-free ranges.
- **Smooth:** Whittaker smoother (least squares with a penalty on the second differences) with one robust reweighting step. Features narrower than the width stay as signal; the noise stays that of the single run. One-sided lines lose some height: at one twelfth of the width, Gaussian up to about 4 %, Lorentzian up to about 10 %. The methods text states method, width and reference.
- **Spline:** natural cubic spline through the means of the signal-free ranges (at least two, keep them short), like set points in instrument software.
- A dark spectrum doubles the noise power (factor √2 in the noise) and removes whatever signal it contains.

### Simulations

- EasySpin simulations (B in mT, intensity) are scaled by least squares or by hand and drawn dashed. From a parameter file D and |E| are converted to cm⁻¹.
- Several simulations of one run are scaled together linearly; fractions from the double integral. When stacked, a simulation lies on its run; drawn below, the distance is a multiple of the stack gap.
- Own S = ½ simulation (solution, first order): g, groups of equivalent nuclei (e.g. `2 14N 0.65; 4 1H 0.32`, a in mT; isotopes from ¹H to ²⁰⁹Bi, e.g. ¹¹B, ⁷Li, ²³Na, ²⁷Al, or `I=3/2`), ΔB_pp and Lorentzian fraction.
- Fit: Levenberg–Marquardt after a coarse grid search, amplitude linear. A joint fit (one linear amplitude per species) starts from the current values without a coarse search. No uncertainties.
- Couplings in MHz = a [mT] · (µ_B/h) · g with the fitted g (EasySpin uses g_e; the difference is g/g_e).
- Pseudo-Voigt: sum of a Gaussian and a Lorentzian derivative of equal ΔB_pp, no convolution. The Lorentzian fraction is not comparable with EasySpin widths.
- Hyperfine patterns to first order only (for large couplings, e.g. ⁵¹V, ⁵⁵Mn, Cu, g and a shift), no weighting of isotopologues.
- A g fitted before the field calibration or reference frequency was changed is reported again only after a new fit.
- If the run of a fit is removed, its numbers stay stored but leave table, caption and methods text.

### Field calibration

ΔB = B(g_fit) − B(g_lit) is subtracted from all other runs; their fits give calibrated g-factors. The calibration still applies if its run has been removed.

### Intensity, decays, Arrhenius

- Double integral or peak-to-peak in the field window, after dark spectrum and baseline; optionally × T (Curie) and normalized. Time counts from the earliest spectrum in the tab.
- Isothermal: I(t) = I₀·exp(−k·t), least squares on the intensities, 95 % interval of k with the t quantile.
- A series consists of the runs whose temperature from the file agrees after rounding to 1 K; fitting starts at three spectra. **Fit up to loss** 15 % fits until the intensity is 15 % below the first point.
- Arrhenius: ln k against 1000/T, unweighted straight line, one point per temperature. A 95 % interval exists only from three temperatures; the bars at the points are the intervals of k.
- Peak-to-peak underestimates k once the signal disappears in the noise; use the double integral or **Fit up to loss** then.
- The caption of these views says what is plotted (quantity, field window, normalization, temperatures) and gives only values of fits shown.

### Thermal decay at constant heating rate

Port of the group's MATLAB script. Intensity as peak-to-peak, double integral or Gaussian + line fitted to a feature (e.g. the X feature at 487 mT), × T, field scaled to a reference frequency (e.g. 9.3 GHz), temperature correction (e.g. −1.5 K). Then E_a and A from I(T) = exp(−A·∫exp(−E_a/RT)/β dT), with β from the mean temperature and time steps.

Objective: least squares (default, reliable 95 % interval with t quantile) or "as script" (√|r|, only for comparison with old numbers; sensitive to the optimizer, its interval strongly underestimates the uncertainty). E_a and ln A are almost fully correlated.

### Spin counting

References are the runs with a known concentration. Their double integral against c gives a least-squares line with intercept from three different concentrations, with one or two a line through the origin. Double integral only, without I·T. No uncertainties and no corrections; all spectra need the same modulation, power, temperature and filling height, and must be unsaturated.

### Spin density and hyperfine from a calculation

- Gaussian 16, open shell: Mulliken spin populations and Fermi contact couplings are in every output, dipole couplings with `Prop=EPR`.
- From a Molden file spin density and SOMO are computed; a cube is shown as it is. Files with other atoms or coordinates (± 0.02 Å) and outputs of other programs are refused.
- ORCA (`.out`): 4.0–4.2, 5.0 and 6.0 checked against real outputs. 6.1 is read with the 6.0 layout (unchanged according to the ORCA 6.1 documentation), not yet checked against a real output; both pages show a note, so compare the values. Other versions and mismatched nucleus lines or table headings are refused with a message.
- Spin populations come from the last block "MULLIKEN ATOMIC CHARGES AND SPIN POPULATIONS"; couplings from the hyperfine block (only with `%eprnmr`, one line per element). Without it only spin densities are read; the **Hyperfine** page names the missing input.
- Isotropic coupling = A(FC) (as in the Gaussian output), G from MHz with g_e. Dipole principal values from A(SD) only for nuclei without `aorb` (with `aorb`, A(SD) is given in the axes of the total tensor). With several jobs, the level of theory is that of the job with the hyperfine block. Nuclei without output stay empty.
- Molden files: `orca_2mkl name -molden`; cube files: `orca_plot`.
- Spin population per atom in percent of the sum over all atoms, with sign (together 100%). The figure shows values from the threshold on, in whole percent.
- Assigned nuclei of a group are averaged with their signs ("avg."); for nuclei on one common atom (methyl) the arrow points to that atom. The figure gives absolute values, signed with **Signs**. Experimental values carry no sign. A number of nuclei different from the simulation is pointed out.
- Unassigned nuclei appear individually, from **From coupling** on and only for the elements under **Nuclei** (empty: those of the simulation, without one all except C and O). The CSV always contains MHz, G and the dipole values.

### EasySpin script

Start script for `garlic` (isotropic solution spectrum, `.m`): nuclei, numbers and couplings in MHz of the assigned groups (without assignment those shown individually in the figure), g from the S = ½ fit, frequency and field range from its run.

Without a valid fit `Sys.g` stays a commented placeholder, no value is guessed; likewise frequency and range without a measurement. `Sys.lwpp` is always yours to set. Anisotropic tensors are not written. The file name contains only letters, digits and underscores (e.g. `S3_1_EPR_easyspin.m`).

### Export and caption

- Each run as two-column text in full resolution after dark spectrum, baseline and smoothing, without normalization or hidden ranges, with `%` header lines on frequency, temperature and processing.
- `…_intensity.csv`: column `role` (reference, sample, measurement), x and y with units, calibration line and decay/Arrhenius fits as rows with parameter, value and interval.
- Export and SI contain both figures of the calculation; the caption names isovalue and level of theory.
- **Couplings in:** MHz with the fitted g, mT or G as splitting; G also applies to the methods text.
- **Acquisition parameters** ("Experimental conditions: …") gives only what all shown runs contain with equal values (Bruker BES3T; text files do not contain these details).

## X-Ray tab

### Reading the CIF

Elucida reads the CIF itself: cell, coordinates, U_iso/U_ij, occupancy, PART, symmetry operations, and `_geom_bond`, `_geom_angle` and `_geom_torsion`.

### ORTEP figure

- Mercury style: shaded displacement ellipsoids, default 50 % probability, projected exactly, with the principal ellipses.
- Black bonds, bold labels, H atoms as small shaded spheres.
- The flat Olex2 style also applies in PDF, SVG, PNG and Word.
- Atom colours are selectable per element; the default is the Olex2 colours.
- The start view overlaps as few atoms as possible.

### Standard uncertainties

Standard uncertainties come from the CIF only. Values calculated from coordinates, for example torsion angles without `_geom_torsion`, get none.

### Tables and caption

- Numbers are exactly as in the CIF, the space group in italics with subscripts, diff. peak/hole with a true minus sign.
- In the parameter table, atoms of the same name sit side by side. Export also writes CSV and Excel.
- Example caption: “… Displacement ellipsoids are drawn at the 50 % probability level; co-crystallised THF omitted, Dipp groups shown as wireframe without hydrogen atoms for clarity. …”

### Comparison with calculation

- **Assignment:** same formula, same connectivity of the heavy atoms, same number of H on every heavy atom. If something does not match, the hint names it and nothing is assigned.
- **Ambiguity:** among equivalent assignments (symmetry), the one with the smallest heavy-atom RMSD after superposition is used. If equally good assignments give different values, the hint names the parameters.
- **Column:** the header is the level of theory, “calc.” for a bare xyz. Bond lengths have 3, angles 1 decimal, no s.u. Δ is calc. − X-ray.
- **Excel, CSV, Word:** the same values. Word adds a note on the geometry (gas phase or solvated, as stated by the calculation) and the RMSD.
- With a calculation, the values are always given in the table, not in the caption.

### Packing

- The unit cell is shown with whole molecules: either those whose centroid lies in the cell or those with at least one atom in it.
- Cell edges and the axes *a*, *b*, *c* are drawn; the axis pointing at the viewer stays unlabelled. Ellipsoid style, colours and background as in the molecule figure. Rotating with the mouse switches to “Freely rotated”.
- **Contacts:** per molecule pair, the shortest distance below the sum of the van der Waals radii (Bondi 1964) plus the tolerance. Elements without a Bondi radius are not suggested.
- **Rings:** centroid distances of planar 5- to 7-membered rings (Cg···Cg up to the given value, with slip). Interplanar distances only for parallel rings (within “Parallel up to”), otherwise the angle.
- The caption names view, rule and distances; more than eight distances go into a table.
- In the SI and in the export (`…_packing`), the packing figure follows the molecule figure. Its card in the **Export** tab is not selected at first.

### Powder pattern

- Reflection positions from the cell. Intensities |F|²·Lp of every single reflection, so the multiplicity is included.
- F from all atoms of the unit cell: symmetry operations of the CIF, occupancies of disordered parts, isotropic or anisotropic displacement parameters.
- Atomic scattering factors from the International Tables Vol. C (Cromer–Mann coefficients), no anomalous dispersion.
- Lorentz-polarization factor for Bragg–Brentano without monochromator.
- Radiation Cu (default), Mo, Co, Fe, Cr or Ag Kα; Kα2 at half intensity can be switched on or off.
- Pseudo-Voigt profile with the entered FWHM (° 2θ) and Lorentz fraction η. Range “auto” is the range of the measurement.
- The pattern is scaled to its strongest maximum. The measurement stays unchanged.
- The temperature of the structure determination is named. Cell expansion and preferred orientation are not corrected.
- The figure shows reflection ticks (Kα1). SI: figure, caption and a methods sentence with the source of the scattering factors, after the packing figure. Export: `…_pxrd` with a CSV of the reflections and of the calculated pattern.

### HOMA

- HOMA = 1 − (1/*n*) Σ α (*R*opt − *R*i)², bond lengths from the atomic coordinates.
- *R*opt and α per bond type from Krygowski (J. Chem. Inf. Comput. Sci. 1993; CC, CN, CO, CP, CS, NN, NO) or HOMAc (Arpa, Stafström, Durbeej, J. Org. Chem. 2025; CC, CN, NN, CO only).
- For rings with a single bond type the table also gives EN and GEO (HOMA = 1 − EN − GEO, Krygowski & Cyrański 1996).
- A ring with a bond type without literature parameters (e.g. C–B, C–Si, metal) gets no value but a note which bond is missing.
- No s.u. is given for HOMA.
- The SI card adds the table with formula and citations; it is not selected at first. The export contains `…_HOMA.csv` regardless of this choice.

## DFT tab

### Files and measuring

- Files written by a PowerShell redirect (UTF-16) are recognized.
- Measured values come from the geometry: distances with 3, angles with 1 decimal.
- In the ball-and-stick styles, atom radius and bond thickness are relative to the default. Counting from 0 (ORCA) can be shown.

### Numbering from a template

Heavy atoms are matched by connectivity, symmetric molecules by the smallest deviation after superposition. H atoms follow their neighbour atom. `Save xyz …` leaves the lines unchanged and only reorders them.

### Charges

ORCA: Mulliken and Löwdin. Gaussian: Mulliken. The last block (final geometry) is read, one column per scheme present, in the numbering of the tab. The table shows three decimals, `…_charges.csv` all printed digits. Hirshfeld is missing because there is no checked output.

### SI text

- Content: name, figure, charge, multiplicity, point group, Cartesian coordinates, E_el, H, G (ZPE column optional).
- Optionally the input line (per structure or once as “Computational details”), the convergence table of the last cycle and the frequency result.
- All values exactly as in the output.
- Warnings are given for aborted runs, non-converged optimizations and imaginary frequencies.
- With CPCM only the dielectric contribution is given; a solvation energy needs the gas-phase calculation.

### Energy table

- Per calculation N_imag, E_el, nuclear repulsion E_nuc, H, G, thermal correction H_corr and entropy correction −TS in Hartree, plus the program with its version.
- ORCA prints no H correction, Gaussian no −TS in Hartree; a dash then appears.
- The table goes into the Word SI at full width and into the export as `…_energies.csv`.
- The xyz file `…_structures.xyz` holds name and E_el in the comment line. The data package contains it as `DFT/structures.xyz`.
- Existing input files go into the data package.

### Orbital surfaces

The thresholds follow IboView: share of density (the surface encloses this fraction of |ψ|², default 80%) or a fixed isovalue ±ψ in a.u. (default 0.01, typically 0.02–0.05). Decimals and step as in IboView.

### Orbital overview and active space

- Every orbital has the view, size, surface and colour of the single view. α and β are kept apart.
- The SI caption gives the range, the isovalue or density fraction and, if the output is loaded, the method.
- In the SI, the number of columns follows the text width and text is never scaled down. A figure that does not fit on one page is split between two rows (“Figure S1 (continued)”). Columns and width set in the tab apply to the image export only.
- The export holds the orbitals as embedded images.
- Active space: with state-averaged CASSCF, orbitals and occupations belong to the averaged density. The caption names the calculated states only if the output lists them completely.

### Energy profile

- G with a single point: G = E(SP) + (G − E_el).
- ΔG, ΔH, ΔE in kcal mol⁻¹, optionally kJ mol⁻¹ or eV (converted for figure, axis and caption), one decimal. Levels with dashed connectors.
- Caption: “… calculated at the <single point>//<geometry> level of theory”.
- **Multireference** (ORCA 6 CASSCF, NEVPT2, SORCI, as single point or as the calculation itself): the default is the highest level of theory in the file, NEVPT2 before CASSCF, root 0. Only the total electronic energy of that state is used.
- G and H add the thermal correction of the level's own frequency calculation. Without one, the level shows its electronic energy, with a note and a sentence in the caption. The caption names method and root.
- **IRC** (ORCA): x is the reaction coordinate in Å (sum of the Cartesian displacements, not mass-weighted; TS = 0) or a bond length. Several IRCs stand in a row, barriers refer to the transition state.
- A profile saved earlier in the DFT tab of a compound stays in the project file; it can be edited only in a reaction path.
- Atoms and charge must be equal along the whole path. If the number of particles changes, the caption states the standard state.

### Composite energies

- Each file is assigned by geometry, solvent and method.
- Checked are atoms, geometry, charge, multiplicity, the same method per term and solvent counted twice.

### NICS

- NICS and NICSzz (along the ring-plane normal) per point, average above and below.
- The caption describes the scan from the ghost-atom coordinates: parallel to the molecular plane at a height, along the plane normal (height range), or neutrally “along the scan path”.
- 3D grid: from 200 Bq per file, also spread over partial calculations such as `…_3D_NICS_0001.log` to `…_0016.log`. If one is missing or the geometries differ, the grid is refused and the number of points is given.
- With a scan and a grid loaded, the choice in the view sets the preview only; export and SI contain both. The grid is also exported as a cube file (NICS in ppm).

### ACID

- Only the layout that AICD 3.0.4 writes with a smoothed surface is read (mesh of `smooth_triangle`, arrows as cylinder and cone). Other files are refused.
- `Isoober.inc` holds surface, arrows, magnetic field and command line, `Molekuel.inc` the atoms.
- With `IOp(10/93=2)` the caption says “considering only the selected orbitals”.
- The isovalue is taken from the command line in the file, only if the magnetic field direction there matches the field arrow. Otherwise the caption leaves it out.
- Arrows are scaled about their start. Arrow density only thins them out; nothing is recomputed.
- Magnetic field B appears at the bottom left as an arrow or a circle with a dot (towards the viewer) or a cross (away from the viewer).
- Cube variant: default isovalue 0.045, yellow surface. A cube with negative values (orbital, spin density) is refused. With AICD files loaded, those are shown.
- Export and SI contain the figure with isovalue, level of theory and the references of the ACID method.

### NBO

- The CML file is copied into the compound.
- The figure shows natural charges at the atoms and total NRT bond orders at the bonds; bonds to H only with “Label H”.
- The NBO list omits CR and RY. E(2) is sorted largest first. NRT shows weights with the changes against RS 1 and bond orders from the threshold.
- Wiberg: bonds from the threshold and totals by atom; the CSV holds the full matrix.
- Neither NRT bond orders nor the NBO Wiberg indices are the IAO Wiberg bond orders that the orbital view computes from a Molden file.
- Open shell: NPA gets the column “Spin density (NPA)”, with sign in the figure. NBO list and E(2) exist per spin only; “Total” lists α and β one below the other. According to the app's own note, these two are checked only against the layout of NBO 6 (Gaussian): compare the values with your output.
- Not read: other NBO versions, Gaussian and GENNBO outputs, NRT of open-shell runs, multiplicity 3 and higher.
- “Reset display” also resets the NBO display; files, thresholds of the tables and the spin of the Wiberg table stay.

### Multireference

- Energies, configuration weights and occupations are as printed.
- SORCI: the final DDCI3 step is shown. Energies include ORCA's corrections; CI energy and correction are listed beside them.
- ΔE_ST is formed between the chosen singlet and triplet of the same block.
- The diradical indicator is y₀ = n(LUNO), only for natural orbitals of one converged singlet state.
- Incomplete or aborted outputs are flagged.
- In the TD-DFT tab, MR spectra are selectable by method and block. SORCI only when the output prints an absorption table for the DDCI3 step; transition energies and oscillator strengths as printed.
