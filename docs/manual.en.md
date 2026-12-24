**English** | [Deutsch](manual.de.md) · [Overview](../README.md)

# Elucida manual

## Download and start

Download the file for your system from **Releases** (right-hand side of the repository page) and unzip it.

| System | File | Start |
|---|---|---|
| Windows | `Elucida-windows-x64.zip` | `Elucida\Elucida.exe` |
| macOS (Apple Silicon) | `Elucida-macos-arm64.zip` | `Elucida.app` |
| macOS (Intel, macOS 14 or newer) | `Elucida-macos-x64.zip` | `Elucida.app` |
| Linux (AppImage) | `Elucida-linux-x64.AppImage` | make executable, then double-click |
| Linux (folder) | `Elucida-linux-x64.tar.gz` | `Elucida/Elucida` |

The app is not code-signed, so the operating system will warn you on first launch:

- **Windows (SmartScreen):** "More info" → "Run anyway".
- **macOS (Gatekeeper):** drag `Elucida.app` to Applications and double-click it once (it gets blocked).
  Then System Settings → Privacy & Security → at the bottom "Open Anyway" → confirm with password/Touch ID.
  Since macOS 15 the old "right-click → Open" route no longer works. Alternatively in Terminal:
  `xattr -dr com.apple.quarantine /Applications/Elucida.app`. Not sure which Mac you have? Apple menu → About This Mac: "Chip Apple M…" = Apple Silicon,
  "Processor Intel…" = Intel. The Intel version needs macOS 14 (Sonoma) or newer.

**Updates:** on startup the app checks once a day whether a newer version is on GitHub and offers to
open the release page (Help → "Check for updates…"; can be switched off in the Help menu). **Update** downloads the new
version, verifies it and replaces the app after **Restart**; the previous one is removed after a minute.
If the new one does not start, the previous one is restored. If updating is not possible (e.g. no write permission), the message gives the reason: then download the new file and replace the old
app. Compounds, projects and settings are kept.

**Linux AppImage:** `chmod +x Elucida-linux-x64.AppImage` (or file properties → "Allow executing"),
then start it. It needs `fusermount` (package `fuse3`, preinstalled on most current distributions);
without it, start with `./Elucida-linux-x64.AppImage --appimage-extract-and-run`. Requires a
distribution at least as new as Ubuntu 22.04 (glibc 2.35), as does the tar.gz.

On Windows, always keep the whole `Elucida` folder together. The `.exe` does not work without the `_internal` folder next to it.

*Elucida was called **Spectravolt** before (and **UVVisTool** before that, when it only evaluated UV-Vis dilution
series). Compounds, settings and downloaded data are taken over automatically. Versions before 1.0 (numbered up to
2.7.1) do not offer 1.0 as an update: download it once by hand.*

## Quick start: from an empty compound to the SI

Elucida has two levels: a **compound** is a folder with all data of one compound, a **project** groups the compounds of
a paper (complete SI, dataset; see the next quick start). Every compound belongs to a project: it lives in the
project folder.

1. **Create a compound:** **New → New compound** on the welcome page (or **File → New compound…**) first asks for the project
   (a recent one, another one or a new one), then for the name; inside a project **New compound** on its page. All
   files you load are copied into it; it is saved automatically.
2. **Set the compound:** the **Compound** tab on the far left (a new compound opens there): the number it carries in
   the SI (e.g. 3a) and the structure – draw it on the right or load a ChemDraw file (CDXML) with **Choose…**. Formula
   and molar mass are taken from it, and everything applies at once (no OK). All tabs and the SI follow this compound;
   number and formula are shown on the tab. Prefer drawing in ChemDraw? Menu **…** above the drawing → **Edit in
   ChemDraw** opens the empty file that every compound already has – save, and Elucida takes over the structure with
   formula and molar mass by itself (the same for the reaction scheme in the synthesis tab).
3. **Load data:** simply drag files into the window – Elucida puts them into the right tab: CIF → **X-Ray**, SVG from
   MestReNova → **NMR**, xyz/ORCA/Gaussian/Molden/cube → **DFT**, MS report (.docx) or Bruker .d → **HRMS**, OPUS file →
   **IR + EA**, UV-Vis measurement data (CSV, DSW/BSW) → **UV-Vis (ε)**. For CV, SEC, EPR, TD-DFT and fluorescence use
   **Add files…** in the tab. An empty tab shows what it needs and where it comes from.
4. **Evaluate:** the figure is in the middle with the topics below it; the chosen topic opens as a card on the right.
   Labels, structures and insets can be dragged with the mouse. **Ctrl+Z** / **⌘Z** undoes everything.
5. **Export:** **Export** at the top right (**Ctrl+E**) saves the figure shown or everything in the tab as SVG,
   PowerPoint, PDF, PNG, CSV, Excel or Word. In the tab **Export** you choose what goes into the SI. **Edit → Copy Figure
   (SVG)** (**Ctrl+Shift+C** / **⌘⇧C**) puts the figure shown on the clipboard, e.g. for PowerPoint.
6. **Create the SI:** **File → Export SI section (Word) …** collects everything that is ready in one Word file: synthesis,
   characterization paragraph (m.p., NMR, IR, HR-MS, UV-Vis, elemental analysis), figures two per page, crystal data
   and DFT coordinates. Afterwards the program lists what is still missing.

## Quick start: a project with several compounds

1. **Create a project:** **New → New project** on the welcome page (or **File → New project…**) and choose a
   folder – empty, or one that already contains compounds (they are added automatically).
2. **Fill in the details:** page **Details** (next to Compounds and Computational chemistry; each field applies when you leave it) – title of the paper (title page of the SI; italics with `<i>…</i>`), authors,
   affiliation, DOI of the dataset, related publication, descriptions, license. They end up in `README.txt` of the
   dataset and on the title page.
3. **Add compounds:** **New compound** creates a subfolder (name = compound, e.g. `3b`); click a
   compound to open it and work as in the quick start above. The path at the top in the toolbar,
   **Overview › <project> › <compound> ▾**, leads back to the project or the overview and switches directly to another
   compound of the project (also File → Back to project, Ctrl+Shift+P; File → Back to overview, Ctrl+Shift+H).
   **New group …** organizes the compounds (e.g. precursors, salts, NHOs; right-click a compound → Group, or drag it
   into a group); in the complete SI the groups become sub-chapters of synthesis and NMR (2.1, 2.2 …).
   Drag the rows or use **Sort by name** to change the order – it is the order in the SI and in the dataset. The
   search field at the top of the welcome page finds compounds in all your projects (name/number, lab code such as
   AB-1-234, formula, note); Ctrl+F jumps there. Each compound shows a **checklist**: ¹H, ¹³C, 2D NMR, HRMS, IR and
   m.p. are required; for compounds marked **known from the literature** in the Compound tab (with the reference)
   only ¹H and ¹³C. **Oil** next to the melting point gives "m.p. <25 °C".
4. **SI texts:** **SI texts …** – "Materials and Methods" (or insert the setup texts stored in the tabs) and an
   optional introduction for each chapter.
5. **Complete SI:** in the tab **Export** of the project page, the card **Complete SI (Word)** sets template (group,
   Wiley, ACS, RSC, Nature), chapters and compounds; **Complete SI (Word)** at the top (blue) or **Write Word file** in
   the card puts the file into `SI/` of the project. Which figures of a compound go in is set by the column **SI** in its
   tab **Export**.
6. **Dataset:** card **Datasets (Zip)** in the same tab (compounds, data kinds, lab codes, target folder) – **Write
   datasets** or **Data packages (zip)** at the top: one zip per compound, `CompChem.zip`, `README.txt` and license text in
   `datapack/`, ready for the upload (e.g. TUDOdata).

To try it: **Help → Open example project** creates a project with two invented compounds: a precursor with the usual characterization and its product with matching data for all tabs. The first time per program version it is created (progress at the bottom right), afterwards it opens at once; it is a fresh copy every time, and changes made in it are discarded when it is opened again (the status bar says so).

## Guides

Step by step through one workflow, with pictures:

- [Synthesis and characterization to the SI](anleitungen/synthese-bis-si.en.md) – scheme, procedure, NMR, IR,
  HRMS, elemental analysis, SI section
- [UV-Vis: ε from a dilution series](anleitungen/uvvis-epsilon.en.md)
- [Electrochemistry: CV, SEC and H-cell](anleitungen/elektrochemie.en.md)
- [EPR: spectra, simulation and fit](anleitungen/epr.en.md)
- [Crystal structure and DFT](anleitungen/struktur-dft.en.md)

To try it without your own data: **Help → Open example compound** creates a compound with artificial data for all tabs.
**Help → Guide for this tab** (F1) opens the matching section below.

All settings of the individual tabs are described further down for reference.

## Compounds, projects, export

Everything happens in the **compound folder** (the folder button in the toolbar opens it in Finder, Explorer or the file
manager of your Linux desktop):

1. **File → New compound…** – choose the project, then the name; the compound becomes a subfolder of the project.
   For a single evaluation without a project: **New → Quick evaluation** on the start screen (internal project "Quick
   evaluations", exports ask for the target folder; move it later).
2. Load measurements, structures, photos and TD-DFT files from anywhere – they are **copied into the
   compound** (`data/<technique>/`, `structures/`; ChemDraw exports with the same name as a CDXML come along).
   Files that are already inside the compound are not copied again.
3. Work as usual – the compound is **saved automatically**. A backup (`.elucida/project.elucida.bak`) is made
   each time it is opened. Folders from older versions (`project.uvvis`) open as before and are saved as
   `project.elucida` from then on (the file name keeps "project" for compatibility).
4. **Export** (tab **Export** or **Ctrl+E** in the tab) writes directly into the compound folder (existing files are overwritten):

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

File names start with the name of the compound (**Compound** tab; without one, the folder name). Folders appear only when
something goes into them. Folders from versions before 2.1 (`data/`, `images/`, `exports/`) open as before; their
files stay where they are, new files and exports use the new layout.

The program starts with the welcome page. Open compounds and projects via **File → Open**, **Recently opened**
or by dragging the folder onto the window. **File → Save compound copy** writes a complete copy (e.g.
an intermediate state). **Edit → Undo / Redo** (⌘Z / ⌘⇧Z, Ctrl+Z / Ctrl+Y) covers all tabs.

**Nothing switches by itself:** the view changes only on a click that names its target. Files you drag into the window go
to their tab (CIF → X-Ray, measurement data → UV-Vis (ε), or into the UV-Vis kinetics tab when dropped there), but you
stay in the open tab: a notice at the bottom right names the target tab with **Show**, and the tab button carries a blue dot
until you open it. On the fluorescence tab you choose absorption or emission in the Data card. When a card
changes a page that is not open (e.g. NICS figure, lifetime, hyperfine), the card names the tab and the tab
gets a dot until you view it. In the tabs of a compound, defaults, presets, undo, language and theme keep the open tab
and the scroll position (not yet inside a comparison). **Ctrl+F** in a compound shows the filter of its project.

**Start screen:** on the left are the filters (All compounds, Recent, Incomplete, Sample left) and your projects with their progress;
on the right the compounds as a **Gallery** or **List**. The gallery says which required parts are missing; the list and the project
page show them as a table. Tabs that hold data are bright, empty ones dimmed.

**File → Export data package (zip)** writes the raw data of the compound for a data repository (e.g. TUDOdata), laid
out like published datasets: `3b.zip` with `3b/NMR/1H/10/` (complete TopSpin experiments), `NMR/HSQC + HMBC/12/`,
`IR/`, `MS/` (report, Bruker .d), `UV-Vis/`, `Fluorescence/`, `CV/<solvent>/`, `SEC/`, `EPR/`; DFT and Elucida's own
figures/SI optional. X-ray (CCDC) and synthesis are not included. Every file can be deselected; the choice is
remembered per compound. **Lab codes** such as `AB-1-234` are found automatically and replaced – in file and folder
names by the compound (`3b`), in the contents by „Compound 3b“ (both editable) – and **dates and times are deleted**:
in all text files (CSV, Gamry DTA, EPR, TopSpin parameters, title and audit trail), in the MS report (text, file
author and dates, labels in its spectra) and in OPUS files (same length). The measured values (FID, ser, spectra) stay
byte-identical. PDF, MNova and Bruker .d cannot be edited; if a code remains in one of them, the log names it.

Every export from the TD-DFT, UV-Vis Kinetics, Fluorescence, CV, SEC and EPR tabs also writes `…_data.csv` with exactly the
plotted curves (one x/y column pair per curve, values without stacking offset) – for Origin, Excel or MATLAB.

### Tables: files, Excel and Copy

Every result table on a right-hand page (results, summaries, checks) is also a file and can be copied.
**For Excel open `<compound>_<Tab>_tables.xlsx`; CSV files are for Origin/Python** (in Excel via **Data > From
Text/CSV**: a German Excel opens a comma CSV by double-click as one column – no CSV form is right everywhere).


- **CSV** (`tables/<compound>_<tab>_<table>.csv`, e.g. `S3_H-Cell_summary.csv`): one form for all tabs – comma as
  separator, dot as decimal point, UTF-8 with BOM (Excel and Origin open it directly), English headers as
  `name [unit]` (units as `M^-1 cm^-1`, sub- and superscripts as `_` and `^`, Greek letters and Å/° kept), a plain minus,
  **full raw values** (rounding only on screen, in the figure and in Word).
- **Excel** (`tables/<compound>_<tab>_tables.xlsx`): one sheet per table with **exactly the numbers on screen**, as
  numbers with the matching number format (not as text). The UV-Vis (ε) `<series>_UV-Vis_report.xlsx` stays as it is (its spectra are
  already in the "Spectra" sheet);
  X-Ray writes its tables into its own `…_tables.xlsx`. The **curve data** of every tab (`…_data.csv`, decay
  `…_decay.csv`, HRMS `…_sticks.csv`, PXRD `…_pxrd_calculated.csv`, NICS scan) is also a **"data"** sheet in the same
  workbook: the same columns and headers as the CSV, full raw values as numbers. A tab with curves but no result table
  gets the workbook with this sheet only.
- **Copy** (button on the card, or right-click / Ctrl+C in the table): Word gets a formatted three-line table (with a
  typographic minus), Excel the same cells as numbers with a decimal point – in one step, the target decides.
- **Files that an export no longer writes** (e.g. `…_results.csv` after switching the kinetics tab to titration) are
  moved to the **Trash** after a complete export of the tab and named in the export message. Only files that this
  compound's exports wrote themselves (list in `.elucida/exports.json`) are affected; files from older versions, files you
  added yourself, single tiles of the Export tab, quick evaluations and failed or incomplete exports never delete anything.
- The **export message** counts the files per folder (`SI/ 1 · figures/ 3 · tables/ 4`) and offers **Open tables/**.
  In the **Export** tab, **Tables** writes the tables of the tabs with a selected card.

### Projects

<p align="center"><img src="screenshots/project_dark_en.png" alt="Project page with the compounds and their checklists" width="800"></p>

**File → New project** turns a folder into a project: the parent folder for all compounds of a paper. The compounds
stay ordinary compound folders in its subfolders (each can still be opened on its own); `publication.elucida` keeps
their order, the details for the dataset and the SI texts. The project page lists the compounds with a checklist
(drag rows to reorder, **Sort by name**, right-click: move, copy, remove), **New compound** creates a subfolder, **Add compound** moves or copies one from
elsewhere into the project.

- **Move or duplicate:** right-click on a compound (project page or overview) or the menu of the compound in the path
  at the top → **Move to another project …** moves the folder; **Copy to another project …** makes an independent copy,
  e.g. when the same compound appears in two papers. Compounds from older versions without a project are offered for
  assignment when they are opened (path: "⚠ no project").
- **Search:** the field at the top of the welcome page searches all compounds of all known projects by name/number,
  lab code (e.g. AB-1-234, also from file names and procedures), formula, note, reference or project; on the project page
  the same field filters the compounds; Ctrl+F jumps there.
- **Move to trash …** (right-click in the overview) removes a compound or a whole project after a question with the
  number of files and the size; it can be restored from the trash.

<p align="center"><img src="screenshots/paths_dark_en.png" alt="Reaction path of the example project: calculation data and energy profile" width="80%"></p>

- **Computational Chemistry (reaction paths):** a tab of the project for energy profiles and IRCs across several
  compounds, without touching them: calculations are copied in. Profiles are to scale by default; a schematic display has
  to be chosen explicitly and is then stated in figure and SI. Energies are never edited. See [Reaction path](#reaction-path).
- **Data packages (zip):** the whole dataset as on TUDOdata – one zip per compound (as above), the DFT calculations of
  all compounds in `CompChem.zip`, `README.txt` (title, authors, DOI, citation, related publication, descriptions,
  license; generated from **Details**) and the license text (CC BY 4.0 or CC0). Lab codes are assigned to the compound
  whose file names contain them.
- **FID for Publication (ACS):** in the data package dialog, optionally an extra `FID for Publication.zip`: one folder
  per compound (its number), inside one folder per NMR experiment named by its kind (1H, 13C, DEPT135, HSQC …; a second
  one of the same kind gets `_2`) with the complete TopSpin experiment (fid/ser, acquisition and processing
  parameters), the structure as MolFile and `NMR_parameters.txt` (pulse program, solvent, frequency, temperature,
  instrument, probe, TopSpin version from acqus). Only experiments assigned in the NMR tab (**Raw data**) are used;
  they are copied, lab codes and dates are replaced as in the data packages.
- **Data Availability Statement** (page **Details**): repository and DOI/link (without a link, the DOI of the dataset),
  CCDC numbers from the X-Ray entries of the compounds (each number individually, standard CCDC/FIZ sentence), a
  hint on "FID for Publication" once it has been written, and free text. The statement belongs in the manuscript,
  not in the SI; **Copy** puts it on the clipboard. Only parts you filled in appear.
- **Combined SI: labels** (page **Details**): "Figure S1 / Table S1" or "Supplementary Figure 1 / Supplementary Table 1"
  (Nature journals), otherwise as the template. Applies to captions and to references in the text ("see Figure S3"
  becomes "see Supplementary Figure 3"; "Figure 3" of the article stays).
- **Complete SI (Word):** one file with title page and table of contents, chapters as in the group's SI – 1. Materials
  and Methods, 2. Synthetic Procedures and Characterization Data, 3. NMR Spectra, 4. UV-Vis Spectroscopy, 5. EPR
  Spectroscopy, 6. Cyclic Voltammetry, 7. Spectroelectrochemistry, 8. X-Ray Characterization Data, 9. Computational
  Section (empty chapters are left out). Within each chapter the compounds follow the order of the project;
  figures two per page and numbered throughout, crystal data of all structures in common tables. **SI texts** holds
  "Materials and Methods" and an optional introduction per chapter.
- **Templates** for the complete SI: group (as the group's Angewandte SI: "Supplementary Materials for",
  Figure S1:), Wiley ("Supporting Information for", Figure S1.; Angewandte requires the SI to start with a table of
  contents), ACS ("Supporting Information for", Figure S1., pages S1, S2 …; JOC asks for a table of contents with page
  numbers), RSC ("Supplementary Information for", Fig. S1 as in RSC articles), Nature ("Supplementary Information
  for", Supplementary Figure 1 |, numbered separately from the article). Publishers hardly prescribe a layout for the
  SI, so only the title page, labels and page numbers change; chapters, font and page layout stay as in the group's
  SI. The complete SI has page numbers and a table of contents that is already filled in (estimated page numbers;
  Word updates them when opening, ONLYOFFICE via "Update table of contents"). The SI of a single compound keeps the
  group's style.

Elucida saves automatically. If that fails, a message with “Try again” stays at the bottom, and Elucida asks before closing. If the project file was changed outside this window, you choose which version counts. The other one stays as `project.elucida.<time>.bak` in the hidden `.elucida` folder of the compound.

If a file of the compound is open in another program, nothing is moved. For another drive, Elucida copies, checks the copy and puts the original into the recycle bin.

A file of the same name in the target folder goes to the recycle bin. If it is open, the export gets a free name (`…_2`).

Every file you can drop into the window can also be dropped onto the program icon.

**Remove:** every measurement, calculation or figure can be removed at its entry (trash icon or **Remove**), also the structure of the compound and the reaction scheme. The notice at the bottom names what was removed and offers **Undo**; Ctrl+Z also brings back the entry and its file. Until you close the compound the files are kept in `.elucida/removed`, then they go to the trash. A file that another entry still needs stays. If a file is open in another program, Elucida says so and changes nothing. Originals outside the compound folder are never touched.

**Export:** “Export” at the top right (Ctrl+E) saves the evaluation as files. Choose “This figure” or “Everything in this tab” and the formats, then “Save”. “Show in folder” opens the folder with the file. What goes into the Word document of the SI is chosen in the “Export” tab instead (“Add to SI …”).

## Reaction path



A reaction path is one page: the levels as chips at the top, the diagram in the middle, the topics below, the card with the chosen topic on
the right. The diagram follows every change by itself.

1. **Calculations** next to the chips: load outputs (ORCA, Gaussian) or take them from the compounds of the project. The path gets its own
   copies and each calculation becomes a level. An IRC is added here as well.
2. **Click in the figure** what you want to change: level, connector, arrow, label, section or axis; the card shows the matching setting.
   Dragging chips reorders the levels, dragging a level by its line moves it, dragging from the end of a level onto another one connects them.
3. **Export** at the top right: the diagram as SVG, PowerPoint, PDF and PNG, plus the values as CSV and Excel. With SVG you also get a CDXML
   with lines, texts and structures as separate objects; "Whole reaction path" also writes the 3D images and, with CSV, the coordinates (xyz).

**Card of a level:**
- **Label** with subscript and superscript ("H₂O", "TS1‡").
- **Calculation of the level:** a level can be the sum of several calculations (A + B, 2 H₂O). Atoms and charge must be the same along the
  whole path; if the number of particles changes, the caption states the standard state.
- **Conformers:** further conformers of the same species. **Lowest G** (default) uses only the most stable one, **Boltzmann** calculates
  G = −RT ln Σ g exp(−G/RT) over all. The sum is only valid for distinguishable conformers at the same temperature, pressure and method: if
  something does not fit there is no value, and the reason is given below the figure. The degeneracy g is 1 unless you enter it (2 for a pair of
  mirror images). Caption, methods text and the page **Conformers** with all values and populations state the chosen way.
- **Structure:** draw it, take it from a file or from a compound of the project. It belongs to the level and moves with it. If a compound of the
  project matches the calculation, Elucida suggests its structure and says whether only the formula or also the bonds agree (a transition
  state has the formula of its starting material). When you take calculations from a compound, the structure comes along if the calculation is
  exactly this molecule. All structures have the same bond length; their size is set under **Style**. **Add 3D view to level** takes the
  molecule or orbital as rotated on the page **3D**.
- **More:** step, paths, position, width and colour.

**Barriers:** arrows between two levels with a calculated value (ΔG‡, ΔΔG‡, ΔG or the number only). You choose from, to and symbol; the value is
the difference of the unrounded levels and follows every change. **Axes:** range of both axes, ticks and titles; the range applies to the
chosen unit. **⋯:** composite energies, sections, size and **Draw freely**, a canvas with the diagram for arrows, structures and further
images. It then is the figure of the path in export and SI, and its diagram is kept up to date. Paths from earlier versions open with their
canvas and stay unchanged until you change something.

**Tables** (switch at the top right) opens a menu with the pages that have values: composite energies, charges, energy table, calculation for the
SI and conformers.

**SI:** the diagram is always part of the SI of the project, as is the equation of composite energies with all terms. On the page **SI Text** you
choose methods text, energy table of the levels, conformers and coordinates in addition.

## Comparison (project)

<p align="center"><img src="screenshots/comparison_dark_en.png" alt="Open spectra comparison with structures in the curve colour" width="800"></p>

The **Comparison** tab of the project page puts compounds of the project side by side, with any number of named
comparisons. The tab shows them as cards like the reaction paths (preview, name, last change); the card **New
comparison …** creates a CV stack, a spectra comparison, stacked NMR spectra, an H-Cell or UV-Vis kinetics comparison, a table or a composite figure, a right-click on a card removes the entry (exported
files stay). Clicking a card opens the comparison at full window size; the breadcrumb at the top (project name) leads
back, and its last entry also switches between comparisons. It is laid out like a tab: figure or table, the settings in topics, **Export** at the top right. Everything
is saved in `publication.elucida`. **Undo/Redo** (Edit menu, Ctrl+Z) apply to the changes of the open comparison
(compounds, order, settings, cells, quantities, dragged labels), never to the data of the compounds.

**Nothing is evaluated again.** When a compound is saved it writes a small snapshot of its evaluations to
`.elucida/compare.json` (thinned curves, values as text exactly as the tab shows them: λ and ε as integers like the table
of the ε tab, E½ and ΔE_p like the CV results, g with four decimals). The comparison reads only these snapshots and opens
no compound. If a compound changed since its snapshot or has none (e.g. a tab that was not opened in the session, or a
compound from an older version), the list shows it as **outdated** or **missing** and its values stay empty. **Refresh**
opens these compounds briefly one after another, writes the snapshot again and returns to the page.

**Quick comparison** (**New → Quick comparison** on the start screen, or in the menu of the card **New comparison …**) compares
loose files without a project: drop files or folders on the area (or **Add Files**); the kind (CV, H-Cell, UV-Vis, IR, EPR,
SEC, NMR, HRMS, X-Ray, DFT) is read from the file, and each file becomes a quick evaluation in the internal project "Quick
evaluations". What is not recognized is never guessed: it stays in the list **Not Recognized** with a **Reason** (e.g. unknown
format, UV-Vis without concentrations so no ε, H-Cell without its `CHARGE_DISCHARGE/` folder); where two kinds are possible
(a PDF as HRMS report or IR spectrum) you choose the kind, **Clear list** empties the list. Double-click a file to open its
quick evaluation.

- **Composite figure:** several comparisons of the project and finished figures (SVG, PDF, PNG) as panels (a), (b), (c) in one
  figure, e.g. a CV stack above the square-wave voltammogram. **+ Panel** inserts a panel; each has a **Height** and
  **Beside the previous panel** (then also a relative **Width**), order by dragging or arrows. Clicking the figure selects the
  panel, a double-click opens its comparison; changes there appear here automatically. Under "Display": total width, spacing,
  **Font size** (the same for all panels), letters (draggable), **Align axes** and **Shared x axis** (panels above each other with
  the same x quantity and reference show the same range, numbers only at the bottom). The export is vector graphics throughout,
  plus one CSV per panel; the caption is assembled from those of the panels, for a figure from a file you write it yourself.
  A file from outside is copied into the project.
- **CV stack:** one cyclic voltammogram per compound, offset vertically (top of the list = top curve, drag or arrows to
  reorder, **Gap** in multiples of the largest curve height, a little more where a number would not fit between two curves)
  or on top of each other with **Arrangement: Overlaid**. Under "Selected Compound": measurement (default: the first
  visible one, in the cycle of the CV tab), redox couple and label at the peak (forward peak, E_pa, E_pc, E½ or none; the
  number from the results of the CV tab). The structure of the compound stands beside its curve (draggable, by default in
  the curve colour, can be switched off; all structures share one scale, **Size** = width of the widest, "auto" = to match the font). If several curves belong to one compound, its structure appears once, in black. An arrow per curve shows the scan direction, the y axis has no numbers. **Normalized** divides each
  curve by its largest absolute current; the caption says so. **Factor** stretches only the selected curve (figure only;
  the caption states it). **Scale bar** replaces the numbers of the y axis by a line with its current ("5 µA"): one for
  all or, when normalized or with own factors, one per curve in its colour, always with the measured current; the **bar
  length** is free per curve, drag to move. Compounds on a different reference scale than the first one
  are not shown (note below the figure), never converted. The caption is built from the details of the compounds
  (solvent, electrolyte, concentration, scan rate): common ones once, differing ones per compound. **Cycle** picks
  another cycle of the measurement per compound (the snapshot holds the first ten cycles and the evaluated one). Peak
  numbers exist only for the cycle the CV tab evaluated; for another cycle the peak has no number, and a hint says so.
- **Spectra:** UV-Vis as ε (the same measurement and baseline as the TD-DFT tab; without concentration or molar mass no
  curve) or normalized to the maximum, emission normalized as in the fluorescence tab, or both (emission dashed);
  overlaid or stacked, one legend entry per compound. **Structures** shows the structure of each compound, by default
  in the colour of its curve (**Structure in curve colour** off: black), at the highest point of its own curve or, when
  stacked, on the right above its own baseline; draggable, all at one scale (**Size** = width of the widest).
  **Normalization [nm]** (for normalized absorption): the maximum within this range becomes 1, e.g. the band above
  400 nm instead of the UV band; clear the field = auto (maximum of the whole measurement). A compound without a band
  in the range is not shown (note below the figure); the caption states the range. With several ε series, choose the series per compound.
  **IR:** transmittance or absorbance as in the IR tab, wavenumber falling to the right; a compound whose IR tab shows the
  other display is not shown (never converted). **EPR** (normalized, stacked by default): on the field axis only spectra
  with the same microwave frequency as the first one, or scaled to a reference frequency with **Scale to frequency** as
  in the EPR tab (B·ν_ref/ν); **EPR (g)** plots against g = hν/(µ_B·B). Whatever does not fit (other frequency, no
  frequency in the file) is named in a note below the figure and not shown. **SEC: end spectrum (normalized)** and
  **TD-DFT: calculated spectrum (ε)** take the end spectrum of the SEC tab and the calculation of the TD-DFT tab; SEC only
  as absorbance (a raw signal is named in a note and not shown).
- **NMR stack:** 1D spectra of one nucleus on a common ppm axis, from several compounds or from one compound at different
  temperatures or in different solvents (**Another Measurement**).
  - **Which spectra:** data points are required, i.e. an own spectrum from a Bruker FID or a .mnova document with confirmed phase
    and reference in the NMR tab. An MNova image contains no data points and is refused; the reason is given below the figure until you
    choose "Stop listing …" in the menu **+ Compound**.
    The spectra are computed as in the NMR tab from the stored settings, so there is no "Refresh" here.
  - **Figure:** **Nucleus**, **Gap** between the baselines (0 overlays the spectra), the name next to each curve, optionally with
    solvent, frequency and temperature. The ppm range is kept per nucleus (topic **Axes**).
  - **Broken axis:** **Break Axis** (topic **Axes**, x axis) hides the widest stretch without signals; every further click adds
    another break. The limits of the ranges are listed below and can be changed, and a range can be removed. All ranges have the
    same scale; ranges that overlap or touch are merged. Only the ranges shown then count for the scaling. Caption and methods
    text state them, CSV and Excel keep all points.
  - **Scaling:** **Scale to highest signal** gives all spectra the same height, based on the range shown or a range of your own
    (**Signal from [ppm]**). **Ignore solvent signal** excludes the solvent lines; if they are higher, they run out of the figure at
    the top. A spectrum without a signal in this range is not shown. **Factor** additionally stretches a single spectrum. Caption and
    methods text give range and factors; the CSV contains all points unscaled and the factor in the column header.
- **H-Cell:** capacity against cycle of several charge/discharge measurements in one figure, Coulombic efficiency on the
  right axis.
- **UV-Vis kinetics:** absorbance against time of several kinetics series in one figure (**Series** per compound, **Time unit**;
  absolute or relative to the first spectrum [%]). **Show fits** adds the first-order fit of each series (off by default).
- **Several measurements per compound:**, **+ Measurement** adds another row for the selected compound
  (the card below chooses which measurement); the column **Label** names each row in figure, legend and caption (double-click;
  empty = compound name, with the measurement when there are several rows). Only added rows can be removed.
- **Table:** rows = compounds in project order (can be deselected). The step "Table" has three
  cards on the left:
  - **Quantities:** what is compared, as a list with quantity, unit, group header and source. **From the Tabs** adds a
    value the compounds provide themselves (formula, molar mass, melting point, UV-Vis λ_max/ε/solvent, fluorescence
    λ_abs/λ_em/Stokes shift, CV E½/E_pa/E_pc/ΔE_p per redox couple and reference, EPR g, hyperfine couplings, D and
    |E/D|, X-ray: every selected parameter of the X-Ray tab with its standard uncertainty from the CIF – one column per
    atom labels, e.g. "C6–C7 / Å", filled for all compounds with the same labels –, space group and crystal system,
    DFT: input line, E(el), G, HOMO and LUMO, synthesis yield [%], HRMS ion, m/z calculated and found and Δ [ppm] (above
    5 ppm marked), TD-DFT λ, f and E of the strongest transition, kinetics λ, remaining [%] and t½, SEC E½ (apparent) and
    reference, H-Cell Q_theo, discharge capacity of the first and last cycle, retention, mean CE, cycles and duration),
    all exactly as in the tab; name and unit are then fixed. **IR: band** and
    **NMR: shift** need a **Target** and a **Tolerance** (fields below the list; default IR ±15 cm⁻¹, ¹H ±0.5 ppm, other
    nuclei ±2 ppm; for NMR also the nucleus): the cell shows the band or signal from the tab's list closest to the
    target, otherwise it stays empty. If a compound has several structures or calculations, choose one under "Selected Compound" (default: the first). **Own** adds a quantity to type in (e.g. "IR (CN2)" and "cm-1", calculation,
    literature); the header is set in standard notation "quantity / unit". **Group header** puts a second header
    above neighbouring quantities (e.g. "Experimental" / "Computational").
  - **Further Compounds:** rows for compounds that are not in the project (e.g. from the literature); type their
    values into the table.
  - **Cells and Layout:** **Compounds as columns** transposes the table. Edit cells directly in the table on the right
    (double-click); an overwritten value from a tab is shown in orange, **Value of the tab** resets it.

  Export as Word (three-line table as in the SI, names bold), Excel and CSV; **Copy** puts it on the clipboard as rich
  text.

Figures go to `comparisons/figures/` as PDF/SVG/PNG, tables to `comparisons/tables/` as Excel/CSV and to
`comparisons/SI/` as Word in the project folder, file name = name of the comparison. **Combined SI → Include** (off by
default) puts the comparison into the project's combined SI: figures with "Figure Sn", tables with "Table Sn", numbered
on, in the chosen **Chapter** after the compounds (default: CV stack → Cyclic Voltammetry, NMR → NMR Spectra, spectra by content UV-Vis, IR
or EPR, table → own heading at the end as in the tab "Other"; empty = name of the comparison). It draws exactly what the
page shows.

- **Comparison, column "Snapshot":** "Earlier rule" means: the values are still valid, but the current version would evaluate them differently. "Re-evaluate" briefly opens the compounds concerned and renews their snapshots. If raw files are missing, the last snapshot stays.
- **Comparison, name:** The name is also the file name of the exports and unique within the project (upper/lower case does not count).

## Compound

A compound folder usually stands for **one compound** (or one comparison). The **Compound** tab is the first in the tab row
and carries its number (the one used in the SI, otherwise the lab notebook no.) and formula. The page holds the name,
formula, molar mass and the details for the SI, and the drawing. There is no OK and no Cancel: a field applies as
soon as you leave it, the drawing saves itself, and undo takes every change back. Formula and molar mass follow the drawing
(isotopes such as D included) unless you changed them by hand; a cleared field takes the drawn value again. **Choose…**
loads an existing ChemDraw or image file instead. The formula shows subscript digits already in the field. If the drawing
contains more than one molecule and is not a salt, a hint below says so: formula and molar mass then refer to all of them
together. Salts: draw cation and counter-ion as separate parts; common counter-ions may be a label (PF6, SbF6, AsF6, BF4,
ClO4, OTf, NTf2, BArF, BPh4, OAc, OTs, NO3, HSO4, SO4, I3, N3, also "[BArF4]−"), and the charge may be only in the text ("Br−").
A number before the charge sign is the charge only on a monatomic ion (metal with +: "Fe2+"; O/S/Se/Te with −: "O2-"),
otherwise an index ("NH4+", "BF4-", "O2+"); "SO42-" is ambiguous and only reported, "SO4 2-" (space), superscript or
"[SO4]2-" are clear (also in a typed formula). A label Elucida does not know is named, formula and molar mass then stay
empty; if the charges do not sum to zero, a hint asks for the counter-ion. By hand, a salt can be written as "[C10H16N]+
[PF6]-". The sample number can always be entered, also without "Sample left". This is what the ε tab (structure, molar
mass), the fluorescence tab, IR + EA and HRMS always follow: changing the compound also replaces values entered there; a
replaced molar mass is shown as a message and undo restores it. Nothing is entered for this in the UV-Vis tab any more: the
**Compound** card shows formula and molar mass, **Edit …** opens the compound, **Structure in figure** hides the structure
for one series. The name appears in the window title. The melting point entered there starts the characterization paragraph
of the SI section. The molar mass is kept with two decimals everywhere. The **Lab notebook no.** sits next to the number
used in the SI: it is shown in the overview and found by the search, but never appears in the SI, Word or the data package.

**Purity:** the card **Purity** records how the purity of the compound is shown (¹H NMR, ¹³C NMR, qNMR, elemental
analysis, HPLC, GC, plus free text). The characterization paragraph of the SI then ends with "Purity was established by
¹H and ¹³C NMR spectroscopy and elemental analysis." (ACS, Angewandte). Without an entry there is no such sentence. A
suggestion from the data (elemental analysis within 0.4 %, otherwise the nuclei of the NMR line) is only offered with
**Use suggestion**; nothing is entered without that click.

**Edit in ChemDraw:** every compound folder already contains empty ChemDraw files for the structure and the reaction
scheme (`structures/<name>.cdxml`, `…_scheme.cdxml`, document settings ACS 1996). **Edit in ChemDraw** (menu **…** above the
drawing in the Compound tab and the synthesis tab) opens the file in ChemDraw; as soon as you save there, Elucida takes over the structure (formula, molar
mass, pictures) or the scheme by itself.

- **Compound:** Formula and molar mass belong together: a new drawing or formula sets the molar mass. A molar mass you entered yourself stays; if it differs from the formula, a hint below the field says so.

## SI section (Word)

**SI (Word)** in the tab **Export** (or **File → Export SI section (Word) …**) exports right away with the selection
there: parts as chips in the card **SI (Word)** (characterization, NMR spectra, figures, methods, crystal structure,
DFT) and the font – both remembered on this computer –, the figures via the column **SI** of the table; these ticks are
saved with the compound (undo works) and also apply to the complete SI. A compound without its own selection takes the
earlier selection of this computer. Selected parts without data are left out (note at the bottom right). The export collects everything that is ready for the compound into
`SI/<compound>_SI.docx`, in the style of the SI: one characterization paragraph **m.p. …; IR …; HR-MS …;
UV-Vis …; Elemental analysis …** (melting point from the **Compound** tab, UV-Vis line from the **SI line** page of the
UV-Vis (ε) tab: *λ*_max: 350 nm (*ε* = 12000 cm⁻¹ M⁻¹), … with bands as in the figure, ascending, ε as an integer), followed by the crystal-data table, the selected parameters and the captions of the
X-Ray tab and the DFT calculations (two columns). Parts that are still missing are listed after the export. Numbers
and units are joined by non-breaking spaces, so Word never separates "298 nm" or "ε = 8440".

**SI structure** (switch at the top right of the tab **Export**): on the left the list of all chapters and elements, in the
middle the preview of the pages, on the right the settings. **SI (Word)** is at the top right of the toolbar. Without changes the usual
structure is exported.

- **Order:** drag a row or chapter, or move it with Ctrl+arrow, also into another chapter. The check mark leaves out an element or a whole
  chapter; it is the same switch as on the tiles under **Files** and in the tabs.
- **Own text:** **+ Text** inserts a text after the selected row (bold, italic, subscript, superscript, special characters; as a heading if
  you like). **+ Chapter** adds a chapter of your own with a heading.
- **Figure:** width (2–16 cm), figures per page and caption; empty or "Automatic" = from the tab as before.
- **Preview:** a Word page in the chosen font. Order and sizes are right, where exactly a page breaks is up to Word ("Position estimated"). Figures not created yet are empty
  frames without a number. **Complete preview** creates everything once, which takes as long as an export. A click into the preview selects
  the row.
- **new / no longer available:** data added after the first change are placed where they usually go and are marked "new". What no longer exists
  stays as a row and is named by the export until you remove it with the bin in the row.
- **Figure style, SI form, data rules, check:** cards on the right when no row is selected. "Check: n not met" is also shown at the top next to
  the switch; "Show" jumps to the row.
- **Back to the usual structure** (card **Whole Document**, shown when no row is selected) discards order, texts, widths and captions. Every
  step can be undone.
- **Keyboard:** arrows select, Space sets the check mark, Enter goes to the settings, Delete removes own text, a double click opens the tab.

The structure is saved with the compound. The complete SI takes over width, caption, own texts and the order within a chapter; which chapters
appear there is chosen in the project.

**Structure of the complete SI:** the same page in the tab **Export** of the project page; **Complete SI** is then at the top right. It reads
saved files only and opens no compound.

- Several rows of a compound are grouped under its name within a chapter, folded. The whole compound can be moved and deselected, unfolded
  also each element.
- What is deselected in the compound itself has a grey check mark here; **Open …** takes you there.
- Chapter texts, general procedures, comparisons and reaction pathways are rows of their own with a button to their page.
- The preview shows real captions and numbers after the first export from this page.
- The structure is stored in `si.elucida` in the project folder; the file is created with the first change. Undo on this page applies to the
  structure.

**Message after an export** (the same for **Export**, **SI (Word)**, **Complete SI** and **data packages**): a notice at
the bottom right names the target and the formats and what was used – for **SI (Word)** the parts, the deselected
figures and the tables with their own "In the SI" (IR calculation, excitations, NTO), for data packages the number of
files or what is deselected per compound. A click jumps to where the selection is made (**Change formats**, **Change
selection** = tab **Export**, the tab of a table, **Open folder**). Deselected figures are missing from **SI (Word)**
and from the complete SI; both messages name them (the complete SI per compound). If parts were
left out because a file could not be read, the message first shows as one line (e.g. "SI saved – 2 notes");
**Details** expands it with everything, **Close** removes it.

**Slides (PPTX):** **Slides (PPTX)** in the tab **Export** writes the figures ticked in the column **Slides** (own
selection, independent of the SI) as `figures/<compound>_slides.pptx`: one slide per figure, the image fitted with its aspect ratio
and below it the caption as an editable text box. With the format **PPTX** in the tab **Export**, every single
figure also comes along as its own slide with **Export**.

**Figures:** the figures of all tabs with data (UV-Vis (ε) per series, IR, HR-MS, TD-DFT, UV-Vis kinetics, fluorescence, CV, SEC, EPR)
and the NMR spectra always come **two per page**; where figure and caption would not fit, both figures of the page are
scaled down (aspect ratio kept). Below a longer text one more figure follows on the same page as long as it stays at
least 7 cm high. Captions follow the SI: UV-Vis "UV-Vis spectra of **X** in THF, measured in 0.1 cm
quartz cuvettes." (solvent under Analysis in the ε tab); CV, SEC and EPR take scan rate, iR compensation, reference,
potential range, band, g and couplings from the data and concentration, solvent, electrolyte or species from the
fields on the **SI Text** tab (formulas show subscript digits already in the field; the texts are justified and typeset as
in print). **Copy** sits at the top right of every card on its title line, also for the NMR, IR, EA and HRMS lines.
**Setup text (SI) …** next to "Copy" of the methods text stores your general
instrument/setup paragraph on this computer only (not in the compound, not in the repository); it is placed before the
figures of that tab. Word files open in normal mode (Word 2013+).

**SI text on the fits:** every tab that fits something (UV-Vis (ε), CV, SEC, EPR) has a **Copy** in the Methods Text card (SI Text tab) button: an
English methods paragraph describing exactly the evaluation steps used, with their settings (e.g. ε: baseline window,
OLS model, cut-off, SE/95% CI; EPR: baseline polynomial, field calibration, S = 1/2 fit, kinetics), to append to the
setup paragraph of the matching SI section, followed by the results. The same text is written as `…_methods.txt` on
export, and **SI (Word)** can add all of them as a section "Data processing and fitting" (one paragraph per technique)
behind the figures – so it is documented how the raw data were processed.

**Font of the Word exports:** selectable in the card **SI (Word)** of the tab **Export** (default Arial as in the group's SI) and used for all
Word exports. The size stays 11 pt, because "two figures per page" is calculated with this line height.

- **Combined SI:** "Materials and Methods" is in the file only if there is your own text or setup texts of the tabs. The export message names comparisons without a current snapshot.

**Publisher presets.** In the SI structure you choose figure style, SI format and data rules separately. Below the values you see where they come from, when the page was read and whether the source requires or recommends them. According to the sources, the dimensions apply to figures in the main text. The figure style changes only the files of the SI and of exports; in Word, figures are at most 16 cm wide. The data rules set when HRMS and elemental analysis are shown as a warning; measured values never change. “Save as own preset” copies the values into a preset on this computer that you can change and rename. A project keeps its values even if the preset is changed or deleted later.

**Check.** The card shows what is met, not met or cannot be checked, and “Show” leads to the place. Sizes and fonts are known after “SI (Word)” or “Check figures now”.

## Synthesis tab

"Synthesis of **Name**" (the compound's name from the Compound tab, otherwise the folder; names are assigned only there), the reaction scheme and the procedure, exported
to Word or as part of the SI section.

- **Built-in drawing editor (ReShiki):** the scheme is drawn right in the tab; changes are saved automatically after
  a second and earlier versions stay in `structures/.editor-backups/`. If a drawing comes from another program, its last
  state stays there for good as `…-original`. If the editor cannot show part of the file, it says so and does not
  overwrite it. Above the canvas: undo, **Check**, **Clean Up**, **Name → Structure**, fit, side panel and ⋯ for file
  actions; everything works offline. A key changes the atom that is clicked (O, N, F …), F8 switches drawing by keyboard
  only on. The canvas follows the canvas button (light or dark, display only); switching restarts the undo history.
  Copy and paste work with ChemDraw, Word and SMILES text. The editor needs WebGL 2; without it the drawing is kept and
  can be edited in ChemDraw via ⋯. Labels such as `NaBH4 (1.5 eq.)` or `Pd(PPh3)4 (5 mol%)` count as equivalents,
  explicit amounts win. Only the **topmost reaction with its conditions** goes into the SI, in the preview as well
  as in the embedded CDX; the full drawing stays in the project. Word exports also write `<name>_structures/` with
  CDX/CDXML snapshots to open in ChemDraw on any system (double-click editing inside Word is a Windows feature of
  ChemDraw). The Compound tab has the same editor: the drawing saves itself, formula and mass follow it unless you
  corrected them by hand.
- **Scheme:** **Edit in ChemDraw** opens the empty scheme file of the compound (saving is taken over automatically), or
  choose an existing CDXML. Next to it (same name, same folder) you can save from ChemDraw: **SVG/PDF** (picture
  taken unchanged), **.cdx** (the scheme becomes an editable ChemDraw object in Word – double-click opens ChemDraw; Word
  cannot do this with a CDXML) and **.emf** (sharp vector preview of that object). Without an SVG/PDF the scheme is drawn
  from the CDXML coordinates, including arrow and conditions.
- **Procedure** with bold, italic, sub- and superscript. **GP ▾** chooses a general procedure of the project
  ("according to **GP A**"); in the full SI it appears once before the first compound that uses it.
- Amounts may carry a unit in the cell ("1.03 g", "150 µL", "800 mM"), n can be entered; with a ChemDraw reagent
  table in the scheme, **From scheme** takes its values.
- **Amount check:** amounts written as "(1.03 g, 5.00 mmol, 1.0 eq.)", "(99%)" are compared with the reagent table
  (M or formula, mass, volume, concentration, density); deviations beyond the rounding of the given digits are flagged.
  **From scheme** fills the table with the reactants (first = reference 1.0 eq.), reagents above/below the arrow (e.g.
  K2CO3), solvents and the product; **Insert amounts** inserts the calculated bracket of the selected row at the cursor.

## NMR tab

- **Spectra:** SVG exports from MestReNova (drag and drop). The nucleus is read from the axis label ("δ ¹H (ppm)");
  if it is missing, enter it. Order: ¹H, ¹³C, other nuclei by mass number, then 2D (COSY, HSQC, HMBC, NOESY …).
- **Structure** in every spectrum as vector graphics: placed automatically in a free spot (nothing covered), or top
  left/centre/right, or dragged in the preview; the mouse wheel over the structure changes its size, the same for all
  spectra. Below the structure stand the compound **Number** (bold) and the **Conditions** (nucleus, frequency,
  solvent), as ACS and Angewandte ask for every spectrum; both can be switched off with the two chips. The table of
  spectra shows the labelled **range** of the axis: usual are at least −1…10 ppm (¹H) and 0…200 ppm (¹³C, Angewandte
  −10…200); if the labels do not reach 0 or 10/200 or a signal of the NMR line lies outside the labels ("Signal δ …
  outside the image range", also below the preview), a ⚠ appears (a note only, the spectrum itself comes from
  MestReNova).
- **NMR line:** paste the MNova multiplet report ("Multiplets → Copy", journal format) – all nuclei into the one
  field, one line per nucleus. **Line from peak labels** builds the ¹³C (or other) line from the labelled peaks of the
  selected spectrum; a solvent signal labelled with its name ("77.16 CDCl3") is dropped. Assignments per signal in the
  table (*italic*, _{sub}, ^{sup}). Below it, a small table compares the lines with the molecular formula of the compound:
  for ¹H the sum of the H counts, for other nuclei the number of signals against the atoms of the element (✓ matches
  or is possible, ⚠ more than the formula allows or nucleus not in the formula). A note only.
- **Decimals in the SI** (SI Text page): shifts of all nuclei except ¹H are given with one decimal or "As in the source". Only the
  output is rounded; signals that would become equal keep one more decimal.
- **Impurities** (chip, on by default): a second table lists ¹³C signals within 0.02 ppm (plus half the last given
  digit) of a residual solvent signal or a common impurity in the solvent of the line (Fulmer et al., Organometallics
  2010, 29, 2176), with the table value and the substance. A substance with several carbons counts only when all its
  carbons bearing H match. If the solvent signal is labelled in the ¹³C SVG ("77.00 CDCl3"), the comparison is shifted
  by its difference to the table (a sentence below the table names it; more than 0.5 ppm: no comparison); without such
  a label there is no shift. Solvent names such as CDCl3, Chloroform-d, DMSO-d6, (CD3)2SO, C6D6, CD3CN, CD3OD, D2O,
  THF-d8, Toluene-d8, C6D5Cl, TFE-d3 are recognized; other names give no note. ¹H: only free peaks are compared, i.e.
  peaks outside every multiplet of the ¹H line (centre ± half the first-order width from multiplicity and J, or the
  range of an "m", plus 0.01 ppm); the signals of the line are never marked. The peaks come only from MNova's peak report
  (exported document); an own spectrum has no ¹H comparison (automatic peaks hit the right and a wrong solvent column
  equally often). Without a peak list a sentence below the table says so. A substance with several signals counts only
  when each of them hits its own free peak (warning colour); one-signal substances (water, acetone …), the residual
  solvent signal and the undeuterated solvent itself (toluene in toluene-d8) are listed in grey as "possible". No reference offset for ¹H. A note only.
- **Temperature** 298 K by default, or from the Bruker experiment folder (acqus, with an overview of the parameters
  such as frequency, O1P, pulse program, scans).
- **Raw data** (tab next to the figure): **TopSpin data …** takes an experiment, a dataset (10, 11, …) or a folder with
  several datasets – also by drag & drop, like in MNova also a single file of the experiment (fid, ser, acqus …) or
  its pdata folder – and copies each experiment completely into the compound, sorted by kind
  (`data/nmr/1H`, `13C`, `DEPT135`, `HSQC` …). If exactly one experiment fits a spectrum, it is assigned automatically
  (parameters, temperature).
- **Own spectra from Bruker raw data** (optional; MNova SVG stays the default): **Raw data …** in the card "Spectra",
  **As spectrum** on the page "Raw Data" or **Source** "Bruker raw data" for a spectrum with a linked experiment.
  Elucida computes the spectrum from the FID (phase from procs, automatic baseline) and shows it in a view with the
  MNova keys (Z, F, H, P, I, K, J, R, C, X, E, Shift+P, Esc; every mode also as a button). The keys work without a
  click: the view takes the keyboard focus when the tab opens and when the mouse is over it, unless you are typing in
  a field. **Baseline** (card "Processing"): fifth-order polynomial (default, like TopSpin ABSG 5), third-order
  Bernstein (MNova's "Advised" setting; Elucida picks the signal-free points itself) or off. The axis never takes
  TopSpin's calibration: **Referencing** suggests the solvent residual signal (Fulmer 2010, ¹H and ¹³C); only "Confirm" or a click on the right peak in mode R (it gets the **target δ**) makes the reference "confirmed". The
  **phase** from procs is "not confirmed" as well (TopSpin's phase is often poor for ¹³C): confirm it, let it be
  suggested (smallest negative area at the signals, only a suggestion) or drag it (Shift+P: left button zero order, right button first order, click =
  pivot). Experiments whose processing is not checked (e.g. a window other than EM, linear prediction) appear as
  TopSpin's 1r with a message. Display  like the MNova template, everything switchable.
  **Evaluation**: drag integrals in mode I, select an integral or a signal and set the **normalization** (only
  then are there nuclei). **Suggest multiplets** or drag a range in mode J; for a selected signal enter class and J and
  **Fit pattern** – the found lines are drawn as ticks above the spectrum (orange suggestion, green confirmed).
  **Confirm** every signal on its own; only confirmed δ and J go into the SI line, otherwise range + m. If a J is not
  resolved ("J not measured"), only **Take J** prints it; **Without this J** fits the pattern again without it. ¹³C:
  **Suggest peaks** (from 5σ), pick extra ones in mode K and delete them; with a confirmed phase only the highest
  maximum within 1 Hz is suggested and the card names how many further maxima were left out.
  An own spectrum enters the SI only with **Use own processing in SI** (chip in the selected spectrum, one per nucleus) and a
  confirmed phase and reference (for ¹⁹F etc. confirm the nominal axis); until then the MNova line and figure stay, and
  the sentence below the NMR line says why. Only confirmed signals are printed; open suggestions are counted.
  The NMR line of that nucleus then replaces the one from the MNova text; the page **SI Figure** shows the spectrum as in
  Word (structure, insets, marks explained in the field "Marks"). Its range is set only by the field **Range**;
  "Auto" = 9…0 ppm for ¹H and 200…0 ppm for ¹³C, widened until every signal of the NMR line lies inside with a margin
  (¹H 0.5, ¹³C 5 ppm), rounded to whole ppm or 10 ppm (hydride at −8 ppm: 9…−9; carbene at 250 ppm: 260…0); free peaks,
  impurities and the solvent never widen it. An own range stays; a signal outside it shows a ⚠ in the column "Range"
  and below the view. Zooming in the view never changes the figure. **Insets** like MNova:
  E + drag = inset; X + drag inside an inset cuts that range out of it (parts with a "//" break, each cut one undo
  step); Shift+E adds a part. The labels of an inset stand in groups above their part. Labels that do not fit the width
  even at the smallest font only give a note ("add an inset or thin out the peaks"); nothing is changed. Peak labels
  are 4 pt like the MNova template by default and can only be made larger. In the view the multiplet labels are drawn
  at least 12 px high (the SI figure keeps the template size). A Bruker 1D folder dropped on the window without a
  matching MNova spectrum becomes an own spectrum (not chosen for the SI); the export notice lists own figures that
  are withheld (not released) in one line with "Details".
  **2D from raw data** (HSQC, HMBC, COSY …): contours (positive red, negative blue) with projections; drag a rectangle =
  zoom, double click = full spectrum, wheel = threshold. The axes count as referenced only when an own ¹H or ¹³C
  spectrum of the same magnet has a confirmed reference; the sentence below the figure says so.
  **X nuclei** (¹⁹F, ³¹P …): without a solvent signal the axis stays nominal. **Unified scale (¹H)** converts it to the
  IUPAC scale via the own ¹H of the same sample on the same magnet (reference confirmed there); ¹⁵N against MeNO2 or
  NH3 as chosen. Then confirm it like any reference.
- **Comparison: Single · Overlaid · Stacked** (bar above the figure, default Single, saved, every switch one undo step):
  only own 1D spectra (Bruker FID or FID from an MNova document) of the same nucleus and solvent; for MNova pictures
  the bar is greyed out (a picture cannot be overlaid, the tooltip says so). The switches in the card “Comparison” (list
  shown in Overlaid/Stacked) decide which spectra belong to it; the first switch adds the selected spectrum. The view
  shows the selected spectrum in front or on top, **Offset** (20–150 %) moves the stacked traces apart. Label per trace
  in the figure: own text (card **NMR Comparison**), otherwise the temperature if it differs, otherwise the file name.
  Caption = fixed part "¹H NMR (500 MHz, THF-d₈, 193–298 K) of **X**." (temperatures as a range) + one own sentence from
  the card. Export and SI only when phase and reference are confirmed for every trace (otherwise the export message
  says why): **Export** writes `<compound>_NMR_comparison_<nucleus>` (SVG/PDF/PNG as in the tab "Export") to
  `figures/`, the Word file of the tab and "SI (Word)" put the comparisons after the spectra under the heading from the
  card (default "NMR Comparisons"), the complete SI as its own subchapter at the end of the chapter NMR. One range for
  all traces (union of their ranges), without structure and analysis. Not in the slides (PPTX), like the other NMR
  figures.
- **Prediction** (chip at the right of the bar, only on click, not saved): NMR prediction for the structure of
  the compound (CDXML) as its own trace below the spectrum, for ¹H and ¹³C. It shows positions only (medians from
  nmrshiftdb2 for CDCl₃), no couplings and no NH/OH signals; with another solvent a note says so. The prediction is **never** in any output: not in the project file, SI, Word, PPTX, data package, "Copy
  figure" or SVG/PDF/PNG. The licence note of nmrshiftdb2 stands below the view. If the reference of a shown spectrum
  is not confirmed, a ⚠ says that its position relative to the prediction or other traces is uncertain.
- **MNova documents** (`.mnova`): **MNova document …** or drag & drop. The file
  is kept unchanged in `data/nmr/mnova`.
  - **With MNova installed** (macOS and Windows) MNova exports a copy in the background; the MNova card
    shows the progress. Every page with a spectrum becomes a spectrum named `<document>_<page>.svg` in
    `data/nmr/mnova/<document>/` (with MNova's reports in `manifest.json`). Identical spectrum objects on one
    page (inset, zoom) are one spectrum; different ones are named and give no line.
  - **NMR line from MNova's reports:** ¹H only from the multiplet report (a page without multiplet analysis is a
    figure only, with a hint); other nuclei from the multiplets, otherwise from the peak labels of the page – where both
    exist, **SI line** (Selected Spectrum) switches between *Multiplets* and *Peaks*. 2D never goes into the line; per
    nucleus the first report counts, further ones are named. Text already in the field is never replaced silently:
    **Adopt** or **Keep**.
  - The FIDs of the document attach as raw data to the one matching spectrum (source stays MNova until you choose
    own processing; MNova's referencing is then a suggestion). FIDs without a unique match stay as folders (link by
    hand via "Bruker folder …").
  - **Without MNova**, after the time limit or on an error (also a path with a comma) the document is read as before:
    every readable 1D spectrum with its FID becomes an own spectrum (source "Raw data from MNova document", processed
    like a Bruker experiment), 2D spectra and unchecked MNova versions are named; the notice gives the reason.
    Dropped together with SVG files, a document only adds its FIDs to them.
    Temperature and type of a 2D spectrum (HSQC, HMBC …) come from the acquisition data in the document.
  - **Open in MNova** opens the document in MestReNova.
  - **Read Again:** after a change in MNova (saved) the card shows a note; one click brings figures and reports up to date.
    Spectra are matched by their measurement (acquisition time and original file), not by page number: temperature, solvent,
    structure and assignment stay, new pages are added, deleted ones leave the list. One undo step brings the old state
    back. A file with the same name changed elsewhere is simply dropped again: if it contains one of the measurements, it
    replaces the old version in the list (whose file stays).
- Spectra can also be **EMF** from MNova: they go into Word unchanged (vector, without the inserted structure); for the
  preview and the structure use SVG.
- **Word:** two spectra per page, "Figure Sn: ¹H NMR (500 MHz, CDCl₃, 298 K) of **Name**."

Switch between Evaluation, Figure and SI Text at the top right. **Figure’ shows the selected spectrum as it goes into the SI; the bar below opens axes, display, insets, structure, text and font, **⋯’ comparison, prediction, size and raw data. Click the selected chip again for nucleus, temperature and solvent. **SI Text’ holds NMR lines, captions and the methods text for copying, and assignment, MNova text and impurities. **Export’ saves the shown figure.

- **NMR, text:** Decimal commas, "¹H NMR" and a missing full stop are read. The text you entered stays as it is; a hint names ambiguous parts.

**Smallest Area** sets the fraction of the largest area from which a signal is suggested. A signal set to **check** was confirmed before phase, baseline, reference or number of nuclei changed: look at it and confirm it again. If no singlet stands alone, the card lists reference candidates; click the right peak in mode R.

If a 1D measurement was never processed in TopSpin, Elucida uses its own defaults: exponential window of 0.3 Hz (¹H, ¹⁹F) or 1 Hz (other nuclei), zero filling to the next power of two from TD. The card “Processing” says so and shows **Window (LB)** and **Points (SI)** for changing them; **Back to Default** resets both. After a change, confirmed signals are set to **check**. The phase is a suggestion and often not accurate, above all for ¹³C; for DEPT and APT there is none, set it by hand. In older compounds, select such measurements under “Raw Data” and press **As spectrum**.

- The figure shows confirmed results only: the lines of the signals at the top, integral bracket and measured value below (without normalization the first integral = 1). If not all shifts fit, middle lines of dense multiplets have no number.
- **Display**: colour, font size and width per element, **Decimals**, **Height** (above 100 % tall signals are cut at the top), **Size** in cm. **Apply to All Spectra** copies the appearance, not range, height, size and insets.
- **Suggest Insets** enlarges narrow confirmed multiplets. Move and resize with the mouse, Del removes. A suggested inset without a free area is left out of the SI figure, with a note.
- **2D Display**: **Suggest** finds cross peaks in the range shown, **Pick** adds or removes one by click, **Confirm** puts them into the figure. Contours: positive red, negative blue.

Other nuclei: reference with “Via ¹H (Ξ)” if a ¹H spectrum of the same sample is confirmed, otherwise click a known line or confirm the nominal axis. “Suggest peaks” finds the lines; drag a range (J) for multiplets. “Subtract broad background” also removes broad signals.

## IR + EA tab

- **IR:** load a Bruker **OPUS** file (`*.0`, spectrum) and/or the **OPUS PDF** print-out (peak labels). With the PDF the
  values are exactly the OPUS peak list; with the file alone Elucida picks the bands itself (adjustable
  sensitivity). Range freely selectable (default: the whole measured range); untick bands that should not be listed;
  intensities w/m/s/br optional (relative to the strongest band: s from 60 %, m from 30 %, otherwise w; br from a
  full width at half maximum of 120 cm⁻¹). Output: **IR** [cm⁻¹]: ṽ = 2961, 2866, … (integers, descending).
  **Correct baseline (as in OPUS)** subtracts the baseline like OPUS (figure and peak search only); **Set threshold**:
  click points into the figure, peaks beyond the line. With only the OPUS PDF the spectrum is read from the PDF.
  Elucida recognizes the OPUS print-out by its layout (axis titles "Wavenumber cm-1" and "Transmittance"/"Absorbance",
  peak values vertical at the peaks). Any other PDF or image (e.g. a table with "1713.5") gives a **candidate list**:
  integers (x.5 rounded up) with line and detail in the tooltip, nothing preselected; only ticked values go into the IR line.
- **HRMS:** load the **Word report** of the mass-spectrometry department; formula, ionisation, polarity and the measured
  m/z (from the embedded spectra) are read out. The formula comes from the compound (warning if the report
  says something else), the ion is selectable ([M+H]⁺, [M+Na]⁺, [M]⁺, [M−H]⁻ …), and the closest measured m/z is
  preselected. If the compound is a salt, **Salt ion** chooses the measured part: preselected is the part with
  carbon (otherwise the cation), a cation as [M]⁺ (dication [M]²⁺, m/z per charge), an anion as [M]⁻; molar mass and EA
  still refer to the whole salt. Older projects with a report or a found value keep the whole salt.
  calc. includes the electron mass; four decimals: **HR-MS-ESI(+)** calc. C₁₈H₁₉N₂O⁺ [M+H]⁺ 279.1492;
  found 279.1496. The deviation in ppm is shown for checking (found − calc). The formula is checked against the
  **ChemDraw object embedded in the report**; without a compound set, **Take the compound from the MS report**
  sets name, formula and molar mass from it (the drawing is then an RDKit substitute – use your own CDXML for figures).
- **HRMS from raw data:** alternatively (or in addition) load the Bruker **measurement folder** (`.d`, e.g. timsTOF;
  button or drag & drop). Elucida reads the instrument's line spectra itself (no Bruker software needed, also on
  macOS) and averages the ion over the **LC peak** (automatic: contiguous scans with ≥ 50 % of the maximum, or a
  chosen RT range). found = intensity-weighted mean; the number of scans, the range of the single scans and their
  scatter (± mDa/ppm) are shown, because single scans can differ in the 4th decimal. With a report loaded its value
  stays preselected and the raw-data mean is selectable. Only `analysis.baf` and `analysis.sqlite` are copied into the
  compound.
- **Elemental analysis:** formula from the compound, optionally plus a solvate (`0.5 CH2Cl2`, several
  separated by commas); calculated values with conventional mean atomic masses, enter the found C/H/N/S values.
  Deviations above 0.4 % are flagged (the usual limit of the journals). Output, built like the HR-MS line: **Elemental analysis**
  (%) calc. C₁₈H₁₈N₂O: C 77.67, H 6.52, N 10.06; found C 77.41, H 6.59, N 9.87. The elemental analysis is always
  optional (not reported as missing).
  **Duplicate analysis** (Angewandte asks for both sets and the average): enter the second set in the row "2nd run";
  the line then gives both sets and "(average …)", and the average is checked. The table below shows per element the
  checked value, Δ and the status (above 0.4 % in the warning colour); the tile "EA" at the top right gives the result
  at a glance. Without EA: fill in "No EA, because", the SI then reads "Elemental analysis: …".
- **Copy to clipboard** keeps bold, sub- and superscripts when pasting into Word. Export writes the spectrum figure
  and `…_SI.txt` with all lines.
- **IR calculation** (card, page "IR Calculation"): choose an ORCA (5–7.0) or Gaussian output of a
  frequency calculation; it needs IR intensities ("IR SPECTRUM" in km/mol or "IR Inten"). The calculated spectrum lies
  over the measured one – line spectrum ("Broadening: off") or Lorentzian profiles with the given FWHM – scaled so that
  its strongest band in the shown range is as deep (%T) or high (A) as the measured one; in %T only the calculated
  spectrum is converted. **Scaling** multiplies the calculated frequencies (default 1.000 = unscaled): the right factor
  depends on method and basis set, so enter it yourself. **Tolerance**: a band is assigned automatically only if
  exactly one calculated mode (from 5% of the strongest) lies within ± tolerance and that mode lies at no other band;
  "Off" = manual only. **Band/Mode + Assign** pairs a band by hand (overrides the automatic choice), **Unassign** removes
  it. The page lists the assigned bands (Δṽ = measured − calculated) with the mean |Δṽ|; with "In the SI (Word)" the
  table follows the figures (overall SI: computational chapter), and the caption names level of theory, scaling and
  broadening. Imaginary frequencies are not drawn (note on the page).
- **Raman** (card): load a Raman spectrum as a **text file** with the columns Raman shift [cm⁻¹] and
  intensity (`.txt`, `.csv`, `.dat`, `.xy`; header lines are skipped; tab, semicolon, comma or decimal comma). Binary
  instrument formats are not read – export the spectrum as text. Elucida picks the maxima (threshold relative to the
  strongest peak in the range); untick peaks in the table. Enter the **excitation** wavelength; the SI line reads
  **Raman** (λexc = 785 nm): ṽ = 2217, 1608, … cm⁻¹ and follows the IR line in the characterization paragraph.
  **Figure** chooses what the tab's figure shows: IR, Raman (axis "Raman shift [cm⁻¹]", intensity in arbitrary units
  without numbers, labels with "Wavenumbers in figure") or **IR and Raman stacked** (IR above, Raman below, common
  wavenumber axis, both scaled to their range). If the IR calculation contains **Raman activities** (ORCA
  "RAMAN SPECTRUM", Gaussian `freq=raman` "Raman Activ"), the Raman figure also shows the calculated spectrum
  ("Raman calculation", same scaling and broadening as the IR calculation; activities, not converted to intensities).

- **IR + EA, solvate:** Every component has its own factor: "0.5 CH2Cl2 H2O" is half a CH₂Cl₂ and one full H₂O. The field shows how the entry was read.

IR spectra can also be JCAMP-DX or a text file with two columns. If the file contains several spectra or does not state the quantity, choose it in the card of the spectrum. “From Report …” under “EA” reads a report (PDF or image): tick the correct numbers, then “As found” or “As 2nd run”.

## HRMS tab

- Load the **Word report** of the mass-spectrometry department and/or the Bruker **measurement folder** (`.d`); see
  the bullet points below for what is read from each. With raw data the tab shows:
  - a **chromatogram** (total ion current grey, ion current of the target ion red, ± 10 ppm); the blue band is the
    LC range used for the spectrum – **drag with the mouse** to choose another range;
  - the **averaged spectrum** over this range (mean of the instrument's line spectra) with m/z at the largest peaks
    and the **calculated isotope pattern** of the ion mirrored below (red; fine structure that the TOF does not
    resolve, e.g. ¹³C/¹⁵N, merged); the measured/calculated isotope ratios (M+1, M+2 …) are listed;
  - **click a peak** to use it as *found* (besides the report value and the LC-peak mean).
- **PDF report** (button or drag onto the HRMS tab): a Bruker "Compound Spectrum SmartFormula Report" is read
  automatically – found is the value of the table row with the ion formula of the chosen ion, calc. is computed by
  Elucida (warning if the report's calc. differs). From other PDFs with a text layer the numbers within ± 2 Da of
  calc. appear as **candidates** with their text line and the deviation in ppm; nothing is preselected, only a
  **click** takes a value ("From PDF"), a value equal to calc. is marked. Embedded images of the PDF can be chosen
  under **Image from PDF** as the figure (unchanged, the caption says "image from the instrument report"; never whole
  pages or logos). Header data (sample, path, operator) are never taken over. PDFs without a text layer (scans) are
  rejected.
- **Manual (m/z):** found entered by hand, always available and marked "Manual"; clearing removes the value.
- Export: spectrum figure (PDF/SVG/PNG; with an image from the PDF that image as PNG), `…_sticks.csv` (measured and calculated), `…_check.csv` (check table) and `…_SI.txt`.
- **Check against 5 ppm** (Angewandte: high resolution = 5 ppm): a table below *found* shows ion, calc., found,
  deviation in ppm and the status (above 5 ppm in the warning colour); *found* and the deviation are shown as tiles at
  the top right.
- Older compounds: the MS data of the former IR + MS tab are taken over automatically.

Raw data can also be mzML 1.1 (centroid spectra). Individual scans can be selected in the card of the raw data, e.g. 12-40, 55.

## HPLC + TGA tab

Chromatograms (HPLC, GC), TGA and DSC from the text exports of the instruments, plus peak tables from reports (PDF, image). Each
measurement is an entry at the top; the figure shows the selected one. You always choose peaks, limits and references yourself, the
program suggests nothing.

- **Integration:** choose “Drag in the figure” and drag from the left to the right limit, or type in the limits. Then choose the
  baseline (each peak, common with perpendicular drop, through points, none). Area% are shares of the chosen peaks, not mass%. If two
  peaks meet above the baseline, a note appears below the figure.
- **Overlay:** add more measurements of the same kind to the same figure, e.g. the racemate above the sample. The selected measurement
  is at the bottom; “stacked” with an adjustable offset or “superimposed”. Areas, ee and dr stay those of each measurement.
  “Normalize” divides by the highest signal in the figure only and is stated in the methods text. The added measurement gets no
  second figure of its own in SI and export.
- **ee and dr:** choose both peaks yourself. For dr the app asks for the detector response (assumed equal or a factor).
- **TGA:** drag the steps and choose the reference mass. With a solvate (“0.5 CH2Cl2”) the calculated content stands next to it.
- **DSC:** state where exothermic signals point, then drag the peak. For the onset also drag a piece of baseline before it. ΔH in
  kJ mol⁻¹ uses the molar mass of the compound. If a file contains several runs, choose the section in the card of the measurement.
- **Reports:** the rows read appear with an image crop; only what you tick is taken over.

Supported are LabSolutions, ChemStation, Chromeleon and Empower as well as NETZSCH, TA Instruments, Mettler-Toledo and PerkinElmer (TGA).

## UV-Vis (ε) tab

Molar absorption coefficients (ε) from UV-Vis dilution series (Beer–Lambert: A/d vs. c) with standard error and 95 %
confidence interval, and a figure in the Origin style: spectra, λ/ε labels at the bands, an inset with the linear
regressions and R², the structure and a photo of the cuvette with the background removed.

1. **Open data:** File → Open measurement data, or drag files onto the window. Cary CSV/TXT exports and the
   instrument's own **.DSW/.BSW** files are supported. **Several files at once** (e.g. each
   concentration measured separately) are combined into one data set.
2. **Concentrations:** Concentrations are read from the sample names, e.g.
   `ABC-1-0p5mgml_THF` → series `ABC-1`, 0.5 mg/mL. Recognized units are
   `mgml`/`mg_ml`/`mg/ml`, `mM`, `uM`/`µM`; `p` stands for the decimal point.
   - If the names contain no concentrations (e.g. `c0` … `c4`) or the number is unclear (leading zero as in `05mgml`), the **Enter concentrations** section opens in the **Data** card (no separate window).
     Choose the **unit** explicitly (mM, µM, mg mL⁻¹, M) – nothing is pre-selected.
   - Under **Measurements** each concentration can be unticked: it then counts nowhere (figure, fit, tables, SI), the file stays unchanged.
   - "Fill dilution series" fills the selected rows (or all of them) with start, start/factor, … from top to bottom.
     The start value always belongs to the **top** selected row (usually the stock solution).
   - Samples without a value, e.g. a blank, are ignored.
   - The "Series" column lets you split several compounds within one file.
   - To change the values later, open the same section.
3. **Compound (per series):**
   - **Structure:** CDXML, SVG, PDF or an image file. With CDXML the **molar mass is calculated**
     automatically (isotopes such as D included); the formula is shown for checking. For the
     drawing to look **exactly as in ChemDraw**, also save the structure from ChemDraw as SVG, PDF
     or PNG with the same name next to the CDXML (e.g. `6g.cdxml` + `6g.svg`): the drawing is then
     taken unchanged from that file and the molar mass from the CDXML. Without such a file the
     drawing is regenerated (ACS 1996 style) and may differ from ChemDraw.
   - **Cuvette photo:** HEIC (iPhone), JPG, PNG and more. The background is removed automatically.
   - **Colour in solution (prediction, optional):** calculated from the spectrum – transmission 10^(−A)
     under daylight, CIE 1931 colorimetry, shown as a colour patch below the photo. Concentration and
     path length can be chosen (Beer–Lambert; default: highest measured concentration in 1 cm).
     Fluorescence and scattering are ignored, screens are not calibrated; display only, not in the figure.
     On first use the app offers a one-time download (~180 MB) of the AI model.
   - **Molar mass:** only needed for concentrations in mg/mL. Filled in automatically from CDXML,
     otherwise enter it by hand. Without it the tool reports the specific absorption coefficient
     *a* in L g⁻¹ cm⁻¹ instead of ε, and the field is marked red. For mM/µM the molar mass is not used.
4. **Analysis:** set path length and fit cutoff. Bands are found automatically; additional bands
   (e.g. shoulders) can be entered as a list ("in addition to automatically found" keeps both), and
   **"Find shoulders automatically"** adds shoulders (in the figure optionally marked "(sh)"); the labels can carry
   indices **λ₁/ε₁ …**.
   In the **Bands** card, the switch on the right decides whether a band appears in the figure, and the
   field **"A ≤"** sets an own cutoff for that band (e.g. to include a point just
   above A = 1). Bands with an own cutoff are highlighted; optionally, excluded points are shown as
   open symbols in the inset.
5. **Layout:**
   - **Drag** the inset, structure, cuvette and every λ/ε label with the mouse.
   - **Scroll** over the inset or an image to resize it, or use the "Size [% of plot width]" fields.
   - **Reset ▾** → "Reset layout" restores the automatic arrangement; "Reset display" sets only the look of the
     figure back to the defaults (colours, axes, labels …). Nothing scientific changes: data, analysis (ranges,
     baseline, fit, thresholds, selections), measurement details, caption and export size stay, as does every number in
     tables, tiles, methods text and SI. Where the axis range also limits the analysis (here: peak search only in the
     shown range), it stays too. Undo brings everything back. X-Ray and DFT also have "Reset display" next to "Reset
     view" (style, ellipsoids, bond thickness, labels …; disorder and hidden atoms/fragments stay).
   - **Hover** over the spectra: a box at the bottom right shows λ and A of the nearest data point (and its
     concentration), marked with a red circle in the preview only – handy to check the data.
     **Double-click** a point to add its wavelength as a band; double-click it again to remove it.
     The TD-DFT and fluorescence tabs show λ and the plotted value the same way.
6. **Export:** File → Export (Ctrl+E) or the row in the tab **Export**. This writes the formats chosen there (PDF/SVG/PNG),
   `<series>_results.csv` and the Excel report for **all** series into the compound (see below).

The card **Figure Labels** changes the text and visibility of single λ/ε labels (see there); labels hidden in the
figure stay in the table and SI line, unlike deselected bands.

### What happens automatically during the analysis

- **Baseline** ("Automatic (series)", default): the window is placed where the most concentrated
  sample absorbs least. Only the part of the window value that does *not* scale with concentration
  (instrument/cuvette offset) is subtracted. A residual proportional to c is treated as real
  absorption and kept. "Automatic (simple)" subtracts the full window value. The baseline always
  uses the full data range, independent of the displayed λ range.
- **Fit cutoff:** points above the cutoff (default A = 1.0) are excluded from the fit.
- **Bands:** found automatically within the displayed λ range, or entered as a list.
- **λ labels** sit just above their own band if there is room (also in SEC and fluorescence), otherwise in a row at
  the top. Inset, structure and photo are placed as without this; if the labels would then not run left to right by
  λ or would cover the legend, the whole figure uses the row. A dragged label stays where it is.
- **Rounding:** ε (M⁻¹ cm⁻¹) and its errors are shown as integers (e.g. 7264 ± 318), the same in the table,
  figure, SI line, methods text and Excel report; the specific coefficient a is rounded to the precision of its
  standard error. The results CSV keeps the full values.
- **Conventions:** rounding is half up (7264.5 → 7265). R² refers to the mean also for a fit through the origin
  (1 − RSS/SST); Excel's LINEST without a constant reports a different, larger value there.
- **Warnings** (results table and log): fewer than 4 fit points, significant intercept (> t(0.975; n−2)·SE),
  R² below the threshold (default 0.98, adjustable under Analysis → "min. R² for figure"; 0 = show
  all; the band stays in the table – R² cell marked red –, CSV and Excel report but is not shown in the
  figure), fewer than 3 points (then no ε at all). With 4 points, R² alone says little: check the
  95 % confidence interval in the Excel report before lowering the threshold.
  R² is given with two decimals everywhere; the number of decimals can be chosen under Analysis → Advanced →
  "R² decimals" (applies to all tabs of the compound; CSV and Excel report keep the full value).

### Excel report

For every series, `<series>_report.xlsx` is written with three sheets:

- **Results:** one table as in the app (λ, ε ± SE, 95 % confidence interval, R², n, notes). Next to it, ε once more,
  recalculated independently with Excel formulas. Below, two charts in the style of the figure (spectra with the same
  colours, axes and ranges; A/d vs c with regression lines) and the details of the measurement (unit, path length,
  molar mass, model, cutoff, baseline window, measurement files).
- **Calculation:** all bands side by side. On top the data points (A, A/d, "in fit"), below the regression as
  **Excel formulas**: first the result (n, m, b, R², ε, SE, confidence interval), in grey below the intermediate
  values (x̄, ȳ, Sxx, Sxy, RSS, s, SE(m), SE(b), t). The yellow "in fit" cells (1 or 0) can be changed; Excel
  recalculates the band. The chart shows the state at export (as numbers, so it also appears in Protected View).
- **Spectra:** A(λ) of all samples, baseline-corrected and raw, with the offset subtracted per sample.

The cells hold the full value; only the number format rounds as in the app.

“Manual window” subtracts the mean absorbance in the chosen range from every spectrum. Compounds evaluated this way before this version keep the former rule (median, without the part proportional to the concentration) until you click “Re-evaluate” in the note below the figure.

All samples of a series need the same unit. Different series may have different units; the table then shows the unit per row, and the choice applies to the series of the selected rows.

A path length such as “1mm cell” does not count as a concentration. If a name contains several different concentrations, you enter the right one.

With commas between the columns, the decimal sign must be a point, or the number must be in quotes.

## TD-DFT tab

Compare the measured spectra of one compound with its calculation (TD-DFT, ESD) in one figure; several
measurements of the same compound (another solvent, another concentration, before and after a reaction) are fine.
Spectra of **different compounds** are compared in the project (project page → **Comparison**: normalized to one band,
structures in curve colour, also in the combined SI); this tab shows only what it compares itself. Up to 1.1 the
tab was called “UV-Vis overlay”; older figures with a structure per spectrum stay as they are (note in the tab), but
this can no longer be set up here. Stacking stays (spectra of the same compound one above the other).

- **Measurement…** adds spectra from CSV/TXT/DSW/BSW files (one entry per sample);
  **TD-DFT…** adds ORCA (4–7.0, only singlets checked so far for 7.0) or Gaussian output files; **ESD…** adds ORCA ESD(ABS) spectra (`.spectrum`, normalized
  only; x unit from `%ESD UNIT` of the input next to it or from the value range, changeable).
- **From tabs ▾** takes ε series of the ε tab (linked, measurement selectable) and TD-DFT calculations of the DFT tab.
- **SEC…** takes spectra from the SEC tab, e.g. to compare a reduction or oxidation with the isolated UV-Vis
  spectrum and TD-DFT. As a **series** (all spectra or only start and end, range by potential) everything is
  normalized with **one common factor** to the start spectrum, so intensity ratios and isosbestic points are kept;
  intermediate spectra grey, start blue, end red, legend with the potentials. **Single spectra** are normalized each on
  their own (shape comparison). SEC is never shown as ε: path length and converted concentration in the thin-layer
  cell are not known exactly.
- TD-DFT transitions are broadened with Gaussians in energy (FWHM and an empirical energy shift
  can be set per calculation, default 0.3 eV); ε follows from the oscillator strengths
  (ε(ν̃) = 1.306·10⁸ · Σ f/σ · exp(−((ν̃−ν̃ᵢ)/σ)²), as in GaussView). Transitions can be shown as sticks.
- **y quantity**: *normalized* – every spectrum is scaled to its maximum within the normalization range (globally,
  or per selected spectrum with its own range (checkbox **Own (instead of “Normalization” below)**; without one the fields
  show "Auto"), e.g. if the calculated band is shifted), **ε [10³ M⁻¹ cm⁻¹]** – measured
  spectra then need concentration (and molar mass for mg/mL) and path length, or **absorbance** as measured
  (measurements and SEC, without TD-DFT). The automatic y range always contains every curve.
- Per spectrum: colour, name, **line style and width**, **scale factor and vertical offset**
  (e.g. for stacked spectra); **order** with ↑/↓ (also the legend order).
- ORCA calculations with **spin–orbit coupling**: choose "with SOC" or "without SOC" per calculation.
- **Colour in solution** per TD-DFT calculation (entry details): A = ε·c·d with the chosen broadening, default
  1 mM in 1 cm – qualitative only, TD-DFT energies are often off by 0.2–0.3 eV.
- **Triplet states** (without SOC, f = 0) can be marked as dashed marks of fixed height; they do not
  contribute to the curve (ORCA 4–6, Gaussian).
- **Combine** calculations: select two or more TD-DFT entries (Ctrl/Shift click) → "Combine". The
  transitions are merged and then broadened together; one weight per calculation (default 1 = sum,
  e.g. 0.7/0.3 for conformers). Calculations should be at the same level of theory; identical states in
  both calculations trigger a warning (they would be counted twice).
- **TD-DFT normalization:** curve and sticks always share one scale factor (each stick is the height
  of its own Gaussian, the curve is their sum). Reference: "Curve maximum = 1" or "Strongest
  transition = 1"; "Curve maximum = 1, f on the right axis" adds the oscillator strength as a second scale for
  the same sticks (left out with a note if the calculations use different scales).
- Structure with adjustable size; the legend is placed in free space and can be dragged.
- **Stacked** (as usual in papers): curves are offset vertically by a common spacing in list order
  (top of the list = top curve). "Same stacking level as the curve above" keeps e.g. a TD-DFT curve
  on the level of its measurement. The **y axis** can be shown with numbers, without numbers and
  ticks (default when stacked – offset curves make the numbers misleading) or hidden. Optionally
  the **names are written at the curves** instead of a legend, and a dashed zero line marks each level.
- **Caption** (SI) after the visible entries: "Experimental and calculated (TD-DFT) UV-Vis spectra of …", only measured
  spectra "UV-Vis spectra of …", only calculations "Calculated (TD-DFT) UV-Vis spectra of …".
- **Export:** besides the figure and the curves (`…_data.csv`), the TD-DFT transitions machine-readable
  (`…_transitions.csv`: state, E in eV, λ in nm, oscillator strength, multiplicity as read – without the shift and
  weight of the figure).
- **Excitations** (page beside the figure, card "TD-DFT Table"): table of the TD-DFT states
  of all visible calculations – state (S1, T1 … as read), E in eV, λ in nm (integer), f and the main contributions
  (orbital → orbital, weight in %, one row each). Orbital names relative to HOMO/LUMO come from the occupations in the
  output. Weights: ORCA as printed under the excited states; Gaussian 2c² from the printed coefficients c (closed
  shell) or c² per spin (open shell); de-excitations are not counted. Outputs without a state composition (old tables,
  SOC, spin flip) give the table without contributions. Options: f threshold ("Off" = all states), contribution
  threshold, only states whose stick lies in the shown λ range, and "In the SI (Word)" (table after the figures; in the
  overall SI in the computational chapter). Values are those of the calculation, without the shift of the figure.
  The `…_transitions.csv` export additionally lists every printed contribution (no threshold) and the weight rule.
- **Natural transition orbitals (NTO):** card "Transition Orbitals (NTO)"  and page **NTO**.
  Choose a state of the visible TD-DFT calculations, then load its NTO file: ORCA writes `name.sN.nto` with
  `%tddft DoNTO true end`; convert it to Molden with orca_2mkl (option `-molden`). Pairs and weights come from the
  block "NATURAL TRANSITION ORBITALS FOR STATE N" of the TD-DFT output (assigned by energy; without the block the Molden
  route is refused). Alternatively load two cubes of one pair (hole = lower MO number), e.g. from orca_plot or
  Gaussian cubegen (`Pop=(NTO,SaveNTO)`); the weight is taken from the NTO block when it lists that pair, otherwise
  enter it as given by your calculation or leave it empty. "Pairs from" (Molden), isovalue (empty = 80% of the
  orbital density) and "Into the SI" (figure per state with caption, also in the export as `…_NTO_S1`). Dragging in the
  figure rotates hole and particle together (own view per state, used in export and SI); the arrangement (side by side
  or stacked) stays that of the automatic view. **Reset view** (card "NTO Display", Display step, row **View**)
  restores the automatic view, likewise in NBO, ACID, 3D NICS and the EPR calculation; greyed out while the start view
  applies.

- **TD-DFT, scale / offset:** With ε and absorbance, the axis title says "(scaled)" or "(offset)", and the caption gives factor and offset for each curve. The CSV contains the true values. Your own axis title stays; the tab reminds you of the addition.

## UV-Vis kinetics tab

How the spectra of one solution change over time – stability over days, or a reaction:

- **Add files** (several at once, more later, e.g. one file per day): each spectrum becomes a row with name
  (renamable), **series** and **acquisition time**. The time comes only from the measurement file (Cary CSV: “Collection
  Time” per sample, assigned by the order of the columns; US and German date format), never from the file name or the
  file date. .DSW/.BSW contain no time per spectrum: they appear only in the view “Spectra over time”, with their name.
  Instrument baselines (“Baseline 100%T/0%T”) are not offered.
- The **series** (e.g. the concentration) is prefilled only when the sample name states a concentration unambiguously
  (“…-20uM”); otherwise enter it – in the table, or for several selected rows at once under “Selection”. Rows without a
  series are not evaluated (hint). Saturated spectra are not detected: turn them off with the switch on the right.
- **View**: “Spectra over time” shows one series coloured along time, labelled with the time since its
  first spectrum. “Absorbance against time” shows for each series the absorbance at the **wavelength** (integer; auto =
  maximum of the first spectrum) against the time since its first spectrum; with **Maximum ±** the maximum within
  λ ± n nm instead of the value exactly at λ. y axis as measured or relative to the first spectrum in %, time unit
  min/h/d or auto (by duration).
- **Fit decay**: per series A(t) = A0·exp(−k·t) fitted to the measured absorbances (least squares, as for the
  isothermal EPR decays) with the 95% interval of k and the half-life t½ = ln 2/k; from three points. If a series rises,
  k < 0 and there is no half-life.
- No correction for path length or concentration: absorbance as measured.
- Right: figure, **Results** (table per data point, summary per series: first and last value, remaining %, duration,
  k and t½), SI text. Export: figure, `…_results.csv` (series, name, time, A, relative; until 1.3 `…_kinetics.csv`) and `…_summary.csv`.

### Titration

Spectra against the equivalents of an added reagent (e.g. an oxidant), in the same tab:

- Column **Equiv.** of the table: equivalents per spectrum, entered by hand or suggested on loading when the sample
  name (or, for a file with one spectrum, the file name) states them unambiguously (“…_0.5eq”, “1,5 equiv”, “0p25eq”).
  Rows with equivalents need no series.
- View **Titration: spectra**: all checked rows with equivalents, coloured in the order of the equivalents, legend
  with the equivalents. **Isosbestic points** are only marked (circle) where all spectra agree within the tolerance
  (absorbance range max − min, default 0.01) and the change between the first and the last spectrum reverses its sign
  around it; otherwise there is none (no guessing). Their wavelengths are in the caption, the tile and the results.
- View **Titration: absorbance against equiv.**: absorbance at the wavelength (or maximum within λ ± n nm) against the
  equivalents.
- Absorbance as measured, no correction for dilution, no binding constants. Caption field **Reagent** names the
  reagent. In the SI export both titration figures come with their own captions; export `…_titration.csv`
  (equivalents, name, A).

**Eyring.** Under “Evaluation” choose “Kinetics” and “Eyring” and enter the temperature of each series, or enter k values yourself. At least four temperatures are needed. ΔG‡ applies to the chosen temperature; outside the measured range it is marked “extrapolated”.

## Fluorescence tab

Absorption and emission in one figure, as commonly shown in papers:

- Absorption (any UV-Vis file) and emission (Cary Eclipse CSV or .FBSW), both normalized to 1;
  λex is filled in automatically from the emission file;
  the absorption to the maximum within the "band of interest".
- Labels with λabs of the absorption maximum (plus ε, if entered) and λem of the emission maximum.
- **Stokes shift** Δν̃ = 1/λabs − 1/λem in cm⁻¹ (rounded to 10 cm⁻¹, peak positions from ~1 nm data
  are not more precise) and in nm; optionally also in the figure at the emission label.
- **Absorbance at λex** with a warning above A = 0.1: the inner-filter effect then distorts the
  emission spectrum and lowers quantum yields (only relevant if both were measured on the same solution).
- Optionally hide scattered light at λex and 2·λex.
- Two cuvette photos (daylight and under UV) are combined with an arrow and the excitation
  wavelength; for the UV photo background removal is off by default (dark background stays).
- Structure as in the ε tab.
- **Excitation spectrum** (Cary Eclipse CSV or .FBSW) in addition, normalized to 1 and dash-dotted in its own colour;
  enter the detection wavelength λem (caption only).

### Lifetime and photophysical properties

- **Decay** and optionally the **IRF** (card "Decay") as a text file: first column time, second
  intensity; header lines are skipped, separators tab, semicolon, comma or space, decimal point or comma. The time
  unit (ps, ns, µs) is taken from the column header, otherwise chosen. Instrument formats (PicoQuant, Edinburgh,
  Horiba) are not read yet: export as text. λex and λem of the measurement go into the caption.
- **Fit** (card "Lifetime", Evaluation step): I(t) = Σ A_i·exp(−t/τ_i) + B with one or two exponentials and a constant
  background B. With an IRF, the IRF (unit area, shift fitted) is convolved with the exponentials over the whole decay;
  without IRF the fit starts an adjustable time after the maximum (tail fit, no deconvolution – the methods text says
  so). If the values are integers (counts), Poisson weights 1/max(N, 1) are used and the reduced χ² is given; otherwise
  the fit is unweighted and no χ² is given. 95% intervals of τ from the covariance of the fit.
- Page **Decay**: the decay on a log scale with fit and IRF, below the (weighted) residuals; tables per component
  (τ, 95%, A, share of the intensity) and with the amplitude-weighted (ΣA_iτ_i/ΣA_i) and intensity-weighted
  (ΣA_iτ_i²/ΣA_iτ_i) average lifetime, background, IRF shift, χ² and number of points. With a negative amplitude (rise)
  there is no average lifetime.
- Page **Properties**: λabs, ε, λem, Φ, τ, k_r = Φ/τ and k_nr = (1 − Φ)/τ, only from what is available (empty columns
  are left out). Φ is entered (0 < Φ ≤ 1 or in %); it is not determined here. With two exponentials you choose which
  average lifetime is used for k_r/k_nr; a note under the table names it.
- SI export: a second figure (decay with residuals) with its own caption; methods text with model, weighting,
  intervals and results; export additionally `…_decay` (figure), `…_decay.csv` (time, measured, fit, residual), `…_lifetime_fit.csv`, `…_lifetime_summary.csv` and `…_photophysics.csv`.

- **Fluorescence, "Emission [nm]":** Range of the emission band. λem is searched there and the spectrum is normalized to maximum = 1 there; the caption gives the range. "auto" uses the whole spectrum. If λem lies within 12 nm of λex or 2·λex, the tab warns about scattered light; the value itself does not change.

**Quantum yield.** In the fluorescence tab open “Quantum Yield” under “⋯”. Load one dilution series each for sample and standard: emission spectra and the absorption at the excitation wavelength (or enter A). Refractive indices, Φ of the standard and its source are required, and the spectra must be corrected for the detector. Solutions with A of 0.1 or more stay visible but are not counted.

## CV tab (cyclic voltammetry)

- Reads **Gamry .DTA** files (Framework 6/7, both table variants); scan rate, electrode area and cycles
  come from the file. Several measurements (e.g. a scan-rate series) are overlaid, optionally with a
  blue → red colour gradient by scan rate, an arrow for the scan direction and E½ in the figure. Dropped .DTA files
  are sorted by content: Gamry CV files go to the CV tab, Gamry charge/discharge files to H-Cell, Bruker BES3T files
  (same extension) to EPR; the open tab stays, a notice with "Show" and a dot mark the target tab.
- **Redox couples** are analysed in potential windows ("Suggest" proposes them, the windows can be
  edited): E_pa (current maximum in the forward scan), E_pc (minimum in the reverse scan), E½, ΔE_p,
  i_pa, i_pc and the peak-current ratio after **Nicholson** (accounts for the decaying forward current;
  ≈ 1 = chemically reversible). Peaks at the window edge are marked red, and so are windows that contain **two
  waves** (more than one maximum in the forward or minimum in the reverse scan): such rows count nowhere (regressions,
  labels, comparison). "Suggest" therefore ends each window at most halfway to the neighbouring wave (otherwise
  0.25 V). Only a wave of the same minimum height as for "Suggest" counts as a second wave (3% of the largest current of
  the curve); small bumps and noise do not. In the results table the name states the scan rate ("50 mV s⁻¹"; an own name
  without it gets it appended); when space is short the name is shortened (full name in the tooltip). The E½/ΔE_p tiles
  show the first valid row.
- **Baseline** (on by default): i_p against a straight line through the current before the forward peak (charging
  current + background), extrapolated beneath the peak; for the reverse peak shifted by the step of the charging current
  at the switching potential (2·C·v), the decaying forward current is corrected by Nicholson. Distance to the peak is
  adjustable (default 0.20 V; compounds created before version 1.1 keep 0.15 V), baselines optionally in the figure. Peak potentials are unchanged. If the window has too
  little current before the peak, this is flagged and the measurement is left out of the regressions.
- From 3 scan rates per group and couple: regression of **i_p vs. √v** (Randles–Ševčík) and **log i_p vs. log v**
  (slope 0.5 = diffusion-controlled, 1 = adsorbed), each with a **95% confidence interval**; shown on the Results
  tab as a second table below the peak data (one row per couple and peak; N = number of measurements in the
  regression). D and k⁰ follow in a small table of their own **per couple** with a short assessment ("D: result",
  "k⁰: apparent" …), apparent values in the warning colour; the tooltip of the assessment gives the reasons in full.
  Warnings below are one short line per kind with a count (e.g. "Two waves in the window: 2 row(s) not evaluated"),
  details in the tooltip of the line.
- **Diffusion coefficient** (card "Diffusion and k⁰"): with the number of electrons n, the area
  A of the working electrode, the concentration c and the temperature, the program calculates D from the
  Randles–Ševčík slope of the forward peak (i_p = 0.4463·n·F·A·c·√(n·F·v·D/RT), reversible, freely diffusing couple). Without area or
  concentration there is no D; the area is never taken from the measurement file. The interval carries only the
  uncertainty of the slope, not that of area and concentration. The result appears on the Results tab and in the
  methods text. D counts as a result only if ΔE_p at **every** scan rate is at most 10 mV above ΔE_p of the internal
  standard – from the same measurement or from a separate measurement of the standard **at the same scan rate** (only
  then comparable: ΔE_p grows with v through the iR drop). Without a standard or at another scan rate the limit is
  2.22·RT/(nF) + 10 mV (57 mV + 10 mV at 25 °C); the methods text names the scan rates where this applied. Otherwise D
  is only "apparent", with the scan rates at which the couple is not reversible (table, CSV, methods text).
- **k⁰** (same card): heterogeneous standard rate constant from ΔE_p at each scan rate, with D_O = D_R = D (the entered
  "D for k⁰", otherwise the Randles–Ševčík value of the couple). For n·ΔE_p of 66–160 mV Nicholson's ψ in the
  approximation of Lavagnini (Electroanalysis 2004, 16, 505); above that Klingler–Kochi (J. Phys. Chem. 1981, 85, 1731),
  which needs the transfer coefficient α (field "α (Klingler–Kochi)", never prefilled). Below 66 mV there is no value
  (too close to reversible). Only the range over the scan rates is given, never ±; checked against simulated curves:
  −14 to +17 % (Lavagnini), −7 to +7 % (Klingler–Kochi). "(apparent)" if a measurement was recorded without iR
  compensation (Gamry file, otherwise project setup), if ΔE_p of the internal standard exceeds the D threshold or if D
  comes from a couple that is not reversible; if k⁰ falls by more than 25 % with increasing scan rate, a warning points
  to uncompensated resistance.
- **Electron count n** (card "Electron Count n"): n per wave from the ratio of the forward peak currents of
  the sample and an **internal one-electron standard** (Fc, Ac₂Fc) in the same voltammogram (Randles–Ševčík,
  n = [(i_p/i_p,std)·(D_std/D)^½·(c_std/c)]^⅔, baseline-corrected, not rounded). The concentrations of sample (card "Diffusion
  and k⁰") and standard and both D (**D of sample**, **D of standard**, from DOSY for example) are only used as entered, never
  estimated from the CV. A standard in another measurement or a custom standard gives no n. If n cannot be given, the
  table shows the reason instead of a number (e.g. standard separate, no baseline, waves overlap, not reversible, c or D
  missing); for an irreversible standard wave (ΔE_p above 2.22·RT/F + 10 mV) n is only "apparent", like k⁰. A hint appears when n
  differs from the entered n. **Coulometry** (same card: couple, **Charge Q**, **Amount N**) gives n = Q/(F·N) from the charge
  passed (background subtracted) and the amount of substance, from these entries only. Results: table "Electron count n per
  wave" (Results tab), `_electrons.csv`, a sheet of the workbook and the methods text.
- **Conventions of the CV calculation:** the Nicholson ratio uses baseline-corrected currents (the original uses the
  zero-current axis) and scatters by about ±3 % even for ideally reversible couples, depending on the switching
  potential. The baseline ends 0.20 V before the peak; for an ideally reversible wave about 0.3 % of the peak current
  is still present there, so i_p comes out at most 1 % too small (with the former 0.15 V it was 1–3 %, D accordingly
  2–6 %). If the range before the wave is too short for that, the baseline ends 0.15 V before the peak as before; the
  program says so, and i_p can then be up to about 6 % too small. The default Ac₂Fc +0.49 V is a
  value for CH₂Cl₂ (Connelly, Geiger, Chem. Rev. 1996, 96, 877); enter your own value for other solvents. E½ equals
  the formal potential only if both forms have the same diffusion coefficient.
- **Copy** (Methods Text card on the SI Text tab): English paragraph on the data evaluation (referencing, peak determination, baseline, Nicholson,
  regressions) to append to the setup paragraph "Cyclic Voltammetry" of the SI, plus the results per redox couple.
- **Referencing:** as measured (reference electrode, e.g. Ag/AgNO₃), **internal** (Fc or Ac₂Fc couple in one
  of the measurements; E½ of the reference vs. Fc⁰/⁺ is editable – default Ac₂Fc +0.49 V, check against your
  literature) or a manual shift. The axis then reads "E [V vs. Fc⁰/⁺]".
- **Reference by click:** in the measurement list, tick the run that contains the standard (column "Fc" or "Ac₂Fc"; one
  per series – with several groups the tick applies to all measurements of its group). Then press **Set Reference** in
  the Reference card and click near the oxidation and the reduction peak of the standard in the preview: each click
  snaps to the peak within ±80 mV of the click (the same parabola as for the couples), E½ = their mean, and all curves
  move to the Fc scale at once (E_Fc = E − (E½,ref − E°ref)). A reference window is stored like a typed one (typed
  windows of older compounds keep working); one undo step, **Esc** cancels. The reference run must be shown. In the
  figure the **structure** of the standard stands above its oxidation peak (ferrocene or 1,1'-diacetylferrocene as a
  sandwich, at the bond length of the compound's structure; black, or in the colour of its curve with the chip "Standard
  in curve colour"; chip "Standard structure", on by default, off = no marker; the CV stack of a comparison has the same
  chip, off by default); the caption names the internal standard anyway. Ticked runs serve as reference only and are left out of the scan-rate analysis; if a scan
  rate is missing because of that, a note below the results says so.
- **Reference per measurement** ("Reference of the selected measurement"): own internal standard (also the
  Fc/Ac₂Fc couple in the same file, e.g. "with Ac₂Fc") or own shift – needed when comparing solvents, each against
  its own standard. The couple windows follow each measurement's reference.
- **Group** per measurement (e.g. the solvent): data series in the plots against scan rate.
- **Structure per measurement** (optionally in the curve colour) and **labels** either E½ per couple or **E_pa/E_pc as
  numbers at the peaks** (e.g. sample and Ac₂Fc in one measurement); y axis with numbers, without or hidden.
- **Stacked** CVs (list order from top to bottom, adjustable gap, y axis without numbers) with **E½ at every curve**
  next to its anodic peak (E¹½, E²½ for several couples). The numbers keep clear of curves and of each other.
- **Scale bar**: a line with its current instead of the numbers of the y axis, length "auto" or your own
  value; can be dragged in the figure.
- **Plot:** cyclic voltammogram, **electrochemical reversibility** (ΔE_p vs. v), **Randles–Ševčík** (i_pa and i_pc vs.
  √v or vs. v, with fit lines from 3 scan rates), **diffusion** (log |i_p| vs. log v), **chemical reversibility** (i_r/i_f after
  Nicholson vs. v, line at 1) or **trumpet plot** (E_pa and E_pc vs. log v), one series per group. Note: ΔE_p also
  contains the iR drop (especially in THF); the trumpet plot itself is not fitted (k⁰ comes from ΔE_p, see above).
- The **scan-direction arrow** sits top left above the curves (direction from the first curve; in the CV stack above its
  own curve) and can be dragged in the figure; its place is saved.
- Current as recorded (Gamry: IUPAC, anodic positive) or inverted; optionally as current density.
- **Measurement Conditions**: working and counter electrode, purge gas, instrument (manufacturer, model)
  and polishing of the working electrode; entered once, prefilled for new compounds. Below them the card shows what
  comes from the measurement files (starting potential and direction of the scan, iR compensation on/off) and what the
  ACS and Angewandte guidelines still expect. The caption stays short: iR compensation and the plotting convention (IUPAC
  or polarographic, following "US convention") only if the chapter paragraph of the project does not state them or
  the measurement deviates; start and direction of the scan only with the chip **Start and direction** (off by default). The setup is collected in one
  opening text: if the compound belongs to a project, it is entered once on the project page under **Details** (card
  **Cyclic Voltammetry: Setup**: instrument, working electrode, area, polishing, counter and reference electrode,
  atmosphere, iR compensation, convention, further details as free sentences) and forms a running text in full
  sentences, the first paragraph of the chapter "Cyclic Voltammetry" in the combined SI (an empty field drops its part
  of the sentence; an area without unit is in cm², "mm2" becomes mm²); the
  card in the CV tab then only shows the reference and the text. Without a project the fields of the card apply and
  the setup opens the methods text. Empty fields appear nowhere.
- **Pulse voltammetry (DPV, square wave):** Gamry files whose table names the columns "Vstep" and "Idif" load like
  CV files: one curve, difference current against potential, axis ΔI, caption with the technique and the pulse
  parameters from the file. Peak pairs and scan-rate analyses do not apply. Checked with a real square-wave file, not
  yet with a real DPV file; other tables are refused.
- Export: figure (PDF/SVG/PNG), `…_results.csv` with all values (file name, cycle, scan rate, ΔE_p of the internal
  standard, |E_p − E_p/2|, flags for window edge, two waves, short baseline and invalid ratio, group, reference offset,
  the iR compensation entry of the Gamry file, currents with/without baseline, the charging-current step, T; empty
  cell = no value), `…_rate_fits.csv` (per couple and peak: slopes and intercepts with intervals, R², log–log slope,
  D with bounds and status, k⁰ range, status and method) and `…_methods.txt` (SI text). Both CSV files are machine
  formats: comma-separated, decimal point, UTF-8, English ASCII headers "name [unit]" (e.g. "E_pa [V]", "v [mV s^-1]")
  and full raw values, not the digits shown in the app.

**CV tab, files.** Gamry (.DTA), EC-Lab (.mpt), CH Instruments, Autolab NOVA and PSTrace are read. If the app does not recognize a text file, “Choose Columns” opens: assign potential and current and state missing units. “Use suggestion” fills in what the column heads name clearly. The current keeps the sign of the file. The card of the measurement shows what the file says about it; “Reverse Sign” applies to the figure and evaluation of this measurement.

**CV tab, reference:** When the reference measurement is removed from the list, the reference is empty; potentials are shown as measured until another measurement is chosen.

## SEC tab (spectroelectrochemistry)

- Reads a **spectral series from B&W Tek BWSpec** text exports (wavelengths from the calibration coefficients
  in the file) and the **Gamry .DTA** file of the potential scan. Each spectrum gets its potential via the
  clock time (spectrum time − start of the Gamry run, plus an adjustable time offset).
- **Merged UV/Vis/NIR exports** (`Merged spectral data`, two columns: `*.Abs8.txt`, `*.Raw8.txt`): the whole range is
  shown, in file order; absorbance and raw signal are never mixed in a series, and neither is corrected or smoothed.
  These files contain **no times**, so at first the series runs by number, without potentials and without A(E) or
  Nernst evaluation. A potential comes only from what you confirm under **Potential Assignment**: start + interval on
  the time axis of the potentiostat file, a table number → time, or a table number → potential (for held steps, e.g.
  `1-31; 0.95`). Spectra outside the measurement are left out rather than given the end potential, and the source of the
  assignment is stated in the caption and methods text. Gaps in the numbering and jumps in the file times are reported;
  file times never set a potential.
- **Spectral series:** first and last spectrum highlighted (blue/red), the others grey – or a colour gradient
  by potential; optionally difference spectra (ΔA vs. the first spectrum) and a zero point (mean 780–820 nm);
  λ labels in the colour of the matching spectrum. Spectrum range selectable (e.g. only the first wave).
- **Intermediate species:** one or more spectra in between can be highlighted in green (further ones orange, purple,
  teal), e.g. the radical cation between neutral (blue) and dication (red) – entered as potential (axis scale, nearest
  spectrum) or, without a potential file, as spectrum number. The caption then reads "Color coding: **neutral** (blue),
  **radical cation** (green), **dication** (red)." (species names from the caption fields).
- **A at λ vs. E** with an apparent Nernst fit (E½, n). In a continuous scan the electrolysis in the thin-layer
  cell lags behind (E½ shifted, n < 1); true Nernst values need potential steps at equilibrium – CV values take
  precedence.
- **Heatmap:** the whole series in one picture – x = wavelength (range as for the spectral series), y = spectra in the
  order of acquisition from bottom to top, colour = absorbance as measured or the difference to the first spectrum shown
  (ΔA, diverging colour map with 0 in the middle). The y axis stays the order; it is labelled with the potential (also
  when it goes up and comes back), without potentials with the time since the first spectrum from the files, otherwise
  with the number. Colour map selectable (viridis, cividis, magma or RdBu, PuOr, coolwarm), upper end "Auto" or fixed.
  Raw-signal series are called "raw signal" here as well. The mouse shows λ, spectrum and value; the CSV export holds
  the matrix (rows = spectra, columns = λ).
- Potential axis as measured, shifted by E(Fc⁰/⁺) or with the referencing of the CV tab (chip “From CV tab”: the
  field is named after the CV tab's reference and shows its E½, e.g. “E½ Fc (CV)”, with a manual shift “Shift (CV)”; if the CV tab finds no reference, the axis stays as measured against this tab's
  electrode and the results say so).

**SEC tab, number fields:** Separate values by semicolons: `0,45; 0,60` or `0.45; 0.60`. “350,5” is 350.5 nm, “373,432” is two wavelengths. `0,45,0,6` is ambiguous; anything unclear is rejected with a note. A wavelength outside the measured spectra is not drawn.

## H-Cell tab (charge–discharge cycling)

- Reads **Gamry "Cyclic Charge Discharge" files** (main file with the capacity table) and the step files
  `CHARGE_#n.DTA`/`DISCHARGE_#n.DTA` from the folder `CHARGE_DISCHARGE` next to it. Other files in that folder belong
  to other experiments and are not imported; other Gamry types are rejected with a message. Each measurement gets its
  own folder in the project (`data/hcell/<name>/`) so the step files stay together.
- **Capacity vs. cycle:** charge and discharge capacity per cycle (column "Charge" of the file, C → mAh) on the left,
  in % of the theoretical capacity or in mAh; Coulombic efficiency (discharge/charge of the same cycle) on the right,
  can be switched off. One measurement: black squares, red circles, blue triangles as in the group's SI. Several visible
  measurements share one figure, one colour each from the list (charge filled circle, discharge open circle, efficiency
  triangle); the legend has one block per measurement.
- **Theoretical capacity:** from the file (CAPACITY, set in the instrument); your own value applies only to the
  measurement selected in the list, so cells with different capacities can be compared in %.
- **Potential vs. time:** charge (black) and discharge curves (red) of the selected cycles over the true time in h; the
  time axis is broken between non-adjacent cycles (break marks, numbers = true time), each cycle is labelled "#n".
  Empty "Cycles" field = first, second and evenly spaced up to the last (at most five). A missing step file is noted
  under the preview; only what exists is drawn. The selected measurement is shown. Optional reference for the axis,
  e.g. `Ag0/+`.
- **Results:** table per cycle of the selected measurement (Q_charge, Q_discharge, capacity in %, efficiency) and, for
  every visible measurement, first/last discharge capacity, retention (last/first), mean efficiency and duration;
  retention and mean efficiency as tiles. No smoothing.
- **Capacity loss (fit)** ("Cycles" card, off by default): linear or exponential fit of the discharge capacity over the last N or all
  evaluated cycles, giving the loss in % per cycle and per day (time = end of the discharge), standard error and R². The linear loss refers to
  the fitted value at the first fitted cycle, the exponential one (1 − e^slope) to the respective capacity; raw values in `…_fade.csv`.
- **Export:** figure, the cycle table (`…_cycles.csv`) and the summary (`…_summary.csv`); caption (concentration, electrolyte) and methods text
  in the SI Text tab.

**H-Cell tab, voltage and energy efficiency.** Under “Cycles”, state for each measurement whether the cell voltage or the potential against a reference electrode was recorded. With the cell voltage you get the voltage efficiency (mean voltage of discharge/charge) and the energy efficiency per cycle, otherwise only the difference of the mean potentials. Cycles left out of the Coulombic efficiency are left out here too.

**H-Cell tab, electrolysis.** Load a current–time measurement with “Files” or drop it; it appears on the “Electrolysis” page. In its card choose a blank and, if needed, a time window, and enter the amount of product and the electrons per molecule for the faradaic yield. The yield has an uncertainty only if you enter one for the amount.

- **Skip first cycle** (per measurement, on for new ones): cycle 1 does not count for retention, efficiency and means; the reference is cycle 2. This makes sense when both half-cells were filled with the neutral compound and the first cycle only sets the state. Cycle 1 stays pale in the figure, grey in the table and in the CSV (column “evaluated” = 0). Older evaluations show a note that they follow the earlier rule and change only with **Re-evaluate**.
- If a measurement ended before the set number of cycles, a note below the figure says so and quotes the stop reason of the file. The values of the last cycle are not changed.

**H-Cell tab, y maximum:** The own maximum applies per quantity (%, mAh, V).

## EPR tab (CW EPR)

- Reads **Bruker BES3T** (.dsc + .DTA, e.g. Magnettech ESR5000/ESRStudio, Elexsys; 2D files give one spectrum
  per row) and **two-column text** (Magnettech MS400 export; microwave frequency from file names like
  `…-9p412345-…`). Frequency, temperature, modulation and power are shown per spectrum. If a text file does not
  state the field unit (no "[mT]" or "[G]" in the header), the unit is assumed (field values above 1500 count as G)
  and this is shown with the measurement; **Field unit of the file** confirms or changes it (needed e.g. for W-band
  data in mT).
- **Dark spectrum:** the measurement before irradiation can be subtracted from each spectrum (light − k·dark,
  interpolated onto the same field grid); a warning appears if frequency, modulation or power differ.
- **Processing:** a baseline of your choice, then hide field ranges (e.g. the sharp radical signal) and
  moving-average smoothing. Baseline methods:
  - **Polynomial** (order 0–5) from the outer edges of the sweep or from chosen signal-free ranges: for weakly
    curved baselines.
  - **Smooth:** follows a broad background (e.g. the resonator in wide sweeps) and keeps narrow lines; no dark
    spectrum is needed and the noise stays that of the single measurement. The only value is the **width**:
    narrower features stay as signal, broader ones are subtracted as background. It must be larger than the
    broadest real line, otherwise broad parts of the spectrum vanish too; one-sided lines lose some height, depending on
    line shape and noise (at one twelfth of the width: Gaussian line up to about 4 %, Lorentzian line up to about 10 %). Calculation: Whittaker smoother (least squares with a penalty on the second
    differences) with one robust reweighting step; the methods text states method, width and reference.
  - **Spline:** natural cubic spline through the means of the signal-free ranges (at least two, keep them short),
    like the baseline with set points in instrument software.
  - A **dark spectrum** remains the choice when the background is about as narrow as the signal; it doubles the
    noise power (factor √2 in the noise), though, and removes whatever signal the dark spectrum already contains.
- **EasySpin simulations** as two-column text (B in mT, intensity), e.g. `writematrix([B(:) spc(:)], 'sim.txt',
  'Delimiter', '\t')`; scaled by least squares to a measurement (or by hand) and shifted in field; drawn dashed on
  the same level. A **parameter file** (the MATLAB lines `Sys.D = [D E]; …`) is shown with D and |E| converted to
  cm⁻¹ and can be written into the figure.
- Display in mT or G, overlaid or stacked, normalized, y axis without numbers by default, free labels such as
  `Z⁻@122, Y⁺@400`. Hover shows B, the g-factor and the intensity.
- **Series (time, temperature):** when stacked, the name stands to the right of each trace instead of in a legend;
  double-click a name in the list to rename it. **Trace labels** shows time or temperature from the measurement file,
  **Colour gradient** colours the traces in list order, **Reverse** flips the whole list.
- **Several species:** all simulations assigned to a measurement (EasySpin or own S = ½) are scaled *together* by
  linear least squares; the fractions (double integral) are shown, optionally the sum and the residual
  (measured − sum) – i.e. subtraction of individual species. Non-linear parameters (g, A, D/E, linewidths of
  powder spectra) are fitted in EasySpin; Elucida only determines the fractions. When stacked, a simulation lies on
  its measurement; **Simulation below the measurement** draws it on a level of its own directly below (value = distance as a
  multiple of the stack gap).
- **Own isotropic S = ½ simulation and fit** (solution, first order): g, groups of equivalent nuclei (e.g.
  `2 14N 0.65; 4 1H 0.32`, a in mT; isotopes from ¹H to ²⁰⁹Bi, e.g. ¹¹B, ⁷Li, ²³Na, ²⁷Al, or the nuclear spin
  directly as `I=3/2`), peak-to-peak linewidth and Lorentzian fraction; "Fit" refines g, a and
  ΔB_pp (Levenberg–Marquardt after a coarse grid search, amplitude linear). If several S = ½ species overlap in
  one measurement, **Fit together** fits all simulations assigned to it at once (one linear amplitude per species).
  Start values are the current values and there is no coarse search: set each species roughly or fit it on its own
  first. The fit reports no uncertainties.
- **Conventions of the EPR calculation:** couplings in MHz = a [mT] · (µ_B/h) · g with the fitted g (EasySpin uses
  g_e; the difference is g/g_e). Line shape pseudo-Voigt: sum of a Gaussian and a Lorentzian derivative of equal
  ΔB_pp, no convolution; the Lorentzian fraction is not comparable with EasySpin widths. Hyperfine patterns to first
  order only (for large couplings, e.g. ⁵¹V, ⁵⁵Mn, Cu, g and a shift), no weighting of isotopologues. A g fitted
  before the field calibration or reference frequency was changed is reported again only after a new fit.
- **Field calibration with TEMPO** (or another reference): fit the reference with an S = ½ simulation, choose it as
  calibration with its literature g (default 2.0055, TEMPO in MeCN); ΔB = B(g_fit) − B(g_lit) is subtracted from all
  other measurements, whose fits then give calibrated g-factors.
- **Intensity vs. time or temperature** (e.g. illumination kinetics, thermal decay): double integral or
  peak-to-peak in a field window for every visible measurement (after dark spectrum and baseline), optionally
  × T (Curie), normalized; time counts from the earliest spectrum in the tab (e.g. the dark spectrum). "Use this
  dark spectrum for all measurements" sets the background for a whole series at once and hides the dark spectrum
  itself in the figure (its switch in the list shows it again).
- **Thermal decay at constant heating rate** (port of the group's MATLAB script): intensity per spectrum as
  peak-to-peak, double integral or **Gaussian + line fitted to a feature** (e.g. the X feature at 487 mT), × T,
  field scaled to a reference frequency (e.g. 9.3 GHz) and a temperature correction (e.g. −1.5 K); then
  **E_a and A** from I(T) = exp(−A·∫exp(−E_a/RT)/β dT) with β from the mean temperature and time steps.
  Objective least squares (default; reliable 95 % interval with t quantile) or "as script" (√|r|, for comparison
  with old numbers – sensitive to the optimizer, its interval strongly underestimates the uncertainty). E_a and ln A are almost fully correlated.
- **Where:** card **Intensity and Kinetics**. The field **View** chooses what the figure
  shows: spectra, intensity against time, against temperature, Arrhenius or against the number. The fields below
  belong to the chosen view; the others are hidden.
- **Spin counting:** view "Spin counting (against concentration)" in the card **Intensity and Kinetics**.
  Measurements that carry a known concentration under "Selected spectrum" (**c (known)**, unit beside it) are the
  references: their double integral against the concentration gives the calibration, from three different
  concentrations as a least-squares line with intercept, with one or two as a line through the origin. The other
  visible measurements are samples whose spin concentration is read off the line and shown on the Results page, in
  the caption and in the methods text. References may be hidden in the list. There are no uncertainties and no
  corrections: all spectra must be recorded under the same conditions (same modulation, power, temperature, filling
  height, unsaturated); if modulation, power or temperature differ according to the files, a note appears. Only with
  the double integral, without I·T.
- **Isothermal decays and Arrhenius:** the view "Intensity against time" with **Fit decay** fits a first-order decay per
  temperature, I(t) = I₀·exp(−k·t) (least squares on the intensities, 95 % interval of k with the t quantile). A
  series consists of the measurements whose temperature **from the measurement file** agrees after rounding to 1 K;
  fitting starts at three spectra, otherwise a note appears. The results are listed per temperature in a table (Results tab). **Fit up to loss** restricts the fit to the start of
  each series (e.g. 15 %: until the intensity is 15 % below the first point). The view "Arrhenius" plots ln k
  against 1000/T and gives E_a and ln A from an unweighted straight-line fit, one point per temperature; a 95 %
  interval exists only from three temperatures on. The bars at the points are the intervals of k. Peak-to-peak
  underestimates k once the signal disappears in the noise; use the double integral or "Fit up to loss" then.
  The caption of these views says what is plotted (quantity, field window, normalization, temperatures) and gives only
  values of fits shown in the figure (k and half-life per temperature, E_a and A of a ramp, the Arrhenius line).
- **Export for EasySpin:** besides the figure, every measurement is written as a two-column text file (B in mT,
  intensity) in full resolution after dark spectrum, baseline and smoothing – without normalization or hidden
  ranges – with `%` header lines documenting frequency, temperature and processing (`load(...)` in MATLAB, ready
  for `esfit`). The intensity series is saved as `…_intensity.csv` (column `role`: reference, sample or measurement; x and y with units; the calibration line and the decay/Arrhenius fits as rows with parameter, value and interval).
- **Spin density and hyperfine couplings from a calculation:** card **Calculation (DFT)**: choose a
  Gaussian 16 output of an open-shell calculation (Mulliken spin populations and Fermi contact couplings are in every
  such output, the dipole couplings with `Prop=EPR`) and optionally a Molden or cube file of the same geometry for the
  surface. Spin density and SOMO are computed from a Molden file; a cube is shown as it is. Files with other atoms or
  coordinates (± 0.02 Å) and outputs of other programs are refused.
  **ORCA** outputs (`.out`) are read from ORCA 4.0–4.2, 5.0 and 6.0 (checked against real outputs) and 6.1 (read with
  the 6.0 layout, which the ORCA 6.1 documentation does not describe as changed; not yet checked against a real
  output, so both pages show a note and the values should be compared with the output). Other versions are refused
  with a message, as is a file whose nucleus lines or table headings do not match the layout exactly. The reader takes the spin populations from the last block "MULLIKEN ATOMIC CHARGES AND SPIN POPULATIONS", the
  couplings from the hyperfine block, which ORCA only prints with an `%eprnmr` block in the input, one line per element:

  ```
  %eprnmr
    Nuclei = all H {aiso, adip}
    Nuclei = all N {aiso, adip}
  end
  ```

  The isotropic coupling is A(FC) (Fermi contact, as in the Gaussian output), G from MHz with g_e. The dipole principal
  values come from A(SD) and only for nuclei without `aorb` (with `aorb` ORCA prints A(SD) in the axes of the total
  tensor, which are not its principal values). With several jobs in one output, the level of theory is taken from
  the job that printed the hyperfine block. Without `%eprnmr` only the spin densities are read; the page
  **Hyperfine** then says which input is missing. Nuclei ORCA prints nothing for stay empty. Molden files for the surface
  come from `orca_2mkl name -molden`, cube files from `orca_plot`.
  Page **Spin Density**: surface on the molecule and the spin population of every atom in percent of the sum over all
  atoms, with sign (all atoms add up to 100%). The figure shows values from the **Threshold** on, the table below
  lists all atoms and the sum.
  Page **Hyperfine**: calculated isotropic couplings at the nuclei. With an own S = ½ simulation the experimental
  value stands beside it:, card **Hyperfine Assignment**, select a group and click its
  nuclei in the figure (Shift + frame selects several, a second click releases a nucleus). Several nuclei of a group
  are averaged with their signs ("avg."); the values stand around the molecule, an arrow points to the nucleus, for
  nuclei at one common atom (methyl) to that atom. The figure gives absolute values like the experimental ones, with
  the chip **Signs** the signed values; the spin density figure shows whole percent. A number of nuclei different
  from the simulation is pointed out. Experimental values carry no sign. Unassigned nuclei appear individually, from
  the magnitude **From coupling** on and only for the elements under **Nuclei** (empty: the elements of the
  simulation, without a simulation all except C and O). The table gives the coupling of every nucleus in the chosen unit, with the chip
  **Dipole coupling** also the principal values of the dipole coupling; the CSV always contains MHz, G and the dipole values.
  Settings, card **Spin Density and Hyperfine**: surface (spin density, SOMO, none),
  isovalue, opacity, colours, threshold, unit (MHz, G, mT). Labels can be dragged and the molecule rotated; the view
  applies to both figures. Export and SI contain both figures, the caption names isovalue and level of theory.
  **Save EasySpin script …** (card **Hyperfine Assignment**) writes a start script for EasySpin `garlic` (isotropic
  solution spectrum, MATLAB `.m`): nuclei, numbers and couplings in MHz of the assigned groups (without assignment the
  nuclei shown individually in the figure), g from the fit of the S = ½ simulation and microwave frequency and field
  range from its measurement. Without a valid fit `Sys.g` stays a commented placeholder (garlic needs g, no value is
  guessed), likewise frequency and range without a measurement; the line width `Sys.lwpp` is always to be set. Only
  isotropic couplings, anisotropic tensors are not written. Export includes the script (`…_easyspin.m`, name
  reduced to letters, digits and underscores so MATLAB can run it, e.g. `S3_1_EPR_easyspin.m`).
- **Caption** (SI Text tab): "Couplings in" chooses the unit of the hyperfine couplings of the S = ½ fits (MHz with
  the fitted g, mT or G as splitting; G also applies to the methods text). The chip **Acquisition parameters** puts
  microwave frequency, modulation amplitude, power, number of scans and temperature from the measurement files into
  the caption ("Experimental conditions: …") – only what all shown measurements contain, with equal values (Bruker
  BES3T; text files do not contain these details).

**EPR tab, microwave frequency from the file name:** read are `9p40GHz`, numbers with at least three decimals (`-9p412345-`) and numbers from 8 upwards standing on their own (`-9p40`). Amounts such as `1p5mM` or `1p0eq` are not a frequency; a note names them.

**EPR tab, S = ½ fit:** When the measurement of a fit is removed, its numbers stay stored but are no longer listed in the table, caption and methods text. A field calibration from this fit still applies; a note says so.

## X-Ray tab

- Load one or more **CIF** files (button or drag & drop); each `data_` block with atoms becomes one entry (one
  column in the tables). Elucida reads the CIF itself (cell, coordinates, U_iso/U_ij, occupancy, PART, symmetry
  operations, `_geom_bond`/`_geom_angle`/`_geom_torsion`); no extra software needed.
- **ORTEP figure in the Mercury style:** shaded displacement ellipsoids at 50 % probability (adjustable), projected
  exactly, with the principal ellipses; black bonds, bold labels (draggable), H atoms as small shaded spheres. Further style (also in PDF/SVG/PNG and Word): flat Olex2 style. Single atoms (e.g. individual H) can be hidden and labels switched **per atom**
  (atom list, double-click on the atom, or **Shift + drag a box** for several atoms); label colour black or like the atom. **Drag to rotate**,
  right button to pan, mouse wheel to zoom; the view is stored per structure, **Reset view** goes back to the
  default orientation (least overlap of the atoms). Atom colours per element are freely selectable (Olex2
  colours by default).
- The molecule is **completed by symmetry** (e.g. a molecule on an inversion centre); generated atoms carry a
  superscript (C1ⁱ) and the operation is given as a footnote. **Disorder:** major part only (default), all parts or
  the minor part. Separate fragments (solvent, counter-ions) and H atoms can be hidden; **Hide solvent** / **Hide
  counterions** recognize common ones from the formula (THF, Et₂O, CH₂Cl₂, toluene …; OTf⁻, BF₄⁻, PF₆⁻, BArF⁻ …).
- **Wireframe** for bulky groups (e.g. Dipp): click the bond to the substituent (core atom first, e.g. N then
  C_ipso) and press **As wireframe** – everything behind it is drawn as thin lines in the element colours, without
  H atoms and labels. If the bond is part of a ring (spiro atom), the ring system behind the first atom is used. The
  start view avoids overlapping atoms; labels optionally for heteroatoms only.
- **Caption suggestion** (English), e.g. „… Displacement ellipsoids are drawn at the 50 % probability level;
  co-crystallised THF omitted, Dipp groups shown as wireframe without hydrogen atoms for clarity. …“, with the
  selected parameters and symmetry codes; copied with one click and written to `…_captions.txt` on export.
- **Click atoms** (the front-most one wins): 2 = distance, 3 = angle, 4 = torsion angle. Values with s.u. are taken
  **exactly from the CIF** (e.g. 1.392(3)); Elucida never estimates an s.u. itself. If a value is missing (torsion
  angles without `CONF`), it is calculated from the coordinates, shown **without** s.u. and marked – set `CONF` in
  Olex2/SHELXL and refine again to get torsion angles with s.u.
- **Tables for the SI:** crystal data and structure refinement (one column per compound; numbers exactly as in the
  CIF, space group in italics with subscripts, diff. peak/hole with a true minus sign; internal reference and CCDC
  number editable) and selected bond lengths, angles and torsion angles (same atom names side by side). **Copy**
  keeps italics and sub-/superscripts in Word; export also writes CSV and Excel. Table labels are in English
  (as usual for an SI).
- **Comparison with calculation**: under **Calculation** choose a geometry from the DFT tab or load
  an xyz file or ORCA/Gaussian output with **File …**. Atoms are assigned via the bond network only: same formula, same
  connectivity of the heavy atoms, same number of H on every heavy atom. If something does not match, the hint names it
  (formulas, differing atoms) and nothing is assigned – never by distance or order. If the crystal contains further
  molecules (solvent, counter-ions) or disorder, choose the part that corresponds to the calculation under **Fragment**,
  or one part under Display → Disorder. With several equivalent assignments (symmetry) the one with the smallest
  heavy-atom RMSD after superposition is used; if equally good assignments give different values, the hint names the
  parameters. The **Assignment** (CIF label ↔ number and element in the calculation file) is stored with the compound.
  The parameter table gets the calculated column (header = level of theory, "calc." for a bare xyz; bond lengths with 3,
  angles with 1 decimal, no s.u.), optionally a **Δ column** (calc. − X-ray); the same in Excel/CSV and Word, with a note
  on the geometry (gas phase or solvated, as stated by the calculation) and the RMSD. With a calculation, the values
  are always given in the table, not in the caption.
- Export: one figure per structure (PDF/SVG vector, PNG) plus `…_crystal_data.csv`, `…_parameters.csv`,
  `…_contacts.csv` (packing) and `…_tables.xlsx`. The label size can be set per tab and the **background** chosen (white, transparent, colour; also
  for Word).
- **Packing** (card): "Figure: Packing (unit cell)" shows the unit cell with its content –
  whole molecules whose centroid lies in the cell, or all molecules with at least one atom in it – viewed along *a*,
  *b* or *c*; rotating with the mouse switches to "Freely rotated". Cell edges and the axes *a*, *b*, *c* are drawn (the
  axis pointing at the viewer stays unlabelled). H atoms on/off, ellipsoid style, colours and background as in the
  molecule figure. **Distances in the Packing** suggests, per molecule pair, the shortest contact
  below the sum of the van der Waals radii (Bondi 1964; elements without a Bondi radius are not suggested) plus the
  tolerance, centroid distances of planar 5- to 7-membered rings (Cg···Cg up to the given value, with slip) and
  interplanar distances only for parallel rings (within "Parallel up to"; otherwise the angle). Turn on the switch of a row to show it
  as a dashed line with its value, or pick two atoms of different molecules in the packing figure and press "Two
  picked atoms". The page **Distances** lists the shown distances with symmetry codes; the caption names view,
  rule and distances (more than eight go into a table). With "In the SI (Word)" the packing figure follows the
  molecule figure in the SI and in the export (`…_packing`). Distances are calculated from the coordinates and carry
  no s.u.
- **Powder pattern (PXRD)** (card, page "PXRD"): calculates the powder pattern of the selected
  structure – a calculation from the structure, **not a Rietveld fit**. Reflection positions from the cell, intensities
  |F|²·Lp of every single reflection (so the multiplicity is included), F from all atoms of the unit cell (symmetry
  operations of the CIF, occupancies of disordered parts, isotropic or anisotropic displacement parameters), atomic
  scattering factors from the International Tables Vol. C (Cromer–Mann coefficients), no anomalous dispersion;
  Lorentz-polarization factor for Bragg–Brentano without monochromator. **Radiation** Cu (default), Mo, Co, Fe, Cr or Ag
  Kα; **Kα2** (half intensity) on/off; profile **pseudo-Voigt** with the given **FWHM** (° 2θ) and Lorentz fraction η;
  **range** 2θ (auto = range of the measurement). Load a **measured** pattern as `.xy`/`.xye` or another text file
  (first column 2θ in degrees, second intensity). Nothing is fitted: the calculated pattern is scaled to its strongest
  maximum, and a **zero point** that you enter shifts the calculated reflections (the measurement stays unchanged).
  The card names the temperature of the structure determination: a powder measured at room temperature usually shows
  the reflections at slightly lower 2θ (cell expansion), and preferred orientation changes intensities – neither is
  corrected. **PXRD Figure**: measured above and calculated below, or overlaid; reflection ticks (Kα1),
  colours, "In the SI (Word)" (figure, caption and a methods sentence with the source of the scattering factors after
  the packing figure; export `…_pxrd` with a CSV of the reflections and of the calculated pattern).
- **Aromaticity (HOMA)** (card, page **HOMA**): HOMA per planar 5- to 7-membered ring from the
  bond lengths of the atomic coordinates, HOMA = 1 − (1/*n*) Σ α (*R*opt − *R*i)² with *R*opt and α per bond type from
  Krygowski (J. Chem. Inf. Comput. Sci. 1993; CC, CN, CO, CP, CS, NN, NO) or, selectable, HOMAc (Arpa, Stafström,
  Durbeej, J. Org. Chem. 2025; CC, CN, NN, CO only). For rings with a single bond type the table also gives EN and GEO
  (HOMA = 1 − EN − GEO, Krygowski & Cyrański 1996). A ring with a bond type without literature parameters (e.g. C–B,
  C–Si, metal) gets no value but the note which bond is missing. No s.u. is given for HOMA. "Values in figure" puts
  the value at the ring centre (drag it like a label); "Into the SI" adds the table with the formula and the
  citations to the SI and always a `…_HOMA.csv` to the export (the SI pill only governs Word).

## DFT tab

- Load **xyz** files (also trajectories; the last frame is shown) or **ORCA** 6 and 7.0 outputs (`.out`) and **Gaussian**
  (`.log`). Files written by a PowerShell redirect (UTF-16) are recognized. Styles: Mercury, Olex2, **ball and stick like the ORCA
  manual**, **IboView** and a **line drawing** (white balls, hollow sticks, as in classic journal figures); mouse as in the X-Ray tab.
- **Measure and align** as in the X-Ray tab: click 2/3/4 atoms for distance, angle or dihedral (values from the
  geometry, 3 or 1 decimals); bond pointing down/up/left/right, plane face-on, step rotation, flip, ChemDraw template.
- **Renumber:** press **Number atoms** and click the atoms in the desired order; **Apply** puts them in front, the
  remaining atoms keep their order (optionally H atoms right after their atom). **Save xyz** writes a new file with the
  lines unchanged (only reordered); the loaded file is never overwritten. Counting from 0 (ORCA) can be shown. Atom
  radius and bond thickness also apply in the ball-and-stick styles (relative to the default); the background is
  selectable as in the X-Ray tab.
- **Like template:** takes over the numbering of another geometry in the tab or of a crystal structure in the X-Ray
  tab (then with the CIF atom names, e.g. C1, H3A). Heavy atoms are matched by connectivity, symmetric molecules by
  the smallest deviation after superposition; an equally good alternative is reported with the atoms concerned, H
  atoms follow their neighbour atom.
- **Charges** (page beside the figure): atomic charges and, where printed, spin populations of the selected
  calculation – ORCA Mulliken and Löwdin, Gaussian Mulliken (last block = final geometry), one column per scheme
  present, atoms in the numbering of the tab, three decimals. **Include in SI** adds the table to the SI export; the
  export writes `…_charges.csv` with all printed digits. Hirshfeld is not read yet (no checked output).
- **SI Text** (card "Calculation for the SI"; ORCA, Gaussian): name, figure, charge/multiplicity/point group, Cartesian coordinates
  and E_el/H/G (ZPE column optional), optionally the input line (per structure or once as "Computational details"),
  the convergence table of the last cycle and the frequency result. All values exactly as in the output. The program
  warns about aborted runs, non-converged optimizations and imaginary frequencies; with CPCM only the dielectric
  contribution is given (a solvation energy needs the gas-phase calculation). **Copy**, **Save Word** (two
  columns) or via the SI section.
- **Energy Table** (page; data required by ACS, Org. Lett. and Angew. Chem.): per calculation N_imag, E_el, nuclear
  repulsion E_nuc, H, G, thermal correction H_corr and entropy correction −TS in Hartree, exactly as in the output; a
  value the output does not print stays a dash (ORCA: no H correction; Gaussian: no −TS in Hartree). Below, the program
  with its version. In the app, energies and corrections are two tables one below the other; the tile "Input" in
  the tab row counts the input files present. The table goes into the Word SI (full width) and the export (`…_energies.csv`). **All as xyz** and
  the export write all structures into **one** xyz file (`…_structures.xyz`, name and E_el in the comment line) – ACS
  accepts coordinates only machine-readable, not as a table in the SI; the data package contains it as
  `DFT/structures.xyz`. An input file with the same name next to an output (`.inp`, `.gjf`, `.com`) is copied along and
  goes into the data package; if it is missing, the page says so.
- **Isosurface like IboView:** threshold type "Density" (fraction of |ψ|², default 80%) or "Absolute" (±ψ, default
  0.01), decimals and step as in IboView.
- **Orbital overview:** orient the molecule in the single view, then choose "Orbital overview" in the Orbitals topic: all
  orbitals of a range in one figure, each in exactly this view, size, surface and colour. The range is relative (HOMO−3 to
  LUMO+3) or by number; single orbitals can be left out and their sign inverted. Columns, order, width and the lines below
  (HOMO/LUMO, number, energy, occupation) can be set, α and β are kept apart. The calculation runs in the background, "Cancel"
  stops it. It needs a Molden file; without one the loaded cube files are shown, which give no energy or occupation. The
  export writes the figure as SVG, PDF, PNG or PPTX (orbitals as embedded images), with "Also one SVG each" additionally every
  orbital as a file of its own, all the same size. In the SI the caption gives the range, the isovalue or density fraction and,
  if the output is loaded, the method. There it is arranged anew for the A4 page (columns from the text width, text never scaled down)
  and, if it does not fit on one page, split between two rows ("Figure S1 (continued)"); columns and width set in the tab apply to the image export only.
  **Active space** (multireference): shows all active orbitals with their occupation from the file. The ORCA output of the same geometry says
  which ones are active, otherwise the fractional occupations of the Molden file; active orbitals with exactly 2 or 0 electrons are then
  missing. With state-averaged CASSCF, orbitals and occupations belong to the averaged density. The caption names the calculated
  states only if the output lists them completely; Elucida does not read averaging and weights, add them to the text by hand.
- **Energy profile:** an energy profile compares several compounds and therefore belongs to a reaction path of the
  project (Computational Chemistry, see above); it can be edited only there, the page no longer exists in the DFT tab of a
  compound (profile data saved there earlier stay in the project file). Species = the opt/freq calculations, each with label, step
  and path(s) A, B …; optional **single points** (e.g. DLPNO-CCSD(T)), matched by identical atoms and coordinates (never by
  file name): G = E(SP) + (G − E_el). Levels with dashed connectors, ΔG/ΔH/ΔE in kcal mol⁻¹ (under **Unit** also kJ mol⁻¹ or eV, converted for figure, axis
  and caption) with one decimal, caption
  "… calculated at the <single point>//<geometry> level of theory".
  **Multireference levels** (ORCA 6 CASSCF/NEVPT2/SORCI, as single point or as the calculation itself): the fields
  **Method** and **State** below the table choose which state energy the level shows (default: the highest level of
  theory in the file, NEVPT2 before CASSCF, root 0). Only the total electronic energy of that state is used; G and H
  add the thermal correction of the level's own frequency calculation. Without one, the level shows its electronic
  energy, with a note and a sentence in the caption. The caption names method and root.
  **IRC** (ORCA): output + `<name>_IRC_Full_trj.xyz`, x = reaction coordinate in Å (sum of the Cartesian displacements, not mass-weighted; TS = 0) or a bond length, several
  IRCs in a row, barriers at the transition state.
- **NICS** (page): Gaussian NMR outputs with ghost atoms (Bq, e.g. from py.Aroma): NICS and NICSzz (along the ring-plane
  normal) per point, average above/below; scans as a curve over the path length (NICS black, NICSzz red). The caption
  describes the scan from the ghost-atom coordinates: parallel to the molecular plane at a height, along the plane
  normal (height range), or neutrally "along the scan path".
  **3D NICS:** if the ghost atoms lie on a regular grid (from 200 Bq per file, also spread over several partial
  calculations such as `…_3D_NICS_0001.log` to `…_0016.log`), the page joins all parts into one grid and shows the
  molecule as a ball-and-stick model with two isosurfaces: deshielded (default +5 ppm, red) and shielded (default
  −15 ppm, blue, translucent); each surface has its own opacity. The files are listed on the left in the card **NICS Calculations**, isovalues, colours and opacity in
  the card **NICS Figure**; the figure on the right can be rotated. If a partial
  calculation is missing or the geometries differ, the grid is refused and the number of points is given. With a scan
  and a grid loaded, "Figure" in that card selects what the page shows; export and SI contain both. The export also writes the
  grid as a cube file (NICS in ppm).
- **ACID** (page): isosurface of the anisotropy of the induced current density (ACID, Herges/Geuenich) on the
  ball-and-stick model, with the current density arrows of the AICD program. Elucida computes none of it.
  **Procedure:** a Gaussian NMR calculation with `NMR=CSGT IOp(10/93=1)` (all orbitals) or `IOp(10/93=2)` (selected
  orbitals), which makes Gaussian write the auxiliary file `….txt`; then AICD with POV-Ray input, e.g.
  `AICD --povrayinput -c -m 2 -s -b 0 0 1 calc.log` (`-m 2`/`4`: with arrows, `-b`: magnetic field direction, `-l`:
  isovalue, `-p`: grid points, `-s`: smoothed surface, `--maxarrowlength`: leave out long arrows). The resulting folder
  `<name>.d` contains `Isoober.inc` (surface, arrows, magnetic field, command line) and `Molekuel.inc` (atoms).
  **Loading:** in the card **ACID Calculation** add `Isoober.inc`; `Molekuel.inc` from the same folder
  comes along. Add the Gaussian output of the CSGT calculation (method and basis set for the caption; `IOp(10/93=2)`
  appears as "considering only the selected orbitals") and the "Geometry method" as for NICS. Only the layout that
  AICD 3.0.4 writes with a smoothed surface is read (mesh of `smooth_triangle`, arrows as cylinder + cone); other files
  are refused. The isovalue is taken from the command line in the file, and only if the magnetic field direction given
  there matches the field arrow; otherwise the caption leaves it out.
  **Display:** card **ACID Figure** (colour, default yellow, and opacity of the surface) and card **ACID Arrows**
  (arrows on/off and size, scaled about their start; arrow density = share of the arrows shown, thinned out, nothing
  recomputed; colours of shaft, head and field arrow; "Magnetic field B" shows the direction of B in the current view at
  the bottom left, as an arrow or as a circle with a dot (towards the viewer) or a cross (away from the viewer)).
  Reading: with B pointing towards the viewer, a diatropic ring current runs clockwise, a paratropic one
  anticlockwise. Elucida does not classify it.
  **Cube instead of AICD:** a Gaussian cube with the ACID scalar field (e.g. from another program) gives the surface
  alone, without arrows; isovalue (default 0.045), colour and opacity in the card ACID Figure. A cube with negative
  values (orbital, spin density) is refused. With AICD files loaded, the page shows those.
  Export and SI contain the figure with isovalue, level of theory and the references of the ACID method.

- **Multireference (ORCA 6):** CASSCF, SC-NEVPT2, QD-SC-NEVPT2 and SORCI results are offered per block, with energies,
  configuration weights and occupations as printed. The SI takes a block only on explicit choice. ΔE_ST between a chosen
  singlet and triplet of the same block, with the equation shown. The diradical indicator is y₀ = n(LUNO), and only for
  natural orbitals of one converged singlet state. Incomplete or aborted outputs are flagged. In the TD-DFT tab, MR spectra
  are selectable by method and block; SORCI only when the output prints an absorption table for the final (DDCI3) step
  (transition energies and oscillator strengths as printed, nothing derived).

- **Aromaticity (HOMA):** as in the X-ray tab, from the calculated geometry. If the NICS page holds a calculation of
  the same geometry with ghost atoms above a ring centre, NICS(0), NICS(1) and NICS(1)zz of that ring stand in the
  same row (mean of both sides).
- **NBO** (page): ORCA 6 output with an NBO 7.0 analysis (`! … NBO` and a `%nbo` block with `NBOKEYLIST`). What is
  shown depends on the keywords: NPA and the NBO list always, E(2) with the default second-order analysis, the NRT
  sub-pages with `NRT`, drawn resonance structures with `NRTCML` (the file `<FILE>-nrt.cml` must lie next to the
  output; it is copied into the compound). Load the files in the card **NBO Calculations**; labels,
  threshold, decimals, elements, colours, the E(2) threshold and the number of drawn structures are set in **NBO
  Display**. The page shows the figure (natural charges at the atoms, total NRT bond orders at the bonds,
  bonds to H only with "Label H"), the resonance structures, NPA, NBO list (without CR/RY), E(2) (largest first), NRT
  (weights with the changes against RS 1, bond orders from the threshold), Wiberg and the SI text. **Wiberg bond
  indices** need `BNDIDX` in the NBOKEYLIST (e.g. `NBOKEYLIST = "$NBO NBO BNDIDX NRT NRTCML $END"`): then "Bonds" offers
  "Wiberg index (NBO, NAO basis)", the sub-page "Wiberg" lists the bonds from the threshold and the totals by atom, the
  CSV holds the full matrix. Not read: open-shell analyses, other NBO versions and Gaussian/GENNBO outputs (refused with
  a message). Neither the NRT bond orders nor the NBO Wiberg indices are the IAO Wiberg bond orders that the orbital
  view computes from a Molden file. "Reset display" also resets the NBO display (files, the thresholds of the tables and the spin of the Wiberg
  table stay).
  **Open shell** (doublets, e.g. radical cations): the NPA table gets the column "Spin density (NPA)", "Atoms" offers
  "Natural spin density (NPA)" (with sign), and the field "Spin" (total/α/β) chooses which part NBO, E(2) and Wiberg
  show (NBO list and E(2) exist per spin only; "Total" lists α and β one below the other). Not read: NRT of open-shell
  runs, multiplicity 3 and higher.

- **Composite energies** (under “⋯”, in a reaction path under “⋯”): choose an equation, “single point + thermal correction” or additionally “solution minus gas phase”, then load the single-point outputs. Each file is assigned by geometry, solvent and method; the assignment can be changed per calculation. Own terms (numbers entered by hand) need a name and an origin and are marked everywhere. Checked are atoms, geometry, charge, multiplicity, the same method per term and solvent counted twice. A difference is called ΔG_solv only if the solution calculation uses SMD. In the profile, choose the composite energy under “Energy”.
- **Reference and sums:** “Reference” sets the level with the value 0. “Summand” and “Count” turn a level into the sum of several calculations. Atoms and charge must be equal along the whole path; if the number of particles changes, the caption states the standard state.

After changing the isovalue or fraction, the previous surface stays until the new one is ready; “Cancel” keeps it and says so below the selection.

## Cluster connection

In the project under **Computational Chemistry**, the cluster view sits next to the reaction paths and shows running and finished
calculations. With a path open, the status card in the path list (☰) leads there. The connection is not tied to one cluster: it works with any Linux server you can log in to with an
SSH key.

**Requirements**

- Server: Linux, login with an SSH key. A second factor on every login does not work, because Elucida checks in the background.
- Job list: Slurm with `squeue` and `sacct`. Without Slurm (or without accounting) the check reports an error. **Show folder** and
  **Fetch results** still work, you then enter the folder by hand.
- Your computer: OpenSSH. macOS and Linux include it, on Windows 10/11 it is an optional feature ("OpenSSH Client"). Elucida does not
  use PuTTY or Pageant, a PuTTY key (`.ppk`) must be converted to the OpenSSH format first.

**One-time setup**

1. Create a key if you have none (with a passphrase):

   ```bash
   ssh-keygen -t ed25519
   ```

2. Add the **public** key (`~/.ssh/id_ed25519.pub`) on the server the way your computing centre asks for: through its portal or
   application form, otherwise with `ssh-copy-id user@host`. The private key stays on your computer.
3. Log in once in a terminal and confirm the server's fingerprint. Elucida never accepts an unknown server by itself.

   ```bash
   ssh user@host
   ```

4. Load the key into the agent so that no passphrase is asked for:
   - macOS: `ssh-add --apple-use-keychain ~/.ssh/id_ed25519`, and so that this survives a restart, in `~/.ssh/config`:

     ```
     Host *
       UseKeychain yes
       AddKeysToAgent yes
     ```

   - Windows: PowerShell as administrator, then `ssh-add` as your normal user:

     ```powershell
     Get-Service ssh-agent | Set-Service -StartupType Automatic
     Start-Service ssh-agent
     ```

   - Linux: `ssh-add` in the desktop session you start Elucida from.
5. Check. If this prints two Slurm versions without asking anything, it also works from Elucida:

   ```bash
   ssh -o BatchMode=yes user@host "squeue --version && sacct --version"
   ```

6. In Elucida, open the cluster view and enter host and user under **Access**. If the server needs a VPN, the VPN must be running.

The host can also be a name from `~/.ssh/config`, which then holds for example `Port`, `IdentityFile` or `ProxyJump`.

**Use**

While the app is open it checks every 2 minutes (Windows: every 15 minutes) and reports finished jobs, in other tabs too. **Refresh** checks at once. When Elucida is not in the foreground,
a system notification follows (can be turned off under **Access**). Pick a job, tick files, choose the **Target** (compound or
reaction path), **Fetch results**: outputs and xyz are added there as calculations, everything else goes to `data/dft`. `.gbw` and
`.hess` are not offered.

**What Elucida may do**

Elucida only calls your system's `ssh` and reads neither keys nor passwords. On the server it runs only `squeue`, `sacct`, `find` and
`cat`: jobs cannot be started or cancelled, and there are no free commands. Host, user and folder stay in the local settings, never
in the project. On macOS and Linux the connection stays open for 3 minutes after the last check (`~/.ssh/elucida-…`), which spares
the login node. On Windows every check is a new login, hence the longer interval. `sacct` only runs at start, on **Refresh** and when the job list changes.

**If it does not work**

The message from `ssh` is shown at the bottom of the cluster view. If the server refuses the login, Elucida pauses the automatic
checks, because some computing centres block an IP after a few failed attempts. After fixing it, continue with **Refresh**.

| Message | Cause and fix |
|---|---|
| `Host key verification failed` | Server not confirmed yet: step 3. If its key changed, ask the computing centre first, then `ssh-keygen -R host`. |
| `Permission denied (publickey)` | Key not in the agent (`ssh-add -l` does not list it: step 4) or not added on the server. |
| Timeout, `Could not resolve hostname` | Server not reachable: check VPN or network. |
| `command not found` for `squeue` or `sacct` | No Slurm on the server: enter the folder by hand. |
| Files missing while the job runs | The job works in a local folder of the compute node (`/scratch`). Elucida only sees shared folders, so results appear once the job has copied them back. |
| `find: -printf …` | No GNU `find` on the server, so it is not a Linux system. |

## Other tab

Figures from other programs (PDF, SVG, PNG) go into the SI **unchanged**: each with a caption and a chapter – an
existing SI chapter or a heading of your own (in the full SI an own chapter at the end). The aspect ratio is kept, two
figures per page like all others; not in the data package.

## Appearance

The program follows the system's light or dark mode; **Format → Appearance** switches to light or dark permanently, as
does the moon/sun button in the toolbar (the icon shows the current state). The switch recolours the open window
in place instead of rebuilding it.
**Layout of a tab:** at the top are the measurements as chips and **+ Files**, to the right the most important results and the switch **Figure · Results · SI Text**. The figure is in the middle, below it a bar with topics; the chosen topic opens as a card on the right. Pages with a single topic have no bar: the commands of **⋯** are at the bottom of the card, and the button next to the switch opens a closed card again. A click on an element in the figure leads to its setting, rarely used things are under **⋯**, including **Presets** and **Reset**. **Export** is at the top right. Where this manual names a card, it means the matching topic or card. Lists can be reordered by dragging a row. **SI Text** holds the caption and the methods text, ready to copy. Quantities are typeset properly: symbols in italics, indices as subscripts, units upright with negative exponents (mg mL⁻¹, mV s⁻¹). Ranges that show **“Auto”** cover all data; an entry sets your own limits, a cleared field switches back to automatic.
**Help → Log…** shows all messages. The caption is under **SI Text**; export is at the top right or with **Ctrl+E**. **Presets** (under **⋯**) saves a tab's display for
other compounds (without files, analysis and caption; older presets, too, change only the display when loaded). The figures are not affected by the theme.

**⋯ → Reset → Clear Tab (Data and Settings)** removes all loaded files from the tab and resets its settings to defaults,
like a new tab; the files stay in the compound folder, and Undo (Ctrl+Z) brings everything back in one step. In Synthesis
and NMR it is the only entry. In the tab **Compound** it clears everything except the name (formula, molar mass,
structure, melting point, purity …); formula and structure are then missing in every tab, ε series keep their molar mass.
The drawing editor (structure, in Synthesis the scheme) then opens a new empty drawing; the previous file stays unchanged
in `structures/`, and Undo shows it again.

**Format → Interface Size** (100–150 %, on this computer only) applies after a restart. **Restart Now** in the notice saves,
restarts Elucida and opens the same compound in the same tab again, on the project page the project, on the overview the
overview (an open comparison or reaction path does not come back).

**Format → 3D views on the graphics card** (on by default, this computer only): the graphics card renders orbital
surfaces (DFT, NTO, 3D NICS, EPR spin density, ACID from a cube) in the preview; while rotating and zooming it also draws the
atoms in the IboView style and the ball-and-stick model. The image stays sharp; only if it would stutter, the resolution drops
in small steps, and it is full again as soon as you release. Export, SI, Word and the thumbnails in the Export tab never use the graphics card (same
pixels on every computer). If the graphics card does not work, Elucida renders without it (reason in the log); if a start
breaks off while setting it up, it stays off on this computer until it is switched on here again.

**Canvas dark / Canvas light** in the toolbar (moon = dark, sun = light; also Format → Canvas) switches; dark shows all plots, previews and editors on pure black. Hues stay (red stays
red), dark colours are lightened so that they remain legible. Photos (cuvette photo, fluorescence photos) keep their colours in the preview; axes, text, curves and structures
follow the dark canvas. Molecules, orbitals and isosurfaces keep their colours and lighting. This changes the screen only, never exports, stored files or the SI.

**Keyboard.** Tab and Shift+Tab move from element to element. The arrow keys select within switches, tables and the tiles under “Export”. Ctrl+Left or Ctrl+Right reorders the selected measurement, F6 goes to a message, Esc closes the card. All shortcuts are listed under Help > Mouse and Keyboard Shortcuts.

**Curve colours.** Format > Curve Colours > “Checked for Colour Vision Deficiency” applies to new curves of this compound. “Apply to Existing Curves” also changes the existing ones; colours you picked yourself stay. Undo reverts it. Once all eight colours are taken, the next curve in the TD-DFT tab and in comparisons gets a different line style.

**High contrast.** Format > Appearance > “high contrast” makes text and borders much stronger, light or dark as in the system.

**Moving elements without the mouse.** Press Tab until the figure is selected. Page Down selects the next element, the arrow keys move it, with Shift in large steps. Enter opens its card. “Text” shows the same position as numbers (x and y in percent of the axes); choosing the position automatically reverts it. “Add Text” puts your own text into the figure.

**Selecting atoms by name (X-Ray, DFT).** Under “Measure”, type two names into “Atoms” for a distance, three for an angle or four for a torsion, for example “C1, N2”.

- Range and step apply to the quantity shown. mT/G and time units are converted; other quantities remember their own range.
- At most 50 ticks per axis; a smaller step is refused with a note.
- Moved elements stay in place when the figure size changes. “Reset layout” arranges them automatically again.

Files from about 1.5 MB load in the background; a notice shows what is running, with “Cancel”. For Molden files the molecule appears first, then the orbital, then the bond orders (until then bonds are drawn by distance). Select a cancelled orbital again to compute it. If you open another compound first, drop the file again. Atom labels start hidden with an orbital and from 100 atoms on (preview only). To move a label, click it (orange), then drag; dragging over an unselected label rotates. Convert ORCA `.gbw` files in their folder with `orca_2mkl name -molden`, then drop `name.molden.input`. With fractional occupations (CASSCF) the list shows the occupation n instead of HOMO/LUMO.

## Figure size for Word

Under "Plot" → "Size":

- **Word: half A4 page (16 × 11 cm)** (default). The figure is built at exactly this size, with fonts,
  lines and layout scaled to match. Two figures with one-line captions fit on one A4 page with
  Word's default margins.
- **Custom:** width and height in cm, e.g. if your template uses different margins.
- **Standard:** larger format, tightly cropped.

In Word: Insert → Pictures → choose the SVG, then right-click → Insert Caption.
SVG works in Word 2019, 2021 and Microsoft 365. For older versions use the PNG (600 dpi).

In PDF and SVG the structure remains vector graphics. Text in the SVG is stored as paths, so it
looks identical everywhere but cannot be edited in Word.

**Second x axis:** topic “Axes”, x axis: “Second axis” shows energy (eV) or wavenumber (10³ cm⁻¹) at the top. Intensities do not change.

## Fonts and frames

Topic **Font** in every tab with a figure (Format → "Fonts and
frames…" shows it in the open tab). Every change applies at once to **all tabs** (default); with the chip **This Tab
Only** the tab gets its own format (starts as a copy of the default; deselected, the default applies again). Everything
is saved with the compound and can be undone; the card shows only what the tab has in its figure (e.g. no symbol font in
CV, no frames in X-Ray). **Reset to defaults** restores the defaults:

- **Text font** and **symbol font**. By default λ and ε are set in the symbol font (Times New Roman),
  as in Origin; this can be switched off.
- **Band labels:** font size (automatic by default), bold, italic, colour.
- **Axis title size**, **Tick label size** and **Legend size** in pt (empty = "Automatic", derived from the figure size);
  in preview, export and Word SI; the ε inset keeps its own sizes. In X-Ray (PXRD only) and DFT (IRC, NICS scan) they apply to those figures.
- **Lines** (in tabs with curves the card is called "Fonts and Lines", with colours below "Fonts, Lines and Colours"): **Curve width** as a factor on all
  curves and **Axis lines** (axes, frame, ticks in pt, "Auto" = as drawn); like the fonts for all tabs or with "This
  Tab Only"; applies to preview, export and Word. Not in X-ray, DFT and Other.
- **Colours** (per figure, only fixed colours without a measurement list): SEC start/end, H-Cell charge/discharge/CE,
  HRMS measured/calculated, EPR fit curves. Colours per measurement stay in the measurement lists. A colour button
  without effect in the figure shown (e.g. H-Cell with several measurements, HRMS without isotope pattern) is greyed
  out; its tooltip gives the reason.
- **Frames:** closed frame around the plot (top and right too; default since 1.24, like the Origin figures) and a
  rounded frame around the chemical structure.

## Figure labels

Topic **Text**, card **Figure Labels** (UV-Vis (ε) per series, TD-DFT, kinetics, fluorescence, HRMS, IR + EA,
CV, SEC, H-Cell, EPR, own NMR spectra (1D and 2D: axis titles, spectrum title; trace names keep their own field), CV stack and spectra of a comparison, the energy profile with its y axis). Fixed texts of a figure (axis titles, secondary axes, legend, colour scale, inset heads and axes, table heads) are rows of the table, too. The table lists the labels of the figure shown:

- **Switch** = label shown in the figure. Switched off, only the label is missing from the figure (and from every export);
  table, SI line, Excel and methods text keep the value. This differs from a deselected band in the ε tab or in IR,
  which also leaves the SI line.
- **Own text:** select a row and change the text in the field below with the text editor (buttons bold, italic, subscript,
  superscript, Ω for Greek letters and special characters; no syntax). For axis titles, legend and other fixed texts the
  field already holds the shown text with its formatting; the figure then shows exactly the field; Greek letters
  follow the setting “λ, ε in symbol font” (Fonts and Frames). It applies 0.6 s after the last change and when leaving the field; a typed `$` stays a `$`.
  Subscripts and superscripts stay upright, only text you made italic is italic. Empty or equal to the automatic text = no own text. Own texts
  are orange in the table; the tooltip shows the automatic text.
- **Number changed:** if the label carries a number and the own text differs, the preview shows "Label … differs from
  the table/SI". Table, SI, Excel and caption always use the computed values.
- **Right-click a label** in the preview: Edit text (shows the card), Hide in figure, Reset.
- **Reset** / **Reset all:** automatic text, shown again; **Reset all** acts on the view shown only. "Defaults" and templates leave own texts alone; every change
  is one undo step.
- Own texts belong to the label: for bands, peaks and masses (ε, SEC, IR, HRMS) to its value – if it changes
  (baseline, peak search), the old text no longer matches a label and is not used. For CV pairs, H-Cell cycles and the
  fluorescence maxima the text stays and the hint under the preview shows the difference; EPR labels belong to name
  and position from the field "Labels".
- **Own labels:** right-click an empty spot of the preview → **Add Label Here**. The new label appears in the table,
  its text in the field below; drag to move it (the position holds for every export size), right-click it for Edit
  text, Hide in figure and Remove Label; **Reset** removes the selected own label, **Remove Own Labels** all of them.
  Own labels are in every export (PDF/SVG/PNG, Word, PowerPoint, Copy Figure), never in the caption or methods text;
  automatic labels keep clear of them. Adding, text, moving and removing are one undo step each. Own labels belong to
  the view shown (e.g. H-Cell capacity or potential, IR or Raman); the SEC heatmap has no labels.

## Notes on CDXML

- Exact ChemDraw appearance: put an SVG/PDF/PNG export with the same name next to the CDXML (see
  above). It is only used while it is not older than the CDXML – after editing in ChemDraw an old export would show the
  old drawing, so Elucida then draws from the CDXML and says so (export again for the exact picture). Otherwise Elucida draws the structure itself from the CDXML coordinates: bonds, labels as written
  (abbreviations such as TMS or Dipp stay), arrows and texts of reaction schemes; the font is Helvetica (same metrics
  as Arial). Only if the file contains something this drawing cannot show (embedded pictures, brackets, curved
  arrows …) RDKit redraws it, with a note.
- Molar mass = sum of all fragments (counter-ions are included).
- If abbreviations such as Dipp or Mes cannot be resolved, **no** molar mass is set and a warning is
  shown. Please enter it by hand in that case.
- Structures are read from `.cdxml` (save binary `.cdx` files as `.cdxml` in ChemDraw); a `.cdx` next to a synthesis scheme is only used for the editable object in Word.

## Supported data

| Tab | Files |
|---|---|
| Compound, structures | ChemDraw **CDXML** (formula and molar mass), with an SVG/PDF/PNG export of the same name for the exact ChemDraw drawing; photos as HEIC, JPG, PNG |
| Synthesis | Scheme as CDXML (+ SVG/PDF), **.cdx** next to it for an editable ChemDraw object in Word, **.emf** for a sharp preview |
| NMR | MestReNova **SVG** or **EMF** exports, MNova report (text), **TopSpin** experiments/datasets (folder), **.mnova** documents |
| IR + EA | Bruker **OPUS** (`.0`, `.1` …) and the OPUS **PDF** with peak labels; Raman as a text file (two columns) |
| HRMS | Report of the mass-spectrometry department (**.docx** or **PDF**), Bruker raw data (**.d** with analysis.baf) |
| UV-Vis (ε) | **Cary** CSV/TXT exports, Cary WinUV **.DSW/.BSW** (parser from [parseuv](https://pypi.org/project/parseuv/)); several files form one data set |
| TD-DFT | The UV-Vis formats above, TD-DFT outputs of **ORCA** (4–6, incl. SOC) and **Gaussian**, SEC series |
| Fluorescence | Cary **Eclipse** CSV and .FBSW (excitation wavelength from the metadata) |
| CV, SEC | **Gamry** .DTA; SEC spectra from **B&W Tek BWSpec** |
| EPR | Bruker **BES3T** (.dsc/.DTA, also 2D), Magnettech MS400 text, **EasySpin** simulations |
| X-Ray | **CIF** (Olex2/SHELXL, CCDC; several `data_` blocks per file); measured powder patterns as `.xy`/`.xye`/text (2θ, intensity) |
| DFT | **xyz** (also trajectories), **ORCA** 6 and 7.0 outputs (`.out`, also UTF-16), **Gaussian** `.log`, orbitals from **Molden** and **cube** files |

## Troubleshooting

- **Crash:** the details are written to `crash.log`:
  - Windows: `%LOCALAPPDATA%\Elucida`
  - macOS: `~/Library/Application Support/Elucida`
  - Linux: `~/.local/share/Elucida`

  (up to version 1.25 the folder was called `Spectravolt`, up to 1.15 `UVVisTool`; it is renamed automatically on the
  first start)
- **Self-test:** `Elucida --selftest <folder>` checks all tabs (reading, analysis, figures, SI and data export),
  and writes `selftest_report.txt`.

---

## For maintainers: building and releasing

The apps are built by GitHub Actions (`.github/workflows/build.yml`) for Windows, macOS and Linux.
After each build the finished app runs a self-test on every system.

**New version via the web interface:**

1. Upload the changed files: "Add file" → "Upload files" → "Commit changes".
2. Click **Releases** → "Create a new release" → "Choose a tag" and type e.g. `v1.0.0` → "Create new tag" → "Publish release".
3. After about 20–40 minutes the three app files are attached to the release.

**Test build without a release:** Actions → "Build Elucida" → "Run workflow". The results appear
at the bottom of the run under "Artifacts", which are deleted after 90 days.

**Local:** the build downloads the drawing editor once (`tools/build_drawing.py`, checked against fixed checksums).
The NMR page needs `python tools/build_nmr.py` once (Node.js 22 or newer); the build stops if it is missing or out of date.


```
pip install -r requirements.txt pyinstaller
python Elucida.py                      # start directly from source (or: python -m elucida)
python Elucida.py --selftest out       # self-test
python tools/build.py                  # build the app → dist/
```

**Without a GUI:** `python -m elucida.core.uvvis measurement.csv` runs the analysis with default settings.

**Files:**

| File | Content |
|---|---|
| `Elucida.py` | Start file (also the PyInstaller entry) |
| `elucida/app/` | Main window and UV-Vis (ε) tab, compound and project folders, texts, style, update check, examples |
| `elucida/core/` | UV-Vis analysis and figures, TD-DFT, solution colour, images, CDXML via RDKit |
| `elucida/tabs/` | One module per tab (synthesis, NMR, IR + EA, HRMS, CV, SEC, EPR, X-ray, DFT, TD-DFT, fluorescence) |
| `elucida/formats/` | ChemDraw drawing, OLE objects for Word, reader for Cary .DSW/.BSW/.FBSW (from parseuv, BSD-3-Clause) |
| `elucida/si/` | SI lines and Word writer, Excel report |
| `elucida/exchange/` | Measurement data packages (ZIP) |
| `elucida/selftest.py` | Self-test (also runs in the built app) |
| `tools/` | Build, release notes, icon, README screenshots |

**Data protection:** `.gitignore` excludes CSV, HEIC and CDXML files so that no unpublished
measurement data ends up in the repository.

## License

Elucida is licensed under the **GNU Affero General Public License v3.0** (see `LICENSE`).
It comes without any warranty.

The app bundles the following libraries under their own licenses:
PySide6/Qt (LGPL-3.0), PyMuPDF (AGPL-3.0), RDKit (BSD-3-Clause), matplotlib (Matplotlib License),
NumPy (BSD-3-Clause), Pillow (MIT-CMU), pillow-heif (BSD-3-Clause, contains libheif, LGPL-3.0),
OpenCV (Apache-2.0), ONNX Runtime (MIT), PyYAML (MIT), olefile (BSD-2-Clause), openpyxl (MIT), PyObjC on macOS (MIT),
RapidOCR (Apache-2.0; text recognition models from PaddleOCR, Apache-2.0) with Shapely (BSD-3-Clause), pyclipper (MIT),
OmegaConf (BSD-3-Clause, contains the ANTLR runtime, BSD-3-Clause), colorlog (MIT), Requests (Apache-2.0), tqdm (MPL-2.0 and MIT) and six (MIT).
The drawing editor is [ReShiki](https://github.com/Ameyanagi/ReShiki) (© Ameyanagi and contributors, MIT or Apache-2.0,
unmodified) with parts from RDKit (BSD-3-Clause), OPSIN (MIT), InChI, the NMR database nmrshiftdb2 (its own database
licence) and others, listed in `assets/reshiki/licenses/` of the app; it runs in Qt WebEngine/Chromium (LGPL-3.0 and
others). Technical notes and updates: `docs/drawing-editor.md` (German).
The evaluation page of the NMR tab contains parts of [openNMR](https://github.com/jonathandip/openNMR) (MIT or Apache-2.0),
Svelte (MIT), clsx (MIT) and symbols from Lucide (ISC); licence texts in `assets/opennmr/` of the app. The font of the
interface is Inter (SIL Open Font License 1.1, text in `assets/licenses/Inter.txt`).
The reader for .DSW/.BSW files in `parseuv_lite/` is taken from parseuv 1.0.4
(© 2026 Ricardo J. Fernández-Terán, BSD-3-Clause, see `parseuv_lite/LICENSE`).
The ISNet model for background removal (Apache-2.0) is downloaded on first use from the
rembg project and is not part of this repository.
