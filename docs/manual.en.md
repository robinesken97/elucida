**English** | [Deutsch](manual.de.md) · [Overview](../README.md)

# Elucida manual

This manual explains how to use Elucida. Formulas, thresholds and literature are in [How Elucida calculates](methods.en.md).

## Download and start

Download the file for your system from **Releases** (right-hand side of the repository page). Unzip it (not the AppImage) and start the program.

| System | File | Start |
|---|---|---|
| Windows | `Elucida-windows-x64.zip` | `Elucida\Elucida.exe` |
| macOS (Apple Silicon) | `Elucida-macos-arm64.zip` | `Elucida.app` |
| macOS (Intel, macOS 14 or newer) | `Elucida-macos-x64.zip` | `Elucida.app` |
| Linux (AppImage) | `Elucida-linux-x64.AppImage` | make executable, then double-click |
| Linux (folder) | `Elucida-linux-x64.tar.gz` | `Elucida/Elucida` |

Which Mac do you have? Apple menu → About This Mac: "Chip Apple M…" is Apple Silicon, "Processor Intel…" is Intel.

### Warning on first launch

The app is not code-signed, so your operating system will warn you.

- **Windows (SmartScreen):** "More info" → "Run anyway".
- **macOS:** drag `Elucida.app` to Applications and double-click it once (it gets blocked). Then System Settings → Privacy & Security → "Open Anyway" at the bottom → confirm.
- **macOS in Terminal (alternative):** `xattr -dr com.apple.quarantine /Applications/Elucida.app`. Since macOS 15, "right-click → Open" no longer works.

### Notes for Windows and Linux

- **Windows:** keep the `Elucida` folder together. The `.exe` does not run without the `_internal` folder next to it.
- **AppImage:** `chmod +x Elucida-linux-x64.AppImage` (or file properties → "Allow executing").
- **AppImage without FUSE:** it needs `fusermount` (package `fuse3`, usually preinstalled). Without it, start with `./Elucida-linux-x64.AppImage --appimage-extract-and-run`.
- **Linux in general:** your distribution must be at least as new as Ubuntu 22.04.

### Updating

Elucida checks for a new version once a day on startup. By hand: **Help → Check for updates …**. To switch it off: **Help → Check for updates on startup**.

1. Click **Update** in the message. The new version is downloaded and checked.
2. Click **Restart**. Elucida saves, closes and starts again.

Your compounds, projects and settings are kept. The message also offers **Open release page**, **Skip this version** and **Later**.

| If no update is offered | What helps |
|---|---|
| Other files in the program folder | move your own files out of it |
| No write permission, not enough disk space | fix permissions or free space |
| macOS runs it from a protected folder | move `Elucida.app` to Applications |
| Another reason (given in the message) | download the new file and replace the old app |

*Details of the process and older versions: [How Elucida calculates](methods.en.md#download-and-start).*

## Quick start: from an empty compound to the SI

Elucida has two levels. A **compound** is a folder with all data of one substance. A **project** is the folder of a paper and holds its compounds.

<p align="center"><img src="screenshots/welcome_dark_en.png" width="800" alt="Start screen with filters, projects and compounds"></p>

Just want to look around? Click **Example project** at the bottom left. The first time it is built (progress at the bottom), afterwards it opens at once. Otherwise:

1. **Create a compound.** **New → New compound** or the **New compound** card on the start page. The first time, a window asks for the project name, the compound name (e.g. 3a) and the location.
2. **Enter the structure.** The **Compound** tab opens. Check **Name / sample** (the number used in the SI) and draw the structure. Formula and molar mass appear by themselves.
3. **Load data.** Drag your data files into the window. Elucida puts them into the right tab and asks if a file is ambiguous. An empty tab shows what it needs and can load files itself.
4. **Evaluate.** Open the tab. The figure is in the middle, the topics below it, the settings on the right. You can drag labels with the mouse.
5. **Export.** **Export** at the top right, tick the formats, **Save**.
6. **Create the SI.** **File → Export SI section …** writes it as a Word file and a PDF. Afterwards Elucida lists what is still missing.

Everything is saved automatically. **Ctrl+Z** (**⌘Z** on macOS) undoes changes.

## Quick start: a project with several compounds

1. **Create a project.** **New → New project …**, then enter a name and location. **Use an existing folder …** turns an existing folder into the project; compounds inside it are added.
2. **Fill in the details.** Tab **Details**: title, authors, affiliation, DOI, license. They appear on the SI title page and in the dataset's README.
3. **Fill the compounds.** In the tab **Compounds**, click **New compound**. Work as above. The path at the top left takes you back.
4. **Write the complete SI.** **Complete SI** at the top right. Word file and PDF go into the project's `SI/` folder.
5. **Write the dataset.** **Data packages (zip)** at the top right. You get one zip per compound for a repository.

Set template, chapters and package contents beforehand in the tab **Export**.

## Guides

Step by step through one workflow, with pictures:

- [Synthesis and characterization to the SI](anleitungen/synthese-bis-si.en.md): scheme, procedure, NMR, IR, HRMS, elemental analysis, SI section
- [UV-Vis: ε from a dilution series](anleitungen/uvvis-epsilon.en.md)
- [Electrochemistry: CV, SEC and H-cell](anleitungen/elektrochemie.en.md)
- [EPR: spectra, simulation and fit](anleitungen/epr.en.md)
- [Crystal structure and DFT](anleitungen/struktur-dft.en.md)

To try things without your own data:

- **Help → Open example compound:** one compound with artificial data for all tabs.
- **Help → Open example project:** two invented compounds (precursor and product). It is a fresh copy every time, so your changes in it are lost.

**Help → Guide for this tab** (F1) opens the matching section of this manual.

## Compounds, projects, export

Everything about a compound lives in its folder. The folder button at the top opens it in Explorer, Finder or your file manager. Files you load are copied into it. Your originals are not changed. Right-click an entry in a tab and choose **Show in folder** to get to its file. The arrow next to the folder button leads to data, figures, tables, SI or project.

With the first export, Elucida writes a `README.txt` into the project folder. It explains the structure and names the reaction paths. A file of your own with this name stays, and once deleted it does not come back.

### Loading files

- You can drag files into the window or onto the program icon.
- The open tab never switches by itself. The notice at the bottom right names the target tab and can show it.

### Project from a Folder

1. Choose **New → Project from a folder …** or drag a folder with mixed measurement files into the window. With a project open, the data can also go there (**Target**: This project).
2. The list shows the measurements of each compound, their tab and the reason for the assignment. **To clarify** collects what Elucida does not know for sure, **Not recognized** gives the reason.
3. Click files or a compound to rename, move, merge, split or leave out. You can also drag files onto a compound.
4. **Create project.** The files are copied, the folder is not changed. After “Cancel” or an error nothing has been created.

**Assignment:** subfolders first, then the file name, then title, sample or comment inside the file. Identical files are loaded once. Folders that already are a project or compound come along with all their data.

**Lab notebook numbers** consist of the initials of the person, optionally the notebook number (arabic or roman) and the experiment number: “ABC-123”, “ABC-2-045”, “ABC-II-045”, with hyphen, underscore, dot, space or nothing in between. Batches and fractions (“ABC-123A”, “ABC-123-F2”) stay compounds of their own. Plain numbers (“1234”) only count when different measurements share them. If the initials are also the name of a method (“MS-123”, “CV-12”), you assign the files yourself.

**Similar numbers:** “Looks like ABC-123 …” in a row means that a number is probably misspelt or written differently. **Merge** combines both, **Keep separate** hides the hint. Without an answer they stay separate.

**More data later:** after renaming or merging, the numbers are kept in the field **Lab notebook no.** of the compound. When you load another folder into the same project, files with this name or number go to the existing compound (marked “existing”). With another name a new one is created.

### Several Files at Once

In the open compound choose **File → Load several files …** or drag several files into the window. If they belong to different tabs, the preview comes first. **Undo** takes all of them back together. While the tab “Other” is open, PDF, SVG and PNG files belong to it.

### Opening compounds and projects

- **File → Open …**, **File → Recently opened**, or drag the folder into the window.
- The path **Overview › project › compound** at the top leads back and switches between compounds.
- **Ctrl+Shift+P** goes to the project, **Ctrl+Shift+H** to the overview.
- On the left of the start screen, filter by **All compounds**, **Recent**, **Incomplete** and **Sample left**. On the right, choose **Gallery** or **List**.
- The search field on the start screen finds compounds in all projects: name, lab code such as AB-1-234, formula, note.
- **Ctrl+F** jumps to the search. In a compound or on the project page it filters the compounds of the project.
- **File → Save compound copy …** keeps an intermediate state.

### Evaluating without a project

**New → Quick evaluation** creates a compound in the internal project "Quick evaluations". Exports ask for the target folder. You can move it into a project later. **New → Quick comparison** compares dropped files right away.

### Projects

<p align="center"><img src="screenshots/project_dark_en.png" width="800" alt="Project page with compounds, groups and checklists"></p>

The project page has the tabs **Compounds**, **Computational Chemistry**, **Comparison**, **Details** and **Export**. Each compound stays its own folder and can be opened on its own.

- **Order:** drag rows or use **Sort by name**. This is the order in the complete SI and the dataset.
- **Group:** **New group …**, then drag compounds into it. Groups become sub-chapters in the complete SI.
- **Add an existing one:** **Add compound …**. If it is outside the project, choose **Move** or **Copy**.
- **Move or copy:** right-click → **Move to another project …** or **Copy to another project …** (e.g. for a second paper).
- **Take out:** right-click → **Remove from the project (folder stays)**.
- **Delete:** right-click in the overview → **Move to trash …**, also for a whole project. Elucida first shows the number of files and the size.

### Checklist

Each compound shows what is still missing. Required are ¹H, ¹³C, 2D NMR, HRMS, IR and melting point. With the switch **Known from the literature** on in the **Compound** tab, ¹H and ¹³C are enough.

### Computational Chemistry

In the tab **Computational Chemistry** you build energy profiles and IRCs across several compounds. Calculations are copied, the compounds stay unchanged. See [Reaction path](#reaction-path).

### Exporting

1. In a tab, click **Export** at the top right (**Ctrl+E**).
2. Choose **This figure** or **Everything in this tab** and tick formats: SVG, PowerPoint, PDF, PNG, CSV, Excel, Word.
3. **Save**. **Show in folder** opens the target folder. A window shows the current step during an export. **Cancel** stops it at any time, and the files of the previous export stay unchanged. Only an export of Synthesis or NMR alone cannot be cancelled.

The files go into `figures/`, `tables/` and `SI/` of the compound. Files of the same name are overwritten. To paste a figure into PowerPoint, use **Edit → Copy Figure (SVG)** (**Ctrl+Shift+C**).

In the **Export** tab you pick figures from several tabs at once. The selection applies to images, tables, slides and SI. **SI Structure** arranges the SI.

### Tables: files, Excel and Copy

- **For Excel**, open `<compound>_<Tab>_tables.xlsx`. The numbers match the screen.
- **For Origin or Python**, use the CSV files in `tables/`. They hold the full raw values.
- **CSV in Excel anyway:** **Data > From Text/CSV**. On double-click, a German Excel shows only one column.
- **Straight into Word or Excel:** copy the table (button on the card, right-click or **Ctrl+C**). Word gets a three-line table, Excel gets numbers.

### Dataset for a repository

- **One compound:** **File → Export data package (zip) …**. Use **Change selection …** in the message to leave out single files.
- **Whole project:** tab **Export** of the project page, section **Datasets (Zip)**. Switch compounds and data kinds on or off there.
- **Lab codes** such as `AB-1-234` are replaced by the compound, dates and times are deleted. Your originals do not change.
- **NMR raw data for ACS:** tick **FID for Publication (ACS)** there.

PDF, MNova and Bruker .d cannot be cleaned. Elucida names the affected files.

### Complete SI and manuscript details

- **Template, chapters, compounds:** tab **Export** of the project page.
- **Figures per compound:** in the **Export** tab of that compound.
- **Methods and introductions:** **SI texts …** at the top of the project page.
- **Data Availability Statement:** tab **Details**. It belongs in the manuscript, not in the SI. Copy it from there.
- **"Figure S1" or "Supplementary Figure 1":** tab **Details**, **Complete SI: Labels**.

### Removing and undo

Remove measurements, calculations, figures, structure and scheme at their entry. **Undo** or **Ctrl+Z** brings them back, **Ctrl+Y** (**⌘⇧Z** on macOS) redoes. Originals outside the compound folder are never touched.

### If something is flagged

| Notice | Meaning | What helps |
|---|---|---|
| Blue dot on a tab | something new has arrived there | open the tab |
| "⚠ no project" | the compound belongs to no project | accept the offer to assign it |
| Message with "Try again" | saving failed | fix the cause, try again |
| Project file changed outside | there are two versions | pick one, the other is backed up |
| "Nothing saved" on export | a target file is open or read-only | close the program, export again |

*Folder layout, file formats and data packages in detail: [How Elucida calculates](methods.en.md#compounds-projects-export).*

## Reaction path

A reaction path is the energy profile of your calculations, with structures and barriers. It is one page: the levels as chips at the top, the diagram in the middle, the topics below, the card for the chosen topic on the right.

<p align="center"><img src="screenshots/paths_dark_en.png" width="800" alt="Reaction path with levels, diagram and Energy card"></p>

**Files:** ORCA and Gaussian outputs, including an IRC. You can also drag them into the window.

### Six steps to a diagram

1. **Create a path.** On the project page open the tab **Computational Chemistry** and click **New path …** under **Reaction Paths**.
2. **Load calculations.** Click **Calculations** next to the chips: **Load calculations …** or **Take from compounds …**. The path gets its own copies, and each calculation becomes a level.
3. **Order and connect levels.** Drag the chips. Drag from the end of one level onto another to connect them.
4. **Choose the energy.** In the topic **Energy**, set quantity, reference and unit.
5. **Adjust.** Click a level, connector, arrow, label, section or axis in the figure. The card shows the matching setting. Drag a level by its line to move it.
6. **Export.** Click **Export** at the top right, pick formats, **Save**.

### Set up a level

- **Label:** with subscript and superscript, e.g. "H₂O" or "TS1‡".
- **Calculation of the level:** a level can be the sum of several calculations (A + B, 2 H₂O), see **Add calculation to sum**. Atoms and charge must be the same along the whole path.
- **More:** step, paths, position, width and colour.

### Use single-point energies

In the topic **Energy**, **Load single points** loads single-point calculations on the same geometries.

### Conformers of a species

**Add conformer** gives a level further conformers. **Lowest G** (default) uses only the most stable one, **Boltzmann** sums over all. For a pair of mirror images, enter the degeneracy g = 2.

### Structures on levels

Draw the structure, read it from a file or take it from a compound. It moves with the level. If a compound of the project matches the calculation, Elucida suggests its structure and says whether the bonds agree. Set the size of all structures under **Style**.

**Add 3D view to level** takes the molecule or orbital as rotated on the **3D** page.

### Barriers and axes

- **Barriers:** **Add arrow** puts an arrow between two levels. You choose from, to and symbol (ΔG‡, ΔΔG‡, ΔG or the number only). The value follows every change.
- **Axes:** range of both axes, ticks and titles. The range applies to the chosen unit.

### Sums, sections, free drawing

Under ⋯ you find composite energies, sections, size and **Draw freely**. The latter is a canvas with the diagram, for arrows, formulas and further images. It then is the figure of the path in export and SI, and its diagram follows changes. With a **Figure Style** chosen, this picture gets the width, fonts and line widths of the publisher in export and SI; structures and pictures shrink with it. CDXML and CDX stay as drawn.

### Values as tables and in the SI

**Tables** at the top right opens the pages that have values: composite energies, charges, energy table, calculation for the SI and conformers.

The diagram is always part of the project SI. On the **SI Text** page, under **For the SI**, you can add the methods text, energy table, conformers and coordinates.

### What do you need?

| You want | You need |
|---|---|
| ΔG per level | frequency calculations |
| a sum of several calculations | the same atoms and charge along the whole path |
| a Boltzmann sum | G of all conformers, same method, temperature and pressure |

### When something is flagged

| Note | Meaning | What helps |
|---|---|---|
| "No value: the reason is given below the figure." | the level cannot be calculated | read the reason below the figure |
| "conformers without G (…): frequency calculation needed" | G is missing | load a frequency calculation |
| "conformers with different methods (…), not comparable" | the sum would be wrong | calculate all with the same method |
| "Arrows without a value: n. One of the two levels is not in the figure." | an arrow has no end | restore the level or remove the arrow |

### Export

The diagram comes as SVG, PowerPoint, PDF and PNG, the values as CSV and Excel. With SVG you also get a CDXML with lines, texts and structures as separate objects. **Whole reaction path** also writes the 3D images and, with CSV, the coordinates (xyz).

*Formulas and conditions: [How Elucida calculates](methods.en.md#reaction-path).*

## Comparison (project)

The **Comparison** tab of the project page puts compounds side by side. You can have any number of named comparisons. The values come from the tabs of the compounds, and nothing is evaluated again.

<p align="center"><img src="screenshots/comparison_dark_en.png" width="800" alt="Open spectra comparison with structures in the curve colour"></p>

### Five steps to a comparison

1. **Create.** Click the card **New comparison …** and choose the kind.
2. **Choose compounds.** They appear as chips at the top. **+ Compound** adds more, a click on a chip opens its card. Drag to reorder.
3. **Check the snapshots.** If a compound is outdated or missing, click **Refresh**.
4. **Adjust.** Use the topics below, e.g. **Curves**, **Axes** and **Texts**.
5. **Export.** **Export** at the top right.

The cards of the comparisons show preview, name and last change. A right-click removes a comparison, exported files stay. The breadcrumb at the top leads back and switches between comparisons. The name is also the file name of the exports and unique within the project (upper and lower case do not count).

**Undo/Redo** (Ctrl+Z) applies to the open comparison, never to the data of the compounds.

### What can you compare?

| Comparison | Data from | You need |
|---|---|---|
| CV stack | CV tab | the same reference scale as the first compound |
| Spectra: UV-Vis (ε) | UV-Vis (ε) | concentration and molar mass |
| Spectra: UV-Vis, emission | UV-Vis, fluorescence | normalized display |
| Spectra: IR | IR + EA | the same display (transmittance or absorbance) |
| Spectra: EPR (field) | EPR tab | the same microwave frequency or **Scale to frequency** |
| Spectra: EPR (g) | EPR tab | a frequency in the file |
| Spectra: SEC end spectrum | SEC tab | absorbance, not a raw signal |
| Spectra: TD-DFT | TD-DFT tab | a calculation |
| NMR stack | NMR tab | own spectrum from FID or .mnova, phase and reference confirmed, same nucleus |
| H-Cell | H-Cell | charge/discharge measurements; percent only if all have Q_theo |
| UV-Vis kinetics | Kinetics | kinetics series |
| Measured curves | HPLC/TGA/DSC, IR + EA (Raman), HRMS, fluorescence, SEC, H-Cell, X-Ray (PXRD) | the same kind of measurement; same reference, polarity or radiation as the first curve |
| Quantity vs. quantity | all tabs or own values | one number per compound for both axes, same unit and reference |
| HOMO and LUMO | DFT tab | closed-shell calculation with orbital energies |
| Overlay of structures | X-Ray, DFT | two structures with at least four non-hydrogen atoms and a definite assignment |
| Table | all tabs | nothing else; you can also type values |
| Composite figure | comparisons, SVG, PDF, PNG | at least one panel |

The H-Cell comparison shows the capacity per cycle. Potential curves are under **Measured Curves**.

### Stack CVs

One cyclic voltammogram per compound; the top of the list is the top curve. **Arrangement** chooses stacked or **Overlaid**, **Gap** the spacing in multiples of the largest curve height.

- **Card of the compound:** measurement, **Cycle**, **Redox couple** and **Number at Peak** (forward peak, E_pa, E_pc, E½ or none).
- **Structures:** stand next to their curve, draggable, can be switched off, all at one scale. **Structure Size** is the width of the widest; "auto" matches the font.
- **Normalized:** divides each curve by its largest absolute current.
- **Factor:** stretches only the selected curve in the figure.
- **Scale bar:** replaces the numbers of the y axis. The **Bar length** is free per curve, drag to move.
- **Standard structure:** shows the internal standard above its wave.

### Overlay spectra

In the topic **Curves**, choose the **Content** (see table) and switch on **Stacked** if you like. **Structures** shows each compound's structure, coloured with **Structure in curve colour**, otherwise black.

**Normalization [nm]** sets the maximum within this range to 1 for normalized absorption, e.g. a band above 400 nm. An empty field means automatic (maximum of the whole measurement). With several ε series, choose the series per compound.

### NMR stack

1D spectra of one nucleus on a common ppm axis, from several compounds or from one at different temperatures or in different solvents (**Another Measurement**).

You need data points: a spectrum from a Bruker FID or .mnova, with confirmed phase and reference in the NMR tab. An MNova image is refused. The reason is shown below the figure; "Stop listing …" in the menu **+ Compound** hides it.

- **Figure:** **Nucleus**, **Gap** between the baselines (0 overlays the spectra), name on each curve, optionally with solvent, frequency and temperature.
- **Break Axis** (topic **Axes**): hides the widest stretch without signals. Every further click adds another break. You can change or remove the ranges.
- **Scale to highest signal:** gives all spectra the same height. **Signal from [ppm]** sets the range used.
- **Ignore solvent signal:** excludes the solvent lines. If they are higher, they run out of the figure at the top.
- **Factor:** additionally stretches a single spectrum.

### H-Cell and UV-Vis kinetics

- **H-Cell:** capacity against cycle of several measurements, Coulombic efficiency on the right axis.
- **UV-Vis kinetics:** absorbance against time of several series. Choose **Series**, **Time unit** and absolute or relative to the first spectrum. **Show fits** (off by default) adds the first-order fit.

### Measured curves

1. Under **Curves**, choose the **Content**. The list contains the kinds of measurement for which the project has curves.
2. Set **Arrangement** to stacked or overlaid, and the **Gap** for a stack.
3. Click a compound and choose its measurement, cycle or wavelength. **Another Measurement** adds a second curve of the same compound.

- **Factor** and **Shift** change the figure only. Caption and methods text state both.
- **Normalized** divides each curve by its highest value in the range shown, for Raman and PXRD after subtracting the lowest.
- **Scale bar** replaces the numbers of the y axis. Curves with different factors each get their own.
- **Logarithmic y axis** is available for decays.
- Different conditions (heating rate, excitation wavelength, laser …) are listed in a note below the figure.

### Quantity vs. quantity

1. For **x axis** and **y axis**, choose a quantity from the tabs or **Own values**.
2. For own values, enter **Quantity** and **Unit**, then the number for each compound.
3. **Straight line → Linear regression** draws the fit, from three points with different x on. It is unweighted. The standard error comes from the scatter of the points about the line; uncertainties of the individual values are not included.

If a compound has several values (bands, for example), click it and choose one. Other units or references are not converted; the point is missing and a note names it.

Caption and methods text state technique and conditions for each axis. If they differ, a note appears below the figure.

### HOMO and LUMO

The energies come from the output file of the calculation. **Show energies**, **HOMO–LUMO gap** and **Orbital pictures** can be switched separately. Pictures are available for orbitals loaded in the compound's DFT tab. Different methods, basis sets or programs are shown as a warning below the figure. Open-shell calculations are left out.

### Overlay of structures

The default is crystal structure against calculation of the first compound that has both. **Structure** selects another one per row.

- **Rotate** with the mouse in the picture; **Reset view** goes back.
- **Assignment** by element and connectivity, without bond orders. If symmetry allows several, the one with the smallest RMSD counts.
- **Different molecules:** the largest common fragment is superposed. If it fits at several positions, you get the reason instead of a figure.
- **Include H atoms:** off by default, because X–H distances in crystal structures are systematically too short.
- **Superpose mirror image:** for racemates. Caption and methods text state it.

The CSV contains all atom pairs with their distance.

### Several measurements and own labels

**Another Measurement** shows a second measurement of the same compound as its own curve. In the field **Label** you name it for figure, legend and caption. Empty means the compound name, with the measurement if there are several.

### Table

The rows are the compounds in project order. You can remove single ones from the table.

- **Quantities**, **From the Tabs:** a value the compounds provide, e.g. formula, melting point, λ_max, E½, g, HRMS Δ or crystal parameters. Name and unit are fixed.
- **IR: band** and **NMR: shift:** enter **Target** and **Tolerance**. The cell shows the closest signal from the tab's list.
- **Own:** a quantity to type in, e.g. "IR (CN2)" with unit "cm-1".
- **Group header:** a second header above neighbouring quantities, e.g. "Experimental".
- **Own Rows:** compounds outside the project, e.g. from the literature.
- **Cells and Layout:** **Compounds as columns** transposes the table. Double-click edits a cell. Overwritten tab values are orange, **Value of the tab** resets them.
- **Sources as footnote** (topic **Cells and Layout**): states technique, conditions and values entered by hand below the table. On in new tables, off in older ones. Different conditions always appear on screen as a note below the table.

Export as Word (three-line table as in the SI, names bold), Excel and CSV. **Copy** puts rich text on the clipboard.

### Composite figure

Several comparisons and finished figures become panels (a), (b), (c) of one figure, e.g. a CV stack above a square-wave voltammogram.

1. **+ Panel** inserts a panel.
2. Each panel has a **Height** and **Beside the previous panel** (then also **Width**). Drag to reorder.
3. Under **Panel Layout**: **Total width**, **Spacing**, **Font size**, **Letters**, **Align axes**, **Shared x axis**.

A click in the figure selects a panel, a double-click opens its comparison. Changes there show up here automatically. A file from outside is copied into the project. You write its caption yourself.

### Quick comparison without a project

1. Choose **New → Quick comparison** on the start screen or in the menu of the card **New comparison …**.
2. Drop files or folders on the area, or use **Add Files**.
3. Double-click a file to open its quick evaluation.

Elucida reads the kind from the file (CV, H-Cell, UV-Vis, IR, EPR, SEC, NMR, HRMS, X-Ray, DFT) and creates the evaluation in the internal project "Quick evaluations". What is not recognized is listed under **Not Recognized** with a **Reason**; **Clear list** empties it. If two kinds fit, you choose.

### A comparison in the complete SI

Open ⋯ → **Comparison** at the bottom, switch on **Include** (off by default) and choose the **Chapter**. With an own heading, an empty field **Heading** means the name of the comparison. The SI draws exactly what the page shows.

### When something is flagged

| Note | Meaning | What helps |
|---|---|---|
| Outdated | the compound changed since its snapshot | **Refresh** |
| Missing | there is no snapshot yet, the values stay empty | **Refresh** |
| Earlier rule | the values are valid, but would be calculated differently today | **Re-evaluate** if you want the new rule |
| "Without a current snapshot (not in the comparison): …" | these compounds are missing from the figure | **Refresh** |
| Note below the figure | a compound does not fit (scale, frequency, display, missing data) | fix the named reason in the tab |

### Export

Figures go to `comparisons/figures/` as PDF, SVG and PNG, tables to `comparisons/tables/` as Excel and CSV and to `comparisons/SI/` as Word in the project folder.

*What a snapshot holds and how things are calculated: [How Elucida calculates](methods.en.md#comparison-project).*

## Compound

The **Compound** tab is on the far left. It sets number and structure, and all other tabs and the SI take them over. The tab itself shows number and formula.

<p align="center"><img src="screenshots/compound_dark_en.png" width="800" alt="Compound tab with drawing editor and details"></p>

**Files:** ChemDraw (CDXML) or a picture of the structure (SVG, PDF, PNG).

1. Fill in **Name / sample**: the number used in the SI, e.g. 3a.
2. Draw the structure or load it with **Structure file …**.
3. Check formula and molar mass.
4. Under **For the SI**, enter the **Melting point** or switch on **Oil**.

There is no OK button: a field applies as soon as you leave it. A cleared formula or molar mass field takes the value from the drawing again.

### Drawing in ChemDraw

Menu **…** above the drawing → **Edit in ChemDraw**. The prepared file of the compound opens. Save in ChemDraw, and Elucida takes over structure, formula and molar mass.

### Entering salts

Draw cation and anion as separate parts. Common counter-ions such as PF6 or BF4 may be typed as text. By hand, the formula "[C10H16N]+ [PF6]-" also works.

### Documenting purity

Tick the methods under **Purity Shown By**. The SI then gets the matching sentence. Elucida can suggest methods from your data. They are only entered with **Use suggestion**.

### Internal details

**Lab notebook no.**, **Note** and **Sample left** (with **Sample number**) never appear in the SI or data package. They help you find the compound on the start screen.

### What do you need for what?

| You want | You need |
|---|---|
| Structure in figures and SI | a drawing or structure file |
| Melting point in the SI | **Melting point** or **Oil** |
| Purity sentence | at least one method |

### If something is flagged

| Notice | Meaning | What helps |
|---|---|---|
| Molar mass does not match the formula | you entered it yourself | clear the field or check the value |
| Drawing contains several molecules | formula and molar mass cover all of them | draw only one molecule (salts excepted) |
| Counter-ion missing? | the charges do not sum to zero | add the counter-ion |
| Unknown label | formula and molar mass stay empty | draw the counter-ion or type the formula |

*Rules for formula, salts and purity: [How Elucida calculates](methods.en.md#compound).*

## SI section (Word)

Elucida writes the SI as a Word file and as a PDF. For a publication, use the **complete SI** of the project: one document with all compounds. You can also export a single compound on its own.

<p align="center"><img src="screenshots/project_si_dark_en.png" width="800" alt="SI structure of a project with chapters, compounds and page preview"></p>

### Word or PDF

| File | Use it to | Pictures |
|---|---|---|
| **Word** | keep writing and edit with others | plots as vector graphics, 3D pictures and photos with up to 400 dpi |
| **PDF** | submit and pass on | plots as vector graphics, 3D pictures and photos with up to 600 dpi |

The default is both. Choose it under **File**: in the **Export** tab at **SI**, in the project's **Export** tab at **Complete SI**, or in the card **SI Format**. The choice applies everywhere on this computer.

Both files have the same content and the same numbers. In the PDF, a click in the table of contents leads to the chapter. Text you change later in Word is not in the PDF; save it again from Word in that case.

### Complete SI of the project

1. **Open the project page** (Ctrl+Shift+P) and its tab **Export**.
2. **Switch to SI Structure** (top right). The chapters with all compounds are on the left, the page preview is in the middle, the settings are on the right.
3. **Sort and leave out.** Drag rows, compounds or chapters into place. The check mark takes them out. Without changes, the usual structure applies.
4. Click **Complete SI** at the top right. The files are in the folder `SI/` of the project.

- Each compound is folded under its name. You can move and deselect it as a whole, unfolded also single elements.
- A grey check mark means deselected in the compound. **Open …** takes you there.
- Chapter texts, general procedures, comparisons and reaction paths are rows of their own, with a button to their page.
- The preview shows real captions and numbers after the first export from this page.

The complete SI takes over widths, captions, own texts and the order within a chapter from each compound. You choose the chapters in the project. "Materials and Methods" is included only if there is your own text or setup texts of the tabs.

### Change the structure

This works the same for the project and for a single compound.

- **Order:** drag a row or chapter, or move it with Ctrl+arrow, also into another chapter.
- **Leave out:** the check mark removes an element or a chapter. It is the same selection as the tiles under **Files**.
- **Own text:** **+ Text** inserts text, as a heading if you like. **+ Chapter** adds a chapter of your own.
- **Figure:** **Width** (2–16 cm), **Per Page** and **Caption**. Empty or "automatic" takes the value from the tab.
- **Preview:** a click selects the row. **Complete preview** (single compound only) creates all figures, which takes as long as an export.
- **Reset:** **Back to the usual structure** (card **Whole Document**, with no row selected) discards order, texts, widths and captions.

Keyboard: arrows select, Space sets the check mark, Enter goes to the settings, Delete removes own text, a double click opens the tab. Every step can be undone.

### SI of a single compound

On the page **SI Structure** of a compound, a line under the title says where the complete SI of its project is.

1. **Open the Export tab.** You are on the page **Files**.
2. **Choose figures.** Click the tiles. The selection applies to images, tables, slides and SI.
3. **Choose parts.** On the right under **SI**: characterization, NMR spectra, figures, methods, crystal structure, DFT.
4. **Choose file and font.** Default Word and PDF, Arial, 11 pt.
5. At **SI**, click **Export**, or **File → Export SI section …**.

The files are `SI/<compound>_SI.docx` and `SI/<compound>_SI.pdf`. This is their structure:

- **Beginning:** table of contents, then synthesis and characterization paragraph (m.p.; IR; HR-MS; UV-Vis; elemental analysis).
- **One chapter per method** on a new page: first the methods text, then figures and tables. NMR, crystal structure and calculations have subchapters such as 2.1 and 2.2.
- **Page numbers** S1, S2 … Turn them and the **table of contents** off in the card **SI Format**.

The melting point comes from the **Compound** tab, the UV-Vis line from the **SI line** page of the UV-Vis tab.

Parts without data are left out, and the message after the export lists what is still missing.

You change the structure on the same page **SI Structure**, here in the tab **Export** of the compound.

<p align="center"><img src="screenshots/si_dark_en.png" width="800" alt="SI structure of a single compound"></p>

### Publisher presets

With no row selected, the cards **Figure Style**, **SI Format** and **Data Rules** are on the right; each is chosen separately. Below the values you see where they come from and whether the source requires or recommends them.

**Save as own preset** copies the values into a preset on this computer that you can change and rename. The **Check** card shows what is met, not met or cannot be checked, and **Show** leads to the place.

### Text for the manuscript

- **Copy:** at the top right of the text cards, e.g. caption, IR, NMR, EA and HRMS lines.
- **Methods text:** UV-Vis (ε), CV, SEC and EPR have it in the **Methods Text** card (page **SI Text**). Append it to the setup paragraph of your SI section.
- **Setup text (SI) …:** your paragraph on instrument and setup. It stays on this computer only and is placed before the figures of the tab.

In the SI, the methods text is at the beginning of its chapter if the part **Methods** is selected under **SI**.

### Slides (PPTX)

**Slides (PPTX)** in the tab **Export** writes the selected figures as `figures/<compound>_slides.pptx`: one slide per figure, with the caption as an editable text box below. With the format PPTX, every figure also comes along as its own slide with **Export**. The reaction scheme is an editable ChemDraw object on its slide. Packing, PXRD, orbital pictures, NTOs and the figures from “Other” go onto slides too.

### When something is flagged

| Note | Meaning | What helps |
|---|---|---|
| "new" | added after your first change, placed where it usually goes | move it if needed |
| "no longer available" | the element no longer exists, the export names it | remove the row with the bin |
| "Position estimated" | only the finished file decides where a page breaks | check in the PDF or in Word |
| empty frame in the preview | the figure has not been created yet | **Complete preview** |
| "Check: n not met" | a preset rule is violated | **Show** |

### Message after an export

The bottom right shows target, formats, parts used and deselected figures. A click leads to the selection (**Change formats**, **Change selection**, **Open folder**). If a file could not be read, you first see one line such as "SI saved – 2 notes"; **Details** shows everything, **Close** removes it.

*Page layout, captions and where selections are stored: [How Elucida calculates](methods.en.md#si-section-word).*

## Synthesis tab

This tab produces "Synthesis of **Name**", reaction scheme and procedure, as its own Word file or as part of the SI. You assign the name in the **Compound** tab, otherwise the folder name is used.

<p align="center"><img src="screenshots/synthesis_dark_en.png" width="800" alt="Synthesis tab with reaction scheme, procedure and amounts"></p>

**Files:** the drawing from the built-in editor, or a CDXML. Next to it (same name, same folder) you can add SVG/PDF, .cdx and .emf from ChemDraw.

### Four steps to the text

1. **Draw the scheme.** Right in the tab with ReShiki. Changes are saved after a second.
2. **Write the procedure.** With bold, italic, sub- and superscript.
3. **Check amounts.** **From the scheme** fills the card **Amounts**, you add the values. The result is under **Amounts in the Text**.
4. **Export.** Its own Word file via the tab **Export**, or with the SI section.

### Drawing

Above the canvas: undo, **Check**, **Clean Up**, **Name → Structure**, show all, side panel and ⋯ for file actions. Everything works offline.

- A key changes the clicked atom (O, N, F …). F8 switches on keyboard-only drawing.
- Copy and paste work with ChemDraw, Word and SMILES.

If the editor cannot show part of a file, it says so and does not overwrite it. Without WebGL 2 the drawing is kept and can be edited in ChemDraw via ⋯. Earlier versions are in `structures/.editor-backups/`, and for drawings from other programs also the last original state as `…-original`.

### Scheme from ChemDraw

**Edit in ChemDraw** (⋯ above the canvas) opens the scheme file of the compound, and Elucida picks up each save. Choose an existing CDXML with **Choose scheme …** (⋯ above the procedure).

- **SVG/PDF:** the picture is used unchanged. Without one, Elucida draws the scheme from the CDXML.
- **ChemDraw object:** in Word and PowerPoint the scheme is a ChemDraw object that you edit by double-click (Windows, with ChemDraw). A .cdx next to the drawing is used for it; without one, the drawing editor converts the file. If it cannot read everything, the scheme stays a picture.
- **.emf:** a sharp preview of that object.

### Refer to a general procedure

**GP** chooses a general procedure of the project and inserts "according to **GP A**". In the complete SI it appears once, before the first compound that uses it.

### Calculate and check amounts

- Amounts may carry a unit in the cell ("1.03 g", "150 µL", "800 mM"). You can enter n.
- **Reference molecules per product** is usually 1. If two molecules form one (a dimer), enter 2; otherwise the yield is only half as large.
- **+ Row** adds a row. Select it for **Role**, **M / formula**, density and concentration.
- **From the scheme** takes reactants (first = reference 1.0 eq.), reagents at the arrow, solvents and product, including values of a ChemDraw reagent table.
- **Into the text** puts the calculated bracket of the selected row at the cursor.
- Amounts such as "(1.03 g, 5.00 mmol, 1.0 eq.)" or "(99%)" in the procedure are compared with the table.

### What goes into the SI

Only the **topmost reaction with its conditions** goes into the SI. The whole drawing stays in the project. Word exports also write `<name>_structures/` with CDX/CDXML files to open in ChemDraw.

The **Compound** tab has the same editor. Formula and mass follow the drawing unless you changed them by hand.

### What do you need?

| You want | You need |
|---|---|
| molar masses from the scheme | a CDXML as scheme |
| to check amounts | the reagent table and amounts in brackets in the text |
| an editable object in Word and PowerPoint | a CDXML the drawing editor can read completely, otherwise a .cdx next to it (double-click editing works on Windows only) |

### When something is flagged

| Note | Meaning | What helps |
|---|---|---|
| "No amounts “(… mg, … mmol, … eq.)” in the procedure." | nothing to compare | write amounts in brackets |
| "…: eq. does not match – …" or "…: yield does not match – …" | text and calculation differ | correct the number or the table |
| "…: volume without concentration or density – cannot be checked." | a value is missing | add concentration or density |
| "molar mass not readable (number or formula)" | **M / formula** is unclear | enter a number or a formula |

*Rules of the amount check: [How Elucida calculates](methods.en.md#synthesis-tab).*

## NMR tab

This tab produces the NMR line, the spectrum figures and the captions for the SI. Either you bring figures and text ready-made from MestReNova (MNova), or you evaluate Bruker raw data yourself.

<p align="center"><img src="screenshots/nmr_dark_en.png" width="800" alt="NMR tab with a 1H spectrum, structure and the card Spectra"></p>

**Files:** SVG and EMF from MNova, MNova documents (`.mnova`) and Bruker experiment folders. Add them with **Files** or drop them into the window.

Each spectrum is an entry at the top. At the top right you switch between **Figure** (as in the SI), **SI Text** and, for your own spectra, **Evaluation**. The bar below the figure opens the cards. A second click on the selected entry shows nucleus, temperature, frequency and solvent.

### Two routes

| | Ready-made from MNova | From Bruker raw data |
|---|---|---|
| You put in | SVG, EMF or `.mnova` | experiment folder |
| Evaluated in | MNova | Elucida |
| In the SI | as soon as loaded | only after confirming and **Use in the SI** |

### Route A: figures and text from MNova

1. Save each spectrum in MNova as SVG (File → Save As).
2. Drop the files into the window. The nucleus is read from the axis label ("δ ¹H (ppm)"). If it is missing, enter it.
3. Open **SI Text**, then **MNova Text**. Paste the multiplet report from MNova ("Multiplets → Copy"): all nuclei into one field, one line per nucleus.
4. Add the signals under **Assignment**. Markup: *italic*, _{sub}, ^{sup}.
5. Click **Export** at the top.

For ¹³C and other nuclei, **Line from peak labels** builds the line from the labelled peaks of the selected SVG. A solvent signal labelled with its name ("77.16 CDCl3") is dropped; delete unlabelled ones yourself. This works with SVG only.

EMF goes into Word unchanged. It has no preview and no inserted structure.

### MNova documents

**Files** → **MNova document …** takes a `.mnova` file. It stays unchanged.

- **With MNova installed** (Windows, macOS), every page with a spectrum becomes a spectrum. The NMR line comes from MNova's reports.
- **Without MNova**, Elucida processes every readable 1D spectrum with an FID itself, as in route B.
- If the field already contains text, you decide with **Adopt** or **Keep**.
- After a change in MNova, **Read Again** (card **Spectra**) fetches the new state. **Open in MNova** opens the document.

For ¹H the MNova page needs a multiplet analysis, otherwise it is a figure only. If another nucleus has both multiplets and peak labels, choose under **SI line**.

### Route B: your own spectra from Bruker raw data

1. **Load.** Drop an experiment, a dataset or a folder with several datasets into the window. Elucida computes every 1D spectrum from the FID. Open **Evaluation**.
2. **Check the phase.** If it is wrong, use **Auto phase** or **By hand**. Then **Phase is right**.
3. **Check the reference.** Elucida suggests the solvent residual signal. **Reference is right** confirms it, **Click a line** picks another one.
4. **Find signals.** **Find multiplets** for ¹H, **Find peaks** for other nuclei.
5. **Scale (¹H).** Enter the number of H for a signal you know. All integrals follow.
6. **Confirm.** Check splitting, J and assignment, then click **Confirm and continue**. Confirm a peak list with **Peak list is right**.
7. **Into the SI.** Go to **Figure** and, in the card **Spectra**, switch on **Use in the SI** for the spectrum.

Only confirmed signals reach the SI, and only with a confirmed phase and reference. The SI holds one own spectrum per nucleus. It replaces the MNova line and figure there.

If exactly one experiment fits an MNova spectrum, Elucida assigns it. In the card of the spectrum you then switch between **MNova image** and **Raw data**. The card **Raw Data** (under **⋯**) lists all experiments.

### Editing signals by hand

- **Mark a multiplet** (J): drag across all lines of a signal. For nuclei other than ¹H this is how you get multiplets.
- You can enter **Splitting** and J yourself; Elucida fits the pattern. **Pattern** draws it in grey over the signal.
- If a J is not resolved, choose **Keep J as typed** or **Without this J**.
- **Peaks:** **In a range** (K) or **One by one**.
- **Mark an integral** (I) adds an extra integral.
- If the structure is drawn, click an H, then its signal.
- **Copy the line** takes the finished line with you.

### Keys in the evaluation

| Key | Effect |
|---|---|
| Z, Shift+Z | zoom in and out |
| P | pan |
| F, H | full spectrum, fit height |
| I, J, K | integral, multiplet, peaks |
| L | reference line |
| Shift+P | phase by hand |
| +, − | signals larger, smaller |
| M | range by hand |
| C, Esc | crosshair, leave the tool |

The keys work without a click once the mouse is over the view and you are not typing in a field.

### Changing the processing

- **Baseline:** the default is **Automatic, broad signals stay** (¹H, ¹³C) or **Automatic, broad features stay** (other nuclei).
- **Window and Points** appears if the measurement was never processed in TopSpin. There you change **Window (LB)** and **Points (SI)**; **Back to Default** resets both.
- **Digits of δ** (0 to 3) applies per spectrum to line, table and figure.

### Adjusting the figure

- **Structure:** it is placed in a free spot automatically. You can drag it and resize it with the mouse wheel; the size applies to all spectra.
- **Number below** and **Conditions** switch the compound number and nucleus, frequency, solvent below it.
- **Axes:** **Range** in ppm.
- **Display** (own spectra): colours, font, **Height**, **Decimals** of the numbers above the spectrum. **Apply to all spectra** copies the appearance.
- **Marks:** **Set marks** flags impurities; the **Meaning** goes into the caption.
- **⋯** → **Size** changes the figure in cm.

**Insets** (own spectra): **Suggest Insets** enlarges narrow confirmed multiplets. **Drag in the spectrum** creates your own. While doing so, Shift+drag adds another range, and X plus a drag inside the inset cuts a part out. Move and resize insets with the mouse; Del removes one.

Zooming never changes the SI figure.

### 2D spectra

Load 2D images from MNova like 1D ones. Evaluate your own 2D spectra under **Evaluation**:

1. **Find cross peaks** or click them one by one (right-click removes).
2. **Cross peaks are right** puts them into the figure.
3. **Use this part** sets the range shown for the SI.

The axes count as referenced only when an own ¹H or ¹³C spectrum of the same magnet has a confirmed reference. Otherwise choose **Use the axes as they are** explicitly.

### Referencing ¹⁹F, ³¹P and other nuclei

- If the ¹H of the same sample is confirmed, use **From the ¹H spectrum**.
- Otherwise click a known line or confirm the nominal axis.
- For ¹⁵N, choose the scale first (MeNO₂ or liquid NH₃).

### Comparing spectra

**⋯** → **Comparison**: **Single**, **Overlaid** or **Stacked**. This works only with own 1D spectra of the same nucleus and solvent. Switch on the spectra for the figure and set **Offset** and labels if needed.

Your choice is saved. The comparison goes into export and SI once every trace has a confirmed phase and reference.

### Calculations: qNMR, Evans method, DOSY

The **Calculations** page is next to “Evaluation” and “Figure”. It needs no spectrum: “+ Files” → “Calculation without a spectrum”. Result and calculation are on the left, the input on the right. The page names what is missing; nothing that changes the result is preset. The table “Inputs, Corrections and Assumptions” shows where each number comes from and whether each correction is applied. The same table is in Excel and CSV; it goes into the SI with **Table of inputs in the SI** in the card of the calculation (off by default). If you change a value that was read, it counts as “entered”.

**qNMR.** Under “Integrals” choose a spectrum with raw data or “typed”. “+ Signal” offers the evaluated signals. Under “Standard” enter mass, molar mass, purity and number of nuclei. Repetition time and longest T₁ check whether the nuclei could relax completely (at least 5 · T₁ at 90°). Uncertainties count only if you enter them. The methods text also states the processing of the spectrum (window, phase, baseline).

**Evans method.** Click the crosshair, then the signal of the paramagnetic solution and that of the pure solvent in the spectrum. Spectrometer frequency and temperature come from the spectrum; check the temperature. Superconducting magnets have the field along the tube (χ = 3Δν/(4π·ν₀·c)), electromagnets across it (χ = −3Δν/(2π·ν₀·c)). This holds for coaxial tubes. Enter the diamagnetic correction as a magnitude (Pascal’s constants or a measured ligand) or have it estimated roughly as −M/2 · 10⁻⁶ cm³ mol⁻¹; the methods text states the source.

**DOSY.** Paste a table of gradient and intensities or choose “Pseudo-2D experiment” (TopSpin folder with `ser` and `difflist`). stegp1s, ledgp2s, stebpgp1s, stebpgp1s19 and ledbpgp2s are read; other sequences (e.g. Oneshot, double STE) are refused because their formula differs. Enter the delay τ between the pulses of a pair yourself; the note names D16. Drag ranges in the spectrum or have them suggested. The error is the 95% interval of the fit, without the gradient calibration; convection is not checked. For the radius enter viscosity, temperature and preferably the source of the viscosity; it holds for a sphere much larger than the solvent molecules.

### Viewing a prediction

**⋯** → **Prediction** → **Show prediction** puts calculated ¹H or ¹³C positions below the spectrum. The compound structure has to be drawn. The prediction is on screen only, never in export or SI.

### Checking the SI text

- You can copy **NMR Lines**, **Captions** and **Methods Text**.
- **Decimals in the SI** rounds nuclei other than ¹H from the MNova text or peak list to one decimal (or **As in the source**).
- **Impurities** (**Compare with table**) lists signals that match solvents or common impurities. Nothing is changed.
- The top of the tab shows the nucleus count of your lines against the molecular formula. This, too, is only a hint.
- **Temperature:** if the file gives none, 298 K is shown with the note “assumed, please check”. If the value is right, click **Confirm 298 K**. Otherwise enter the correct temperature.

### If something is flagged

| Note | Meaning | What helps |
|---|---|---|
| "Signal δ … outside the image range" | the axis does not show a signal of the line | change **Range** or export again from MNova |
| "Please check again, this changed: …" | something changed after confirming, such as phase or reference | look and confirm again |
| "phase not confirmed yet", "reference not confirmed yet" | your own spectrum is not released | confirm in **Evaluation** |
| "No … in the formula", "Too many H" | line and molecular formula do not fit | check line and formula |
| Reference suggestion lies in a signal of the compound | the axis is shifted | **Click a line** |

### Export

**Export** writes the Word file with all spectra (two per page), the NMR line and the methods text as text files, and your own figures. The export message names own figures that were withheld.

The caption looks like this: "Figure Sn: ¹H NMR (500 MHz, CDCl₃, 298 K) of **Name**."

*Baseline, suggestion thresholds, impurity comparison and reading rules: [How Elucida calculates](methods.en.md#nmr-tab).*

## IR + EA tab

IR and Raman spectra and the elemental analysis values become SI lines and the spectrum figure.

<p align="center"><img src="screenshots/irms_dark_en.png" width="800" alt="IR + EA tab with IR and Raman spectrum and the card Bands"></p>

**Files:** Bruker OPUS (`*.0`), OPUS PDF, JCAMP-DX, text files with two columns, other PDFs and images.

### Four steps to the IR line

1. **Load the spectrum.** Drop the OPUS file and, if you have it, the OPUS PDF print-out into the window.
2. **Check the bands.** In the card **Bands**, untick bands that should not be listed.
3. **Add strengths** if you like: **Give strength (w, m, s)**.
4. **Copy the line.** Bold, sub- and superscripts survive pasting into Word.

Small tiles at the top right show the EA result and the number of assigned bands.

The line looks like this: **IR** [cm⁻¹]: ṽ = 2961, 2866, …

With the OPUS PDF the values are exactly the OPUS peak list. With the file alone Elucida picks the bands itself; **Peak threshold** sets the sensitivity. If the file contains several spectra or does not state the quantity, choose it in the card of the spectrum.

Any other PDF or image only gives a list of numbers. Nothing is preselected: compare the lines and tick what belongs in the IR line.

### Adjusting bands and figure

- **Bands** → **More**: switch off **Evaluate the whole spectrum** to set the **Range** yourself.
- **Threshold as a line**: clicks in the figure set points, right-click removes the nearest.
- Card of the spectrum (click **IR**): **Subtract baseline** affects figure and peak search only, never the file.
- **Wavenumbers in figure** labels the bands.
- The card **Structure** in the bar puts the compound into the figure. It appears when IR alone is shown and a structure exists.

### Raman

Load the spectrum as a text file (Raman shift in cm⁻¹ and intensity). Enter the **Excitation** in the **Raman** entry. With **Show in figure** in the entries you choose IR, Raman or both stacked.

The line reads, for example, **Raman** (λexc = 785 nm): ṽ = 2217, 1608, … cm⁻¹. Elucida does not read binary instrument formats.

**Blank:** Card “Raman” → “Load blank”. The blank appears gray in the figure and is subtracted only with “Subtract”: sample minus factor times blank. Factor 1 is valid only for the same power, exposure time and position. “From a range” determines it where only the blank has a band (least squares with a straight background line). With a different excitation nothing is subtracted; with different data points only after you switch on “Interpolate blank”. Negative values are kept. The card shows what the figure contains: formula, factor and its origin, excitation, data points and what is not applied. An asterisk at a band means that the blank also has a maximum there (at most a tenth of its width at half maximum away, at least 4 cm⁻¹). The file `…_Raman_blank.csv` contains sample, blank and difference.

### Comparing with a calculation

1. Use **Files** to add the ORCA or Gaussian output of a frequency calculation.
2. Set **Scaling** in the **Calculation** entry. The default is 1.000; only you know the right factor.
3. Open **IR Calculation**. **Assign unique bands** uses the **Tolerance**.
4. Assign the rest under **By hand** with **Assign mode**; **Remove assignment** undoes it.
5. **Into the SI** adds the table of assigned bands to the Word file.

### Elemental analysis

1. Open the card **EA**. The formula comes from the compound.
2. Enter the **Solvate** if needed, e.g. `0.5 CH2Cl2`. Below the field you see how the entry was read.
3. Enter the found values, only for measured elements.
4. Copy the line under **EA line**.

Every solvate has its own factor: "0.5 CH2Cl2 H2O" is half a CH₂Cl₂ and one full H₂O. Separate several with commas.

- **From Report …** reads numbers from a PDF, an image or a text file of the instrument (lines such as `C [%]: …`): tick them, then **As “found”** or **As 2nd run**. For numbers of a sulfur detector (`S/IR`, `S/TCD`) you choose the element yourself.
- **Enter second run** for a duplicate analysis. The line gives both sets and the average.
- Without EA, fill in **No EA, because**. The EA is always optional.

### If something is flagged

| Note | Meaning | What helps |
|---|---|---|
| "deviation > 0.4 %" | found and calculated differ | check solvate and values |
| Note that the baseline was corrected in OPUS | the file holds the raw spectrum | switch on **Subtract baseline** |
| "Threshold line has no effect" | with an OPUS PDF its values apply | evaluate without the PDF |
| "Imaginary frequencies of the calculation" | they are not drawn | check the calculation |

### Export

**Export** writes the spectrum figure, the tables and `…_SI.txt` with all lines.

*Intensity classes, reading rules for PDFs, assignment and EA: [How Elucida calculates](methods.en.md#ir--ea-tab).*

## HRMS tab

The report of the mass spectrometry department or the raw data become the HR-MS line for the SI and, with raw data, a figure with the isotope pattern.

<p align="center"><img src="screenshots/hrms_dark_en.png" width="800" alt="HRMS tab with measured and calculated isotope pattern and the card Found"></p>

**Files:** Word report (`.docx`), PDF or scan, Bruker measurement folder (`.d`) and mzML 1.1 (centroid spectra).

### Four steps to the HR-MS line

1. **Load.** Drop the report and/or measurement folder into the window.
2. **Choose the ion.** In the card **Ion**, check the preselection, e.g. [M+H]⁺.
3. **Choose found.** The card **Found** lists the values with their deviation in ppm.
4. **Copy line.**

The chosen value and its deviation are shown at the top right. **Results** holds the check table.

The line looks like this: **HR-MS-ESI(+)** calc. C₁₈H₁₉N₂O⁺ [M+H]⁺ 279.1492; found 279.1496.

The formula comes from the compound. If none is set yet, **Take compound from it** (card of the report) takes name, formula and molar mass. The drawing is only a substitute then; use your own CDXML for figures.

### Ions and salts

Besides the usual ions ([M+Na]⁺, [M]⁺, [M−H]⁻ …) there is **Own ion …**: a **Composition** such as `M+Na+MeOH` or `2M+H`, plus the **Charge**.

If the compound is a salt, **Salt ion** selects the measured part. Molar mass and EA still refer to the whole salt.

**Ionization:** “From the file” takes what the report or raw data state. If they state nothing, the line reads **HR-MS(+)** until you choose the ionization.

### Working with raw data

- The figure shows the averaged spectrum with the calculated isotope pattern mirrored below (**Show calculated below**).
- Click a peak to use its value.
- Card **LC Peak**: drag in the chromatogram to choose another time range. **Choose range automatically** resets it.
- In the card of the raw data you can select individual **Scans**, e.g. `12-40, 55`.

From the measurement folder Elucida copies only `analysis.baf` and `analysis.sqlite`. You need no Bruker software.

### PDF, scan or a value by hand

- A Bruker "Compound Spectrum SmartFormula Report" is read automatically.
- Other PDFs, scans and images give candidates. Only a click takes a value.
- **Figure** in the card of the report shows an embedded image from the PDF instead of an own spectrum.
- **Other value** takes a number by hand; it is marked as "Manual".

### Spotting contaminants

The card **Contaminants** marks peaks that match known impurities, reagents of the synthesis or fragments. It is only a hint and never appears in an export. Add your own entries under **⋯** → **Own Contaminants**.

### If something is flagged

| Note | Meaning | What helps |
|---|---|---|
| "deviation above 5 ppm" | outside the limit for high resolution | check ion, formula and value |
| "no measured m/z within 20 ppm" | the report does not fit the ion | choose another **Ion** |
| "formula in the report … does not match the compound" | wrong report or wrong formula | check both |
| "Ion not found in the raw data" | nothing within ± 10 ppm | check formula and ion |
| "Only … spectra in the LC peak" | the mean is uncertain | check the LC range |

### Export

**Export** writes the figure (PDF, SVG, PNG), `…_sticks.csv` (measured and calculated), `…_check.csv` (check table) and `…_SI.txt`. An image from the PDF is saved as PNG.

*Averaging, candidate rules and the 5 ppm check: [How Elucida calculates](methods.en.md#hrms-tab).*

## HPLC + TGA tab

Chromatograms (HPLC, GC), TGA and DSC measurements become a figure, a results table and the methods text. You always choose peaks, limits and reference yourself.

<p align="center"><img src="screenshots/hplc_dark_en.png" width="800" alt="HPLC + TGA tab with two overlaid chromatograms and the card Integration"></p>

**Files:** text exports from LabSolutions, ChemStation, Chromeleon and Empower (chromatograms) and from NETZSCH, TA Instruments, Mettler-Toledo (TGA, DSC) and PerkinElmer (TGA). Peak tables also from PDFs, images and the ChemStation “Area Percent Report” (`*_Report.TXT`). If it contains several signals, choose one under **Signal** at the top; changing it starts the selection of rows again.

Each measurement is an entry at the top; the figure shows the selected one.

### Four steps to area%

1. **Load a measurement.** Drop the text export into the window.
2. **Set the peaks.** In the card **Integration**, click **Drag in the figure** and drag from the left to the right limit. Or **Type in limits**.
3. **Choose the baseline:** **each peak**, **common, with drop**, **through points** or **none**.
4. **Look at the results.** The areas are in the card and under **Results**.

Area% are shares of the chosen peaks, not mass%.

### ee and dr

Open the card **ee and dr** and choose **First peak** and **Second peak** yourself. For dr, choose the **Response**: **assumed equal** or **enter factor**.

### Overlaying measurements

Card **Overlay**: add more measurements of the same kind to the same figure, e.g. the racemate above the sample. The selected measurement is at the bottom.

- **stacked** with an **Offset**, or **superimposed**.
- Areas, ee and dr stay those of each measurement.
- **Normalize** changes the figure only and is stated in the methods text.
- The added measurement gets no figure of its own in SI and export.

### TGA: mass loss

1. In the card **Steps**, drag each step in the figure.
2. Choose the **Reference mass**: **at the lower limit** or **at the start**.
3. With a **Solvate** (`0.5 CH2Cl2`) the calculated content is shown next to it.

### DSC: enthalpy and onset

1. State the direction under **Exothermic points**.
2. In the card **Peaks**, drag the peak.
3. For the **Onset**, also drag a piece of baseline before it.

ΔH in kJ mol⁻¹ needs the molar mass of the compound. If a file contains several runs, choose the **Section** in the card of the measurement.

### Values from reports

Load a PDF or image. The rows read appear with an image crop. Only what you tick is taken over.

### What do you need for what?

| You want | You need |
|---|---|
| area% | limits and a baseline |
| ee | two peaks you choose |
| dr | two peaks and the response |
| solvate content (TGA) | a step, reference mass, molecular formula and solvate |
| Δh (DSC) | peak range and the direction of exothermic |
| ΔH in kJ mol⁻¹ | also the molar mass |

### If something is flagged

| Note | Meaning | What helps |
|---|---|---|
| "Peaks … are not resolved" | they touch above the baseline, areas are approximate | check limits and baseline |
| "the signal lies partly below the baseline" | the baseline fits poorly | change limits or baseline |
| "maximum at the limit" | the peak is cut off | move the limit further out |
| "The temperature does not rise throughout" | TGA/DSC holds more than one heating run | choose a **Section** |
| "No leading edge found" | no onset can be determined | check the baseline range |

### Export

**Export** writes the figures, the tables and the methods text.

*Integration, ee, dr, TGA and DSC: [How Elucida calculates](methods.en.md#hplc--tga-tab).*

## UV-Vis (ε) tab

Turns a dilution series into molar absorption coefficients ε with standard error and 95 % confidence interval. You also get a figure with spectra, λ/ε labels, regressions, structure and cuvette photo.

<p align="center"><img src="screenshots/eps_dark_en.png" width="800" alt="UV-Vis (ε) tab"></p>

**Files:** Cary exports (CSV/TXT), the instrument's own **.DSW/.BSW** files and Eclipse CSV. Several files, e.g. one per concentration, are combined into one data set.

### From a dilution series to ε

1. **Open the data.** Drag the files onto the window or click **Files** at the top.
2. **Check the concentrations.** Elucida reads them from the sample names, e.g. `ABC-1-0p5mgml_THF` → series `ABC-1`, 0.5 mg/mL. You can change them under **Measurements**.
3. **Give the molar mass** (mg/mL only). It comes from a CDXML structure, otherwise enter it via **Edit …**.
4. Check the **Path length** and the limit **A ≤**.
5. **Look at the bands.** They are found automatically. In the **Bands** card, the switch on the right decides what appears in the figure.
6. **Export** with Ctrl+E.

### Enter concentrations

If the names contain none (`c0` … `c4`) or the number is unclear (`05mgml`), **Measurements** opens for input.

- Choose the **Unit** yourself (mM, µM, mg mL⁻¹, M). Nothing is pre-selected.
- **Fill as dilution series**: enter **First concentration** and **Each diluted by**, then click **Fill**. Values are set from top to bottom: start, start/factor, … The top row is usually the stock solution.
- Samples without a value, e.g. a blank, are ignored.
- To split several compounds within one file, use the **Series** column under **⋯** → **Samples and Series**.

All samples of a series need the same unit. Different series may use different ones.

### Leave out and colour measurements

Under **Measurements** you can untick each concentration. It then counts nowhere, the file stays unchanged. The colour swatch gives the curve its own colour, **Reset colours** removes them all. **Concentrations in colour** and **Legend** are separate switches in the **Curves** card.

### Adjust bands and fit

- **Add band** takes your own wavelengths, e.g. shoulders. Double-click the spectrum to add or remove a band.
- **Find shoulders** adds shoulders automatically.
- The **A ≤** field of a band sets its own limit, e.g. to include a point just above A = 1.
- **Fit, All Bands** holds **min. points** and **min. R² for figure**.
- The **Baseline** card defines what is subtracted before the fit.
- **Band position:** Elucida looks for bands on a slightly smoothed curve, so that noise is not taken for a band. It takes λ and ε at the maximum of the measured curve, at most 4 nm away. If this maximum does not stand out from the noise, the position on the smoothed curve is kept, and the methods text says so.
- **Determine again:** compounds from older versions keep their values. If something would change, a note below the figure shows the old and new values. The link takes the new ones.

### Structure, cuvette photo and colour

- **Structure:** CDXML, SVG, PDF or an image. CDXML gives the molar mass, the formula is shown for checking.
- **As in ChemDraw:** also save the structure as SVG, PDF or PNG with the same name next to the CDXML (e.g. `6g.cdxml` + `6g.svg`). Otherwise Elucida redraws it, which may differ.
- **Cuvette photo:** HEIC, JPG, PNG and more, in the **In Figure** card. The background is removed. For the AI method the app downloads a model once (~180 MB).
- **Calculate colour:** shows the colour predicted from the spectrum, to compare with the photo. It is not part of the figure.

### Arrange the figure

- Drag the inset, structure, cuvette and every λ/ε label with the mouse.
- Scroll over the inset or an image to resize it.
- Hover over the spectra to see λ and A of the nearest data point.
- **⋯** → **Reset** → **Reset layout** restores the automatic arrangement.
- **Reset display** only resets the look. Data, analysis and every number stay. Undo brings everything back.

Change text and visibility of single labels under **Text**. Labels hidden there stay in the table and SI, unlike deselected bands.

### What Elucida does automatically

- Baseline in the window where the most concentrated sample absorbs least
- Fit only with points up to A = 1.0
- Band search within the shown λ range
- Label placement without overlaps
- ε as integers, the same in table, figure, SI and Excel

### If something is flagged

| Note | Meaning | What helps |
|---|---|---|
| Molar mass red, result given as *a* | no ε from mg/mL without molar mass | enter the molar mass |
| fewer than 4 fit points | weakly supported fit | measure more concentrations |
| no ε | fewer than 3 points | check the limit or the series |
| significant intercept | the line misses the origin | check baseline and series |
| R² red, band missing in figure | R² below the threshold | check the 95 % interval in the Excel report |

### Export

**Export** (Ctrl+E or the **Export** tab) writes the chosen formats (PDF, SVG, PNG). For all series, `<series>_results.csv` and the Excel report `<series>_report.xlsx` go into the compound.

Formulas, rules and the layout of the Excel report: [How Elucida calculates](methods.en.md#uv-vis-ε-tab)

## TD-DFT tab

Compare measured spectra of **one** compound with its calculation. Several measurements are fine, e.g. in other solvents. Different compounds are compared in the project (project page → **Comparison**).

<p align="center"><img src="screenshots/tddft_dark_en.png" width="800" alt="TD-DFT tab"></p>

**Files:** measurements (CSV/TXT/DSW/BSW), TD-DFT outputs from ORCA (4–7.0, only singlets checked so far for 7.0) or Gaussian, and ORCA ESD(ABS) spectra (`.spectrum`).

### Compare measurement and calculation

1. Click **Files** at the top or drag the files onto the window. Elucida recognizes the type from the file.
2. In the **Scale** card choose **Normalized**, **ε** or **Absorbance**.
3. Click the calculation and set **Width (FWHM)** and **Shift**. You can also drag the curve in the figure.
4. Under **Transitions** switch on **Show as sticks**.
5. Export with Ctrl+E.

Below the figure you find level of theory, band width and shift of every calculation shown. It says with or without spin–orbit coupling if the output contains both or the coupling is included. The methods text also gives the broadening formula. The method of the spectrum (STEOM-CCSD, ADC(2), ROCIS …) comes from the output. Names of existing entries stay as they are.

### Take spectra from other tabs

**From tabs** takes ε series (linked, measurement selectable), TD-DFT calculations from the DFT tab and, via **SEC …**, spectra from the SEC tab.

- **Series** (all spectra or only start and end): one common normalization factor, so intensity ratios are kept.
- **Single spectra**: each is normalized on its own, to compare shapes.

SEC spectra are never shown as ε. ESD spectra are only available normalized.

### Normalization and ε

With **Normalized**, set the field **Band = 1**. If the calculated band is shifted, give a curve its own range with **Own band**. Without a measurement, a calculation with no signal in that range is normalized to its strongest band; next to a measurement it is left out. The note under the figure says which happened. For **ε**, every measurement needs a concentration (and molar mass for mg/mL) and a path length. **Absorbance** shows measurements and SEC as measured, without TD-DFT.

### Stack and style curves

- Per curve: name, colour, **Line style**, **Line width**, **Factor** and **Offset**.
- Drag the chips to change the order, also in the legend.
- Under **Curves** choose **Stacked**. **On the level of the previous one** keeps e.g. a calculation on the level of its measurement.
- There are also **Gap**, **Zero lines** and **Names at the curves** instead of a legend.
- When stacked, the y axis shows no numbers by default.
- The **Structure** has an adjustable size. You can drag the legend.

### Combine calculations

**Combine with …** merges two calculations, e.g. conformers. Under **Weights**, 1 means sum, e.g. `0.7/0.3` mixes. Both should be at the same level of theory.

For ORCA calculations with spin–orbit coupling, choose with or without SOC per calculation. **Mark triplets** shows triplet states as dashed marks.

### Table of excitations

The **Excitations** page beside the figure lists state, E, λ, f and main contributions of all visible calculations. Set thresholds under **Selection**. **Into the SI** adds the table to the Word document.

### Natural transition orbitals (NTO)

1. Calculate the NTOs, in ORCA with `%tddft DoNTO true end`. Convert `name.sN.nto` with orca_2mkl (`-molden`).
2. On the **NTO** page choose the **State**.
3. Load **Molden …** or **Cubes …** (two cubes of one pair).
4. Drag in the figure to rotate hole and particle together. **Show start view** restores the automatic view, also in NBO, ACID, 3D NICS and the EPR calculation.

### Export

Besides the figure you get `…_data.csv` (curves) and `…_transitions.csv` (transitions). NTO figures are named like `…_NTO_S1`.

Broadening, weights and conventions: [How Elucida calculates](methods.en.md#td-dft-tab)

## UV-Vis kinetics tab

How do the spectra of a solution change with time or with added reagent? The tab shows time series and titrations and evaluates decays, activation parameters and binding constants.

<p align="center"><img src="screenshots/uvkin_dark_en.png" width="800" alt="UV-Vis kinetics tab"></p>

**Files:** Cary CSV (with an acquisition time per spectrum), also several files, e.g. one per day. .DSW/.BSW contain no time.

### Evaluate a time series

1. Click **Files** at the top. Each spectrum becomes a row with name and acquisition time.
2. **Enter the series** (e.g. the concentration) in the row. Fill all spectra without a series at once in the field “… without series: all to”.
3. Turn off saturated spectra with the switch on the right. Elucida does not detect them.
4. Under **Evaluation** choose **Kinetics** and **Spectra** or **Course**.
5. In **Course**, switch on **Fit decay**. You get k and t½ per series.

Absorbance is not corrected for path length or concentration.

### Set up the course

**Wavelength** picks the reading (auto: maximum of the first spectrum). With **Maximum ±** the maximum within λ ± n nm counts. The y axis shows **As measured** or **% of the first**, the **Time unit** is chosen or adapts itself.

Each series is a chip at the top. There you rename, colour, hide or remove it.

**With final value:** switch it on if something remains at the end, for example because the product also absorbs. It needs at least four points, and the curve must visibly level off. If Elucida reports that the points lie above and below the curve in stretches, the equation does not describe them well.

### Titration

1. Enter the equivalents of each spectrum in the **Equiv.** column. Names such as `0.5eq` are recognized.
2. Choose **Titration**, then **Spectra** or **Course**.
3. **Isosbestic points** sets the tolerance for marking them.

Rows with equivalents need no series. Enter the reagent in the **Reagent** field of the caption.

### Binding constant (1:1)

1. Choose **Titration** and **Binding**.
2. Enter **Initial volume**, **c(host)** and **c(guest solution)** with their units.
3. Answer **Host in guest solution** and **Guest absorbs**.
4. Enter the volumes **per addition** or **in total**. **Fill in** sets equal steps, **Calculate from equivalents** works them out.
5. Read **K**, the **95% interval** and the **Largest bound share**.

You may set **Wavelengths** (`372, 505` or `340–600`), otherwise Elucida picks them. The **Path length** matters only for ε, not for K.

### Eyring analysis

1. Choose **Kinetics** and **Eyring**.
2. Either **From the fits**: enter the temperature of each series.
3. Or **Entered**: type T, k and optionally u(k) yourself and choose the **Unit of k**. Without spectra, use **Enter k values (Eyring) …**.
4. **ΔG‡ at** sets the temperature for ΔG‡.

### What do you need for what?

| You want | You need |
|---|---|
| spectra over time | spectra with a series |
| course against time | also acquisition times from the file |
| k and t½ | at least three time points per series |
| Eyring | at least four temperatures |
| K | all details above, a volume per spectrum, at least six different guest concentrations |

### If something is flagged

| Note | Meaning | What helps |
|---|---|---|
| absorbance rises, no half-life | k < 0 | only decays get a t½ |
| Still needed for K: … | a detail is missing | fill in the fields named |
| Only a lower or upper limit of K | the data bound K on one side only | change concentration as the note says |
| The 1:1 model does not fit | systematic deviations, no value | check model and measurement |
| ΔG‡ extrapolated | temperature outside the measured range | report it as such |

### Export

Figure, `…_results.csv` and `…_summary.csv`. Titrations add `…_titration.csv`, plus `…_binding.csv` or `…_eyring.csv`.

Fits, intervals and limits: [How Elucida calculates](methods.en.md#uv-vis-kinetics-tab)

## Fluorescence tab

Absorption and emission in one figure, with the Stokes shift. Optionally lifetime, quantum yield and the rate constants k_r and k_nr.

<p align="center"><img src="screenshots/fluorescence_dark_en.png" width="800" alt="Fluorescence tab"></p>

**Files:** absorption as any UV-Vis file, emission as Cary Eclipse CSV or .FBSW.

### Four steps to the figure

1. Click **Files** at the top and choose the absorption file, then the emission file. λex comes from the emission file. If it is not stated there, enter it.
2. Check the **Band** field of the absorption: it is normalized to 1 there, and λabs is read there.
3. Read the **Stokes shift** and the **Absorbance at λex**.
4. Export with Ctrl+E.

### Adjust the figure

- Enter ε under **Absorption** to show it at the λabs label.
- **Stokes shift in figure** writes the shift at the emission label.
- **Hide scattered light** removes λex and 2·λex.
- The **Band** field under **Emission** limits where λem is searched.
- Under **Images**, load the structure and two cuvette photos (daylight and UV). They are combined with an arrow and λex. Background removal is off for the UV photo.

### Excitation spectrum

Load it in addition (Cary Eclipse CSV or .FBSW). It is drawn dash-dotted. Enter λem for the caption.

### Lifetime and photophysical properties

1. Load the **Decay** as a text file (time, intensity), optionally the **IRF**.
2. Check **Time in file**. Under **Data are** you choose whether they are photon counts; these are weighted by their counting statistics. For whole numbers from an oscilloscope choose **Other intensity**.
3. Under **Fit** choose **1 exponential** or **2 exponentials**.
4. Enter the **Quantum yield Φ** under **Details** if you want k_r and k_nr.

Results appear on the pages **Decay** (fit and residuals) and **Properties**. Export instrument formats (PicoQuant, Edinburgh, Horiba) as text first.

### Quantum yield against a standard

1. Open **⋯** → **Quantum Yield**.
2. Load one dilution series each for **Sample** and **Standard**: emission spectra and the absorption at λex. You can also type A.
3. Enter both refractive indices, Φ of the standard and its source.
4. State whether the spectra are corrected for the detector (required) and in which quantity they come.
5. **Use as Φ of the sample** passes the value to the properties.

### What do you need for what?

| You want | You need |
|---|---|
| Stokes shift | absorption and emission |
| τ | decay |
| k_r, k_nr | Φ and τ |
| Φ | at least four solutions with A < 0.1 per series, corrected spectra |

### If something is flagged

| Note | Meaning | What helps |
|---|---|---|
| A > 0.1 at λex | inner-filter effect possible | measure more dilute |
| scattered light near λem | λem lies within 12 nm of λex or 2·λex | narrow the emission range |
| lifetime at the edge | fit not reliable | check model or start point |
| solution not in the fit | A ≥ 0.1 | prepare it more dilute |

### Export

The figure, and with a decay also `…_decay` (figure), `…_decay.csv`, `…_lifetime_fit.csv`, `…_lifetime_summary.csv` and `…_photophysics.csv`.

Formulas and conditions: [How Elucida calculates](methods.en.md#fluorescence-tab)

## CV tab (cyclic voltammetry)

Cyclic voltammograms become potentials vs. Fc⁰/⁺, peak currents and, if you want, D, k⁰ and the electron count. The figure and methods text are built along the way.

<p align="center"><img src="screenshots/cv_dark_en.png" width="800" alt="CV tab with a scan-rate series and results"></p>

**Files:** Gamry (.DTA), EC-Lab (.mpt), CH Instruments, Autolab NOVA and PSTrace. For other text files, **Choose Columns** opens.

### E½ in five steps

1. **Load measurements.** Drag all scan rates of a compound into the window together. Scan rate and cycles come from the file.
2. **Set the reference.** In the **Reference** card, choose the run with the standard under **Standard in**. Check the type (Fc or Ac₂Fc) and value under **Standard, E°**.
3. **Check the window.** If that run holds exactly one couple, Elucida sets the reference window itself. Otherwise press **Click the peaks in the figure** and click the oxidation and reduction peak of the standard.
4. **Define redox couples.** In the **Redox Couples** card, **Find automatically** searches the first visible run. You can edit the windows.
5. **Read the results.** **Results** lists E½, ΔE_p, peak currents and the current ratio.

> **Check:** The default for Ac₂Fc (+0.49 V vs. Fc⁰/⁺) applies to CH₂Cl₂. Enter your own value for other solvents.

### Where to find the settings

The cards open from the bar below the figure. **Diffusion and k⁰**, **Electron Count n** and **Measurement Conditions** are under **⋯**. Click a measurement name at the top to open its card. Choose the evaluated cycle in the **Cycle** card.

### Files with their own columns

In **Choose Columns**, assign potential and current and add missing units. **Use suggestion** fills in what the column heads name clearly.

The current keeps the sign of the file. The measurement card shows what the file says about it. **Reverse Sign** applies to the figure and evaluation of that measurement.

A .DTA file dropped in the wrong tab is sorted by content: CV to the CV tab, charge/discharge to H-Cell, Bruker BES3T and WinEPR to EPR. You stay on the open tab; a notice with **Show** takes you there.

### Referencing without an internal standard

Under **Standard in** you can instead choose **No reference** (potentials as measured, with an **Electrode** field) or **Manual shift**. With an Fc scale the axis reads "E [V vs. Fc⁰/⁺]". Enter the electrode the potential was measured against, for example Ag/AgNO₃. Gamry files do not state it. Without an entry the axis says “reference electrode (not specified)”.

If you remove the reference run, the reference is empty until you choose again.

### Standard in a run of its own

A run that only serves as reference is left out of the scan-rate analysis. If a scan rate is missing because of that, a note below the results says so.

You can also mark a run in its card with **Contains the standard**. With several groups this applies to all runs of the same group.

The structure of the standard appears above its oxidation peak. Turn it off with **Standard structure**; colour it like its curve with **Standard in curve colour**.

### Reference per measurement

When comparing solvents, every run needs its own standard. Open the measurement and choose **Own standard** or **Own shift** under **Reference**. The couple windows follow.

Under **Group**, enter e.g. the solvent. Each group is a separate series in the plots against scan rate.

### Plots against scan rate

In the **Axes** card, choose under **Plot**:

- **ΔE_p vs. ν**: electrochemical reversibility.
- **i_p vs. √ν** or **i_p vs. ν**: Randles–Ševčík, with a fit line from three scan rates.
- **log i_p vs. log ν**: slope 0.5 means diffusion-controlled, 1 adsorbed.
- **i_r/i_f vs. ν**: chemical reversibility, line at 1.
- **E_p vs. log ν**: trumpet plot, not fitted.

### Diffusion coefficient and k⁰

In the **Diffusion and k⁰** card, enter electrons n, area A, concentration c and temperature. The area is never taken from the measurement file.

For k⁰, Elucida uses the Randles–Ševčík value of D or your **D for k⁰**. Large ΔE_p values also need **α (Klingler–Kochi)**.

A small table per couple says whether D and k⁰ are a result or only "apparent". The tooltip gives the reason.

### Determining the electron count

**Against the Standard:** In the **Electron Count n** card, enter the concentration of the standard, **D of sample** and **D of standard** (from DOSY, for example). The one-electron standard must be in the same voltammogram.

**From Coulometry:** choose the couple and enter **Charge Q** and **Amount N**.

If n cannot be given, the table shows the reason instead of a number.

### Stacking and labelling curves

- In the **Curves** card, choose **Stacked** and the **Gap**. The runs are stacked in their order from top to bottom; **E½ on every curve** labels them.
- **Gradient by scan rate** colours from blue to red.
- **Scale bar** replaces the numbers of the y axis; **Bar length** sets it and you can drag it.
- In the **Text** card, **Potentials in figure** shows E½ per redox couple or the peak potentials.
- In the **Axes** card (y), **US convention** reverses the current and **Current density j** plots per area.

You can drag the **Scan direction arrow** in the figure. In a measurement card you can also attach a structure to that curve.

### Measurement conditions for the SI

Fill in the **Measurement Conditions** card (electrodes, purge gas, instrument, polishing) once; new compounds are prefilled. The card shows what comes from the files and what ACS and Angewandte still expect. Empty fields appear nowhere.

If the compound belongs to a project, enter the setup on the project page under **Details** (card **Cyclic Voltammetry: Setup**). The card in the CV tab then shows the reference and the text.

Scan start and direction reach the caption only with **Start and direction** (**SI Text** tab).

### Pulse voltammetry (DPV, square wave)

Gamry files with the columns "Vstep" and "Idif" load like CV files. You see ΔI against potential; redox couples and scan-rate analysis do not apply.

### What do you need for what?

| You want | Required |
|---|---|
| E½ and ΔE_p | one run and a reference |
| regression vs. √v and log v | at least three scan rates |
| diffusion coefficient D | plus n, electrode area, concentration and temperature |
| k⁰ | plus n·ΔE_p of at least 66 mV |
| electron count n | standard in the same voltammogram, both concentrations and both D, or Q and N |

### If something is flagged

| Note | Meaning | What helps |
|---|---|---|
| peak at the window edge | the real peak may lie outside | widen the window |
| two waves in the window | the row counts nowhere | split the window between the waves |
| Rows with short baseline | i_p slightly too small | extend the window towards the start of the forward peak |
| Rows without baseline | too little current before the peak; the run is left out of the regressions | widen the window |
| D or k⁰ "apparent" | not reversible at every scan rate, or no iR compensation | do not report as a result; the tooltip gives the reason |

### Export

Figure as PDF, SVG or PNG, plus `…_results.csv`, `…_rate_fits.csv`, `…_electrons.csv` and `…_methods.txt`. Copy the methods text on the **SI Text** tab and append it to the "Cyclic Voltammetry" paragraph of your SI.

*Formulas, thresholds, references and checked accuracy: [How Elucida calculates](methods.en.md#cv-tab-cyclic-voltammetry).*

## SEC tab (spectroelectrochemistry)

UV-Vis spectra during a potential scan: each spectrum gets its potential. From this you get a spectral series, the course at one wavelength or a heatmap.

<p align="center"><img src="screenshots/sec_dark_en.png" width="800" alt="SEC tab"></p>

**Files:** B&W Tek BWSpec text exports and the Gamry **.DTA** of the potential scan. Also merged UV/Vis/NIR exports (`*.Abs8.txt`, `*.Raw8.txt`).

### Get a spectral series

1. Add the spectra and the potential file. They are matched by clock time.
2. If the instrument clock differs, click the chip of the potential file and enter the **Time offset**.
3. Under **Spectra** choose start, end and intermediates.
4. Under **Bands** click **Click in the figure** and set the labels.
5. Export with Ctrl+E.

### Highlight intermediate species

**Add intermediate** highlights spectra in between in green, further ones in orange, purple or teal. Enter a potential, or a number without potentials. A click on a curve picks its spectrum. The names appear in the caption.

### Views

- **Spectra:** start blue, end red, the rest grey. Or **Colour gradient by potential**. Also **Difference to first spectrum** and **Zero at 780–820 nm**.
- **A vs. E:** with **Apparent E½ (Nernst fit)**. CV values take precedence.
- **Heatmap:** the whole series in one picture, with selectable **Colour map** and **Colour up to**.

### Merged files without times

These files contain no times. The series first runs by number, without potentials. A potential comes only from what you give: click the chip of the spectra and choose **Potential from**: start + interval, or a table number → time or potential. Then switch on **Details confirmed**.

### Reference the potential axis

Under **Reference** the axis stays as measured, is shifted by **E(Fc⁰/⁺) measured**, or follows the CV tab with **Reference from CV tab**. Here too you enter the electrode yourself; Gamry files do not state it.

### Enter numbers

Separate several values by semicolons: `0,45; 0,60` or `0.45; 0.60`. Unclear input such as `0,45,0,6` is rejected with a note.

### What do you need for what?

| You want | You need |
|---|---|
| spectral series, heatmap | spectra |
| potentials for the spectra | Gamry file or confirmed assignment |
| A vs. E, Nernst fit | potentials |

### Export

Figure and CSV. For the heatmap the CSV holds the matrix.

Rules for files, assignment and Nernst fit: [How Elucida calculates](methods.en.md#sec-tab-spectroelectrochemistry)

## H-Cell tab (charge–discharge cycling)

Charge–discharge runs become capacity per cycle, Coulombic efficiency and retention, plus potential curves. A second page evaluates electrolyses.

<p align="center"><img src="screenshots/hcell_dark_en.png" width="800" alt="H-Cell tab with capacity against cycle"></p>

**Files:** Gamry "Cyclic Charge Discharge", the main file with the capacity table. Elucida reads the step files `CHARGE_#n.DTA` and `DISCHARGE_#n.DTA` from the folder `CHARGE_DISCHARGE` next to it.

### Cycling stability in four steps

1. **Load the measurement** with **Files** or drag it in. Elucida copies it and its step files to `data/hcell/<name>/`.
2. **Check the theoretical capacity.** The **Cycles** card shows the value from the file in grey. Enter your own per measurement; clearing the field restores the file value.
3. **Decide on the first cycle.** In the measurement card, **Leave out the first cycle** is on for new measurements.
4. **Read the results.** A table per cycle, a summary per measurement and the tiles **Retention** and **Coulombic eff.**

Leave out the first cycle if both half-cells were filled with the neutral compound and it only sets the state. It stays pale in the figure and grey in the table.

### Capacity against cycle

Under **Unit**, choose **% of theory** or mAh. The 100 % are the theoretical capacity *Q*(theo) of each measurement; it comes from the file, and you can overwrite it in the **Cycles** card. **Coulombic efficiency** switches the right axis; set its upper limit with **Efficiency up to** in the **Axes** card. Your own y maximum applies per quantity (%, mAh, V).

Several visible measurements share one figure, one colour each. In % you can also compare cells of different capacity.

### Viewing potential curves

In the **Cycles** card choose **Potential**. Charge and discharge curves of the selected measurement are drawn against true time; the axis is broken between non-adjacent cycles.

Leave **Cycles** empty for an automatic selection, or enter them (e.g. `1, 2, 50-52`). Under **Reference** you can enter e.g. `Ag0/+`.

### Fitting the capacity loss

Under **Capacity Loss (Fit)** choose **Linear** or **Exponential**. Under **Cycles**, choose **Last** with **Number of cycles**, or **All evaluated**. A first cycle that is left out does not count.

You get the loss in % per cycle and per day with standard error and R². **Fit in the figure** draws it.

### Voltage and energy efficiency

Under **Recorded Potential**, choose **Cell voltage** or **vs. reference** for each measurement. Only the cell voltage gives voltage and energy efficiency, otherwise only the difference of the mean potentials. The switches **Voltage efficiency** and **Energy efficiency** add them to the figure.

### Interrupted and older measurements

If a run ended before the set number of cycles, a note below the figure quotes the stop reason. The last cycle then does not count. If it was complete, turn off **Leave out the interrupted last cycle**.

Older evaluations show "Evaluated by an earlier rule". They change only with **Re-evaluate**.

### Evaluating an electrolysis

1. Load a current–time measurement as above. It appears on the **Electrolysis** page.
2. In its card choose the run without substrate under **Blank** and, if needed, the time window (**Charge from** … **to**).
3. For the faradaic yield, enter the **Amount** of product and **Electrons per Molecule**.

The yield has an uncertainty only if you enter one for the amount. The **Conditions** card holds the potential reference, concentration and electrolyte for the caption.

### What do you need for what?

| You want | Required |
|---|---|
| potential curves | the step files |
| voltage and energy efficiency | step files and the entry **Cell voltage** |
| capacity-loss fit | three evaluated cycles with a discharge |
| loss per day | plus the time at the end of each discharge |
| faradaic yield | amount of product and electrons per molecule |

### If something is flagged

| Note | Meaning | What helps |
|---|---|---|
| run ended early | the last cycle may be incomplete | check the switch at the measurement |
| Evaluated by an earlier rule | first and interrupted last cycle count | **Re-evaluate** |
| Cycle n: … missing – not drawn | a step file is missing | put the file in `CHARGE_DISCHARGE` and reload |
| no fit, only … evaluated cycles | fewer than three cycles with a discharge | include more cycles |
| loss per cycle only | the end of the discharge is missing in the data | use the loss per cycle |
| Missing for the faradaic yield | entries incomplete | fill in the named fields |
| The current changes direction | part of the charge flows back | check the time window |
| Without a blank | background charge is included | load a blank |
| Faradaic yield above 100% | entries do not fit together | check amount, z and charge |

### Export

Figure, `…_cycles.csv`, `…_summary.csv` and, with a fit, `…_fade.csv`. Electrolyses give their own figure and `…_electrolysis.csv`. Caption and methods text are on the **SI Text** tab.

*Formulas and rules: [How Elucida calculates](methods.en.md#h-cell-tab-chargedischarge-cycling).*

## EPR tab (CW EPR)

Overlay CW EPR spectra, correct the baseline, simulate S = ½ and evaluate measurement series. The figure and methods text are built along the way.

<p align="center"><img src="screenshots/epr_dark_en.png" width="800" alt="EPR tab with a spectrum and simulation"></p>

**Files:** Bruker BES3T (.dsc + .DTA, e.g. Magnettech ESR5000, Elexsys), Bruker WinEPR (.par + .spc, field sweep in gauss) and two-column text (e.g. the Magnettech MS400 export). 2D files give one spectrum per row.

### Loading and displaying spectra

1. Drag the files into the window or choose **Add** → **Measurement …**.
2. Click the measurement at the top and check frequency, temperature, modulation and power in its card.
3. In the **View** card choose **Overlaid** or **Stacked**, and **Normalize** if needed.
4. Set mT or G in the **Axes** card under **Field unit**. Hover over the spectrum to see B, g-factor and intensity.

For text files Elucida reads the frequency from the file name (e.g. `-9p412345-`). If the file states no field unit, one is assumed; confirm it under **Field unit of the file**.

### Labelling and ordering series

For labels, open the **Text** card, press **Click in the figure** under **Labels at Field Values** and then click the spectrum.

In series, **Name curves by** in the **Curves** card picks name, time or temperature, and **Colour gradient** sets the colouring. Stacked, the name stands to the right of each curve. Rename in the **Name** field; **Reverse order** is in the context menu of a measurement.

### Subtracting a dark spectrum

In the measurement card choose the run before irradiation under **Dark spectrum**. **Factor** scales it. **Use for all measurements** applies it to the whole series and hides it in the figure.

### Correcting the baseline

In the **Correction** card choose under **Baseline**:

- **Polynomial** for weakly curved baselines, from the edges or from signal-free ranges.
- **Smooth** for a broad background. The **Width** must exceed the broadest real line.
- **Spline** through at least two short signal-free ranges.

Use a dark spectrum if the background is as narrow as the signal. Below, you hide ranges and smooth; ranges can be dragged in the figure.

### Overlaying an EasySpin simulation

Save it as two-column text (B in mT, intensity), e.g. with `writematrix([B(:) spc(:)], 'sim.txt', 'Delimiter', '\t')`. Load it with **Load simulation …**.

In its card choose the **Measurement** it is scaled to. **ΔB** shifts it. Under **EasySpin parameters** you can load the parameter lines (`Sys.D = [D E]; …`) and show them with **D and |E| in the figure**. S, g, D and E from the parameter lines and a **ΔB** you set appear in caption and methods text.

### Simulating and fitting S = ½

1. Click **Simulate S = ½** in the measurement card.
2. Add the nucleus groups with **Add nucleus** (number, nucleus, coupling in mT).
3. Set g, **ΔB_pp** and **Lorentzian fraction** roughly. To fit the fraction too, turn on **Fit Lorentzian fraction**.
4. Click **Fit to measurement**. The quality is shown below.

If several species overlap, **… Fit together** fits them all at once; set each roughly first. The fit reports no uncertainties.

### Fractions of several species

All simulations of a measurement are scaled together and their fractions shown. In the **Simulation** card turn on **Sum of components**, **Residual (measured − sum)** or **Simulation below the measurement**.

Fit g, A, D/E and linewidths of powder spectra in EasySpin; Elucida only determines the fractions.

### Calibrating the field

1. Fit a reference (e.g. TEMPO) with an S = ½ simulation.
2. Open the **Field and Temperature** card via **⋯** and choose it under **Field calibration**.
3. Set **g of the reference** (default 2.0055, TEMPO in MeCN).

The field shift applies to all other measurements. **Scale to frequency** and **T correction** are there too.

### Following the intensity of a series

1. In the **View** card choose **Course** and, under **Intensity against**, **Time**, **Temperature** or **Number**.
2. In the **Evaluation** card set **Quantity** to **Double integral**, **Peak-to-peak** or **Gaussian fit to feature**. The card takes the place of **Simulation** in the bar.
3. If needed, limit the **Field window** and turn on **Times T (Curie correction)**.

Time counts from the earliest spectrum in the tab, the dark spectrum included.

### Decays and Arrhenius

For isothermal decays: view against **Time**, turn on **Fit decay**. Each temperature with at least three spectra gets a rate constant. **Fit up to loss** restricts the fit to the start of each series. Use **With final value** for curves that do not fall to zero (at least four points).

Under **Intensity against**, **Arrhenius (ln k, 1/T)** gives E_a and ln A.

### Decay while heating

For a ramp at constant heating rate: against **Temperature**, turn on **Fit decay**. You get E_a and A. The **Objective** "as script" is only for comparison with old numbers.

### Counting spins

1. In the **View** card choose **Spin count**.
2. In the **Evaluation** card, enter the reference values under **Known Concentrations** and choose the **Unit**. An empty field shows **Sample**.
3. Read the sample concentrations under **Results**.

All spectra must be recorded under equal conditions and unsaturated. References may be hidden.

### Spin density and hyperfine couplings from a calculation

Choose **Add** → **Calculation (DFT) …** and give an open-shell Gaussian 16 or ORCA output. For the surface you also need a Molden or cube file of the same geometry (**Orbitals**).

For ORCA couplings the input needs an `%eprnmr` block:

```
%eprnmr
  Nuclei = all H {aiso, adip}
  Nuclei = all N {aiso, adip}
end
```

The settings are in the **Calculation** card (among them **Surface**, **Isovalue**, **Opacity**, **Colours**, **Unit**), the results on two tabs:

- **Spin Density** shows the surface on the molecule and each atom's share in percent.
- **Hyperfine** shows calculated isotropic couplings. To compare, choose your S = ½ simulation under **Simulation**, select a group and click its nuclei in the figure (Shift + frame for several).

A second click releases a nucleus. Drag labels and rotate the molecule. **Signs** shows signed values in the figure; **Dipole coupling in the table** adds the principal values.

The table shows two values. ***A*<sub>iso</sub>** is the total value, compare this one with the experiment. ***A*<sub>FC</sub>** is the Fermi contact part only. For metals they can differ a lot. Figure and EasySpin script use *A*<sub>iso</sub>. If the output gives no total value (e.g. Gaussian), *A*<sub>FC</sub> is used. If the ORCA calculation uses `NoPop`, there are no spin populations; the couplings are shown all the same.

**Save EasySpin script …** writes a start script for `garlic`. Set the line width `Sys.lwpp` yourself.

### What do you need for what?

| You want | Required |
|---|---|
| g-factor | microwave frequency and an S = ½ simulation |
| calibrated g-factors | a fitted reference |
| intensity against time or temperature | time or temperature in the files |
| k and Arrhenius | at least three spectra per temperature; a 95 % interval for E_a only from three temperatures |
| spin concentration | at least one reference of known concentration |
| spin density surface | output and a Molden or cube file |

### If something is flagged

| Note | Meaning | What helps |
|---|---|---|
| The file does not state the field unit | unit assumed | confirm or change under **Field unit of the file** |
| dark spectrum recorded with different … | frequency, modulation or power differ | choose a matching dark spectrum |
| The files do not contain this value | no time or temperature | choose **Number** under **Intensity against** |
| The measurements differ in: … | spin count under different conditions | check the measurement conditions |
| Nucleus not recognized | notation unclear | e.g. `2 14N 0.65` or `2 I=1 0.65` |
| no fit (at least three points needed) | too few spectra per temperature | load more spectra |
| Field calibration from …: its measurement was removed | the shift still applies | choose **Field calibration** anew or turn it off |

### Export

Besides the figure, Elucida writes each measurement as text (B in mT, intensity) for `load(...)` and `esfit`, the series as `…_intensity.csv`, and the script `…_easyspin.m`. A calculation adds both its figures.

In the caption (**SI Text** tab) choose **Couplings in** MHz, mT or G. **Acquisition parameters** adds frequency, modulation, power, scans and temperature.

*Formulas, conventions and reading rules: [How Elucida calculates](methods.en.md#epr-tab-cw-epr).*

## X-Ray tab

CIF files become ORTEP figures, tables of crystal data and parameters, and a suggested caption. A packing figure, a powder pattern and a comparison with a calculation are optional.

<p align="center"><img src="screenshots/xray_dark_en.png" width="800" alt="X-Ray tab with an ORTEP figure"></p>

**Files:** one or more **CIF** files. Each `data_` block with atoms becomes one entry and one column in the tables. You need no other software.

At the top right you switch between **Figure**, **Distances**, **PXRD**, **HOMA**, **Tables** and **Caption**. Cards open from the bar at the bottom, more under “⋯”.

### Five steps to a figure

1. **Load the CIF** with **Files** or by drag & drop. Elucida completes the molecule by symmetry. Generated atoms carry a superscript (C1ⁱ), and the operation is given as a footnote.
2. **Set the view.** Drag to rotate, right button to pan, mouse wheel to zoom. **Reset view** returns to the orientation with the least overlap.
3. **Hide what you do not need**, for example under **Atoms** with **Hide solvent** or **Hide counterions**.
4. **Keep values.** Under **Measure**, click 2, 3 or 4 atoms (or type their names into **Atoms**), then **Add to Table**.
5. **Export.** The view you set is stored per structure.

### Atoms, fragments and disorder

- **Disorder:** at first only the major part is shown. You can choose all parts or the minor part.
- **Solvent and counter-ions:** Elucida recognizes the common ones by their formula (THF, Et₂O, CH₂Cl₂, toluene …; OTf⁻, BF₄⁻, PF₆⁻, BArF⁻ …).
- **Single atoms** (for example single H atoms): pick them in the figure or the list. **Hide in figure** removes them.
- **Labels per atom:** double-click the atom or use **Label on/off**. Shift + drag a box changes several at once.
- Drag labels with the mouse. Under **Labels** you find **Labels for** (“All but H” or “Heteroatoms only”), **Label size** and **Label colour** (black or like the atom).

### Appearance

Under **Style** choose Mercury (shaded ellipsoids) or Olex2 (flat). There you also set **Ellipsoids** (default 50 %), **Bond thickness**, **Background** (white, transparent, colour; also for Word) and the atom colour of each element.

### Bulky groups as wireframe

1. Click the bond to the substituent, core atom first (for example N, then C_ipso).
2. Press **As wireframe**. Everything behind it is drawn as thin lines in the element colours, without H atoms and labels.

If the bond is part of a ring (spiro atom), the ring system behind the first atom is used. **Undo wireframe** reverts this.

### Distances, angles and torsion angles

- 2 clicked atoms give a distance, 3 an angle, 4 a torsion angle. Where atoms overlap, the front-most one wins.
- Values with s.u. are taken exactly from the CIF, for example 1.392(3). Elucida never estimates an s.u. itself.
- A value missing from the CIF is calculated from the coordinates and marked as having no s.u.

### Tables and caption for the SI

- **Tables:** crystal data and structure refinement (one column per compound) plus selected bond lengths and angles. You can enter an internal reference and the CCDC number. Table labels are in English.
- **Copying:** **Copy crystal data** and **Copy parameters** keep italics and sub- and superscripts in Word.
- **Caption:** Elucida suggests an English text with the selected parameters and symmetry codes. **Copy caption** takes it over.

### Comparison with a calculation

1. Under “⋯”, open **Comparison with Calculation**.
2. Under **Calculation**, choose a geometry from the DFT tab. Or load an xyz file or an ORCA or Gaussian output with **From file …**.
3. If the crystal contains further molecules, choose the matching part under **Fragment**. With disorder, choose one part under **Atoms**, **Disorder**.
4. Switch on **Calc. column** and, if you like, **Δ column** (calc. − X-ray).

Atoms are assigned via the bond network only, never by distance or order. Check the **Assignment** (CIF label ↔ atom of the calculation). It is stored with the compound.

### Packing and distances between molecules

1. Under **Packing**, choose **Unit cell** instead of **Molecule**.
2. Set **View** (along *a*, *b* or *c*) and **Molecules**: **Centroid inside** or **Touching it**. You can also rotate with the mouse.
3. Under **Distances Between Molecules**, switch on the suggested contacts. They appear as dashed lines with a value.
4. Your own distances: click two atoms of different molecules and press **Show distance**.

The page **Distances** lists the shown distances with symmetry codes. Distances in the packing are calculated from the coordinates and carry no s.u.

### Powder pattern (PXRD)

Elucida calculates the pattern from the structure. It is **not a Rietveld fit**, and nothing is fitted.

1. Under “⋯”, open **Powder Pattern**.
2. Choose **Radiation** (default Cu Kα) and, if needed, **FWHM**, **Lorentz fraction η** and **Range 2θ**.
3. To compare, load an `.xrdml`, `.xy`, `.xye` or other text file with **Add measurement …** (2θ in degrees, intensity). An `.xrdml` file names its tube, and the anode is set accordingly.
4. Under **Arrangement**, choose **Stacked** or **Overlaid**.

A **Zero point** shifts only the calculated reflections. A powder measured at room temperature usually shows the reflections at slightly lower 2θ, because the cell expands. This is not corrected.

### Aromaticity (HOMA)

Under “⋯”, open **Aromaticity (HOMA)**. The page **HOMA** gives one value per planar 5- to 7-membered ring. Under **Parameters** choose HOMA or HOMAc. **Values in figure** puts the number at the ring centre, where you can drag it.

### What do you need for what?

| You want | What it takes |
|---|---|
| Figure and tables | a CIF |
| Values with s.u. | `_geom_bond`, `_geom_angle`, `_geom_torsion` in the CIF |
| Torsion angles with s.u. | set `CONF` in Olex2/SHELXL and refine again |
| Comparison with calculation | a geometry with the same composition and connectivity |
| PXRD against a measurement | a text file with 2θ and intensity |

### If something is marked

| Message | Meaning | What helps |
|---|---|---|
| “not in the CIF – calculated from the coordinates, without s.u.” | the parameter is missing from the CIF | for torsion angles set `CONF` and refine again |
| “No symmetry operations in the CIF …” | shown as P1, the molecule may be incomplete | check the CIF |
| “Polymer/network: …” | growing stopped | the model is incomplete, describe the figure accordingly |
| “Non-positive definite …” | atom drawn as a sphere from U_iso | check the refinement |
| “Different composition …” or “Different bond network …” | nothing assigned to the calculation | check the atoms named, **Fragment** and disorder |
| “Equally good assignments give different values …” | the assignment is not unique | check the parameters named |

### Export

One figure per structure (PDF and SVG vector, PNG), plus `…_crystal_data.csv`, `…_parameters.csv`, `…_contacts.csv` (packing), `…_tables.xlsx` and `…_captions.txt`. PXRD and packing are exported as `…_pxrd` and `…_packing`, HOMA as `…_HOMA.csv`.

You choose what goes into the Word SI with the cards in the **Export** tab.

*Reading rules, formulas, conventions and references: [How Elucida calculates](methods.en.md#x-ray-tab).*

## DFT tab

This tab shows geometries and calculations from ORCA and Gaussian: molecules, orbitals, energies, NICS, ACID, NBO and HOMA. It also produces the SI text and the energy table.

<p align="center"><img src="screenshots/dft_dark_en.png" width="800" alt="DFT tab with a molecule and orbitals"></p>

**Files:** xyz (also trajectories; the last frame is shown), outputs of ORCA 6 and 7.0 (`.out`) and Gaussian (`.log`). For orbitals, Molden or cube files.

At the top right you switch between **Figure** and the result pages (for example **Charges**, **Energy Table**, **SI Text**). Cards open from the bar at the bottom, more under “⋯”.

### Four steps to the SI block

1. **Load an output** with **Files** or by drag & drop. An input file of the same name next to it (`.inp`, `.gjf`, `.com`) is copied along.
2. **Orient the molecule** and pick a style: Mercury, Olex2, ball and stick like the ORCA manual, IboView or line drawing.
3. **Check the SI text.** The page **SI Text** shows charge, multiplicity, point group, coordinates and energies, with any warnings.
4. **Take it over** with **Copy SI text**, **Save Word …** or through the SI section.

### Measuring and orienting the geometry

- The mouse works as in the X-Ray tab. 2, 3 or 4 atoms give a distance, angle or dihedral.
- Under **View** you rotate in steps, point a bond in a direction or set a **Plane face-on**.
- **From behind** flips the molecule. **Like the drawing** orients it like your ChemDraw structure.

### Renumbering atoms

1. Open **Numbers** and press **Renumber**.
2. Click the atoms in the order you want. **Undo last** takes back one click.
3. **Apply** puts these atoms first, the others keep their order. With **H atoms follow their atom**, each H comes right after its atom.
4. **Save xyz …** writes a new file, only reordered. The loaded file stays unchanged.

### Taking over the numbering of a template

Under **Like a Template**, choose another geometry in the tab or a crystal structure from the X-Ray tab and press **Take over numbers**. A CIF also passes on its atom names (for example C1, H3A). If there is an equally good alternative, Elucida names the atoms concerned.

### Charges and spin populations

The page **Charges** shows Mulliken and Löwdin charges (Gaussian: Mulliken) and, where printed, spin populations. **Include in SI** adds the table to the SI export. Hirshfeld is not read yet.

### Energy table and coordinates

The page **Energy Table** collects, per calculation, the data required by ACS, Org. Lett. and Angew. Chem.: N_imag, E_el, E_nuc, H, G and the corrections. A value the output does not print stays a dash.

**All as xyz …** writes all structures into one xyz file. ACS requires machine-readable coordinates; a table in the SI is not enough. The page names missing input files, and **Input files** at the top counts those present; a click on it shows the table.

If an ORCA calculation contains `%tddft`, its final energy is that of an excited state (state 1 unless specified). The tab names the state and the SCF energy, and the SI text and the note below the energy table say so. For ground-state energy profiles and composite energies, use a calculation without `%tddft`.

For ADC(2), EOM-CCSD and STEOM-CCSD it depends on the ORCA version whether the final energy is that of the ground state or of an excited state; the tab checks this with the numbers in the output. ROCIS prints a value from the ROCIS step, not the SCF energy; do not compare it with other energies.

H, G and frequencies appear only if they belong to the final geometry. If an optimization has only a Hessian at the start (`Calc_Hess`), run a `Freq` calculation with the optimized geometry.

For open-shell calculations the SI text gives ⟨S²⟩ as printed with the ideal value. For broken symmetry it gives *M*_S and the multiplicity of the high-spin start.

### Showing orbitals

1. Open **Orbitals** and load a Molden or cube file with **Load orbitals …**.
2. Switch on the orbital you want in the list. Get more under **Another orbital from the Molden file**.
3. Under **Surface**, choose **Share of density** (default 80%) or **Isovalue** (default 0.01).

After a change, the old surface stays until the new one is ready. **Cancel** keeps the old one and says so below the selection.

Natural orbitals (file name with `.uno`, `.unso`, `.nat` or `.mp2nat`) have an occupation but no orbital energy and no HOMO or LUMO. Keep that part of the name.

### Orbital overview as one figure

1. Orient the molecule in the single view. View, size, surface and colours apply to all orbitals.
2. In the **Orbitals** topic, press **Orbital overview**.
3. Choose the **Range**: **HOMO/LUMO** (for example HOMO−3 to LUMO+3) or **Numbers**.
4. Leave out single orbitals with their switch. You can also invert their sign.
5. Under **Figure**, set **Columns**, **Order**, **Width** and the lines **Below each orbital**.

The calculation runs in the background. The overview needs a Molden file. Without one, the loaded cube files are shown, with no energy or occupation.

Export works as SVG, PDF, PNG or PPTX. **Also one SVG each** additionally writes every orbital to its own file, all the same size. For the SI, Elucida arranges the figure anew for A4.

### Active space (multireference)

**Active space** shows all active orbitals with their occupation. The ORCA output of the same geometry is the reliable source. Without it, the fractional occupations of the Molden file count, and active orbitals with exactly 2 or 0 electrons are missing.

Elucida does not read averaging and weights of state-averaged CASSCF. Add them to your text yourself.

### Multireference results (ORCA)

Under “⋯”, open **Multireference** and choose method and block under **Result** (CASSCF, SC-NEVPT2, QD-SC-NEVPT2, SORCI). **Singlet**, **Triplet** and **Sign** give ΔE_ST with the equation shown. A block goes into the SI only with the switch **Include in SI** on the result page.

CASSCF is read from ORCA 5.0, 6 and 7.0, NEVPT2 and SORCI from ORCA 6. If several states were averaged, the occupation table says so.

### Energy profile

An energy profile compares several compounds. You therefore build it in a reaction path of the project under **Computational Chemistry**, not in the DFT tab.

- Each species (opt/freq) gets a label, step and path.
- Under **Energy**, choose **Quantity** (ΔG, ΔH, ΔE), **Unit** and **Reference**, the level with the value 0.
- **Load single points** applies a higher method. Matching uses atoms and coordinates, never file names.
- **Add calculation to sum** turns a level into a sum, with a count per calculation.
- **Add IRC …** shows ORCA IRCs. The file `<name>_IRC_Full_trj.xyz` must lie next to the output.
- For multireference levels, choose **Method** and **State** per level.
- In ΔG and ΔH a CASSCF or NEVPT2 level without a frequency calculation is missing, and its cell in SI and CSV stays empty. In ΔE it is there. For G and H load the calculation as a single point on a geometry with frequencies.

### Composite energies

1. Under “⋯”, open **Composite Energies** (the same in a reaction path).
2. Choose the **Equation**: **Single point + thermal correction** or **Plus solution minus gas phase**.
3. Load the single-point outputs. You can change the assignment per calculation.
4. In the profile, choose the composite energy under **Energy**.

Your own terms (numbers entered by hand) need a name and an origin and are marked everywhere. A difference is called ΔG_solv only if the solution calculation uses SMD.

### NICS

**Files:** Gaussian NMR outputs with ghost atoms (Bq), for example from py.Aroma.

1. Under “⋯”, open **NICS** and press **Load Gaussian NMR …**.
2. Enter the optimization method under **Method of the geometry**; the NMR output does not contain it.
3. Read points and scan on the page **NICS**. The scan shows NICS in black and NICSzz in red.

**3D NICS:** if the ghost atoms lie on a regular grid, Elucida also joins several partial calculations. You see two isosurfaces: deshielded (default +5 ppm, red) and shielded (default −15 ppm, blue). Set isovalue, colour and opacity for each. With both a scan and a grid loaded, **Figure** selects what the view shows. Export and SI contain both.

### ACID

The isosurface of the anisotropy of the induced current density (ACID, Herges/Geuenich) with the arrows of the AICD program. Elucida computes none of it.

**First, outside Elucida:**

1. Run a Gaussian NMR calculation with `NMR=CSGT IOp(10/93=1)` (all orbitals) or `IOp(10/93=2)` (selected orbitals). Gaussian then writes the auxiliary file `….txt`.
2. Run AICD with POV-Ray input, for example `AICD --povrayinput -c -m 2 -s -b 0 0 1 calc.log`.

Options: `-m 2`/`4` with arrows, `-b` magnetic field direction, `-l` isovalue, `-p` grid points, `-s` smoothed surface, `--maxarrowlength` leaves out long arrows.

**In Elucida:**

1. Under “⋯”, open **ACID** and press **Load ACID files …**.
2. Choose `Isoober.inc` from the folder `<name>.d`. `Molekuel.inc` from the same folder comes along.
3. Add the Gaussian output of the CSGT calculation and fill in **Method of the geometry**.
4. Adjust the surface (**Colour**, **Opacity**) and the arrows (**Size**, **Arrow density**, **Magnetic field B**).

**Reading:** with B pointing towards the viewer, a diatropic ring current runs clockwise, a paratropic one anticlockwise. Elucida does not classify it.

Instead of AICD, a Gaussian cube with the ACID scalar field also works: surface only, no arrows.

### NBO

**File:** an output of ORCA 6 or 7.0 with an NBO 7.0 analysis (`! … NBO` and a `%nbo` block with `NBOKEYLIST`).

1. Under “⋯”, open **NBO** and press **Load NBO output …**.
2. Under **Atoms** and **Bonds**, choose what the figure shows. **Threshold**, **Elements** and **Decimals** are set there.
3. Read the pages: resonance structures, NPA, NBO list, E(2), NRT, Wiberg, SI text.

What appears depends on the keywords:

| You want | What it takes |
|---|---|
| NPA and NBO list | always there |
| E(2) | the default second-order analysis |
| NRT bond orders and weights | `NRT` |
| drawn resonance structures | `NRTCML`, and `<FILE>-nrt.cml` next to the output |
| Wiberg indices | `BNDIDX`, e.g. `NBOKEYLIST = "$NBO NBO BNDIDX NRT NRTCML $END"` |

**Open shell** (doublets, for example radical cations): **Atoms** offers the spin density, and **Spin** chooses total, α or β.

### Aromaticity (HOMA) from a calculation

As in the X-Ray tab, from the calculated geometry. If there is a NICS calculation of the same geometry with Bq above a ring centre, NICS(0), NICS(1) and NICS(1)zz appear in the same row.

### If something is marked

| Message | Meaning | What helps |
|---|---|---|
| Warning that the calculation did not end normally | aborted or file incomplete | repeat the calculation or load the complete file |
| “Imaginary frequencies …” | not a minimum, H and G do not refer to a minimum | reoptimize; for a transition state one is expected |
| “3D NICS: … Are partial calculations missing?” | the grid is incomplete | load all parts together |
| “The file gives no HOMO …” | fractional or unknown occupation | choose the range by **Numbers** |
| “Solvent counted twice …” | the single point already contains it | choose another term or equation |
| NBO file refused | other NBO version, Gaussian/GENNBO, or multiplicity 3 or higher | use ORCA 6 or 7.0 with NBO 7.0 |

*Conventions, reading rules and formulas: [How Elucida calculates](methods.en.md#dft-tab).*

## Cluster connection

In the project under **Computational Chemistry**, the cluster view sits next to the reaction paths. It shows running and finished calculations and fetches results. With a path open, the status card in the path list (☰) leads there. It works with any Linux server you log in to with an SSH key.

### What Elucida may do on the server

- Elucida only calls your system's `ssh` and reads neither keys nor passwords.
- On the server it runs only `squeue`, `sacct`, `find` and `cat`. Jobs cannot be started or cancelled, and there are no free commands.
- Only your **public** key goes to the server. The private key stays on your computer.
- Elucida never accepts an unknown server by itself.
- Host, user and folder stay in the local settings, never in the project.

### Requirements

- **Server:** Linux, login with an SSH key. A second factor on every login does not work, because Elucida checks in the background.
- **Job list:** Slurm with `squeue` and `sacct`. Without Slurm or without accounting, the check reports an error. **Show folder** and **Fetch results** still work; you then enter the folder by hand.
- **Your computer:** OpenSSH. macOS and Linux include it; on Windows 10/11 it is the optional feature “OpenSSH Client”.
- Elucida does not use PuTTY or Pageant. Convert a PuTTY key (`.ppk`) to the OpenSSH format first.

### One-time setup

1. Create a key if you have none (with a passphrase):

   ```bash
   ssh-keygen -t ed25519
   ```

2. Add the **public** key (`~/.ssh/id_ed25519.pub`) on the server the way your computing centre asks for: through its portal or application form, otherwise with `ssh-copy-id user@host`.
3. Log in once in a terminal and confirm the server's fingerprint:

   ```bash
   ssh user@host
   ```

4. Load the key into the agent so that no passphrase is asked for.
   - macOS: `ssh-add --apple-use-keychain ~/.ssh/id_ed25519`. So that this survives a restart, put into `~/.ssh/config`:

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

6. In Elucida, open the cluster view and enter host and user under **Access**. If the server needs a VPN, it must be running.

The host can also be a name from `~/.ssh/config`, which then holds for example `Port`, `IdentityFile` or `ProxyJump`.

### Watching jobs and fetching results

1. Pick a job, or enter the folder, and press **Show folder**.
2. Tick the files. `.out` and `.xyz` are preselected.
3. Choose the **Target**, a compound or a reaction path.
4. Press **Fetch results**.

Outputs and xyz are added to the target as calculations; everything else goes to `data/dft`. `.gbw` and `.hess` are not offered.

### Checks and notifications

- While the app is open, it checks every 2 minutes (Windows: every 15 minutes). **Refresh** checks at once.
- Finished jobs are reported in other tabs too. When Elucida is not in the foreground, a system notification follows (**Report finished jobs** under **Access**).
- Finished jobs stay in the list for 7 days.
- On macOS and Linux the connection stays open for 3 minutes after the last check (`~/.ssh/elucida-…`), which spares the login node.
- On Windows every check is a new login, hence the longer interval.
- `sacct` only runs at start, on **Refresh** and when the job list changes.

### If it does not work

The message from `ssh` is shown at the bottom of the cluster view. If the server refuses the login, Elucida pauses the automatic checks, because some computing centres block an IP after a few failed attempts. After fixing it, continue with **Refresh**.

| Message | Cause and fix |
|---|---|
| `Host key verification failed` | Server not confirmed yet: step 3. If its key changed, ask the computing centre first, then `ssh-keygen -R host`. |
| `Permission denied (publickey)` | Key not in the agent (`ssh-add -l` does not list it: step 4) or not added on the server. |
| Timeout, `Could not resolve hostname` | Server not reachable: check VPN or network. |
| `command not found` for `squeue` or `sacct` | No Slurm on the server: enter the folder by hand. |
| Files missing while the job runs | The job works in a local folder of the compute node (`/scratch`). Elucida only sees shared folders, so results appear once the job has copied them back. |
| `find: -printf …` | No GNU `find` on the server, so it is not a Linux system. |
| “… arrived incomplete and was not added.” | Transfer broke off: fetch again. |

## Other tab

This is where finished figures from other programs go into the SI, for example a plot of your own. Elucida does not change them.

<p align="center"><img src="screenshots/other_dark_en.png" width="800" alt="Other tab with an external figure"></p>

**Files:** PDF, SVG and PNG.

### Into the SI in four steps

1. **Load the figure.** Click **Files**.
2. **Enter the caption.** A click on the file name at the top opens or closes the card. Write the **Caption** in English like the others. The export adds “Figure Sn:” in front.
3. **Choose the chapter.** Under **Chapter** pick an existing SI chapter or **New heading …**. A heading of your own becomes a separate chapter at the end of the full SI.
4. **Export the SI.** In the Word file these figures sit two to a page like all others.

The aspect ratio stays as in the file. These figures are not part of the data package.

### Reordering or removing

- Drag the file names at the top into the order you want.
- **Remove figure** is at the bottom of the card.
- **⋯** next to **Files** clears the whole tab.

## Appearance

This section explains how the interface is laid out, how to use it and how to adapt it. Theme, dark canvas, interface size and graphics card never change exported figures.

### Layout of a tab

Two bars sit above every tab. The top one holds the path to the compound, undo, redo, the folder, the theme buttons and **Export** (**Ctrl+E**). Below it you choose the tab, grouped by field.

Inside a tab you usually find these areas:

| Area | Where | What you do there |
|---|---|---|
| Measurements | top left | click a measurement; **Files** loads new ones |
| Key results | top right | read the most important numbers |
| Switch **Figure**, **Results**, **SI Text** | far right | change the view |
| Figure | middle | look, click and drag elements |
| Topic bar | below the figure | choose a topic such as **Axes**, **Text** or **Font** |
| Card | right | adjust the chosen topic |
| **⋯** | end of the topic bar | rarely used things, **Presets**, **Reset** |

- An empty tab shows a guide. The bar and card appear with the first file.
- Clicking an element in the figure takes you straight to its setting.
- The Other tab has no topic bar.
- Pages with a single topic have none either. The commands of **⋯** are then at the bottom of the card.
- If the card is closed on such a page, a button at the top next to the switch opens it again.
- Where this manual names a card, it means the matching topic or card.
- Reorder a list by dragging a row.

### Reading and selecting curves

Move the mouse over a curve and the value of the nearest measured point appears beside it. For measurements it is always a measured point, never a value in between. If the curve is normalized, corrected, smoothed or shifted, the line below says what was changed and, where possible, gives the value from the file. Fits, simulations and calculated spectra are named as calculated, evaluated points (e.g. peak currents against the scan rate) as evaluated. A click selects the curve: it is highlighted in the preview, its row in the card is marked, and the top of the card shows the value and the actions for this point. Every action is one undo step. Esc or a click beside the curves clears the selection.

| Tab | at the selected point |
|---|---|
| UV-Vis | label or remove a band, wavelength for the evaluation |
| IR + Raman | add a band to the list (position of the maximum), hide, remove |
| CV | evaluate or remove a couple here, baseline, use as reference |
| HPLC, TGA, DSC | peak or step: click the start, then the end; move a limit here; baseline for the onset |
| SEC | highlight the spectrum, label a band, start and end color |
| Fluorescence | maximum in this range (±20 nm) |
| Kinetics | trace at this wavelength, leave a spectrum out |
| H-Cell | leave out the first or the interrupted last cycle |
| EPR | label the g value at this point |

In HRMS the mouse shows *m/z* and intensity of every stick. NMR has its own controls in the spectrum.

### Copying results and text

**SI Text** holds the caption and the methods text, ready to copy. Quantities are typeset properly: symbols in italics, indices as subscripts, units upright with negative exponents (mg mL⁻¹, mV s⁻¹).

### Changing axis range and ticks

In the topic **Axes**, **Auto** means that the range covers all data. An entry sets your own limits. A cleared field switches back to automatic.

- Range and step apply to the quantity shown. mT/G and time units are converted; other quantities remember their own range.
- At most 50 ticks per axis. A smaller step is refused with a note.

### Saving the look as a preset

**⋯ → Presets** saves a tab's display for other compounds. Files, analysis and caption are not included. Older presets, too, change only the display when loaded.

### Resetting or clearing a tab

Under **⋯ → Reset** you choose what to reset:

- **Reset layout:** only the positions of labels, inset and images.
- **Reset display:** only the look. Measurement details, caption and export size stay.
- **Clear Tab (Data and Settings):** removes all loaded files from the tab and resets its settings to defaults.

After clearing, the files stay in the compound folder. **Ctrl+Z** brings everything back in one step. In Synthesis, NMR and Other, **Clear Tab** sits directly under **⋯**, without the other reset entries.

In the **Compound** tab, clearing keeps only the name. Formula and structure are then missing in every tab; ε series keep their molar mass.

The drawing editor (structure, in Synthesis the scheme) then opens an empty drawing. The previous file stays unchanged in `structures/`, and Undo shows it again.

### Light, dark, high contrast

Elucida follows the system's mode. Under **Format → Appearance** you choose **light**, **dark** or **high contrast** permanently. The moon or sun button at the top switches between light and dark; its icon shows the current state.

**high contrast** makes text and borders much stronger, light or dark as in the system.

### Viewing the figure on black

The button **Canvas dark** / **Canvas light** at the top switches (also **Format → Canvas**). Dark shows plots, previews and editors on pure black. This changes the screen only, never exports, stored files or the SI.

- Hues stay (red stays red), dark colours are lightened.
- Cuvette and fluorescence photos keep their colours. Axes, text, curves and structures follow the dark canvas.
- Molecules, orbitals and isosurfaces keep their colours and lighting.

### Making text and buttons larger

**Format → Interface Size** offers 100–150 %. It applies to this computer only, after a restart. **Restart Now** in the notice saves and reopens the same compound in the same tab.

From the project page you return to the project, from the overview to the overview. An open comparison or reaction path does not come back.

### 3D views and the graphics card

**Format → 3D views on the graphics card** is on by default and applies to this computer only. The graphics card then renders the orbital surfaces in the preview (DFT, NTO, 3D NICS, EPR spin density, ACID from a cube).

- While rotating and zooming it also draws the atoms in the IboView style and the ball-and-stick model.
- Only if it would stutter, the resolution drops in small steps. It is full again as soon as you release.
- Export, SI, Word and the thumbnails in the **Export** tab never use the graphics card, so the pixels are the same on every computer.

### Using the keyboard

**Tab** and **Shift+Tab** move from element to element. The arrow keys select within switches, tables and the tiles under **Export**.

| Key | Effect |
|---|---|
| **Ctrl+Left** or **Ctrl+Right** | reorder the selected measurement |
| **F6** | jump to a message |
| **Esc** | close the card |

All shortcuts are listed under **Help → Mouse and keyboard shortcuts …**.

### Moving elements without the mouse

1. Press **Tab** until the figure is selected.
2. Press **Page Down** to select the next element.
3. Move it with the arrow keys, with **Shift** in large steps.
4. **Enter** opens its card.

**Text** shows the same position as numbers (x and y in percent of the axes). **Choose position automatically** undoes the move. **Add text** puts your own text into the figure.

Moved elements stay in place when the figure size changes. **Reset layout** arranges them automatically again.

### Curve colours for colour vision deficiency

**Format → Curve Colours → Checked for Colour Vision Deficiency** applies to new curves of this compound. **Apply to Existing Curves** also changes the existing ones. Colours you picked yourself stay, and **Undo** reverts the change.

Once all eight colours are taken, the next curve in the TD-DFT tab and in comparisons gets a different line style.

### Large files and orbitals

Elucida loads files from about 1.5 MB in the background. A notice shows what is running, with **Cancel**. If you open another compound first, drop the file there again.

- For Molden files the molecule appears first, then the orbital, then the bond orders. Until then bonds are drawn by distance.
- Select a cancelled orbital in the list again.
- Convert ORCA `.gbw` files in their folder with `orca_2mkl name -molden`, then drop `name.molden.input`.
- With fractional occupations (CASSCF) the list shows the occupation n instead of HOMO/LUMO.

### Atom labels and selecting atoms (X-Ray, DFT)

With an orbital, and from 100 atoms on, atom labels start hidden in the preview. To move a label, click it (orange) and drag. Dragging over an unselected label rotates the molecule.

Under **Measure**, type two names into **Atoms** for a distance, three for an angle or four for a torsion, for example “C1, N2”.

### Reading messages

**Help → Log …** shows all messages.

## Figure size for Word

Set the size under **⋯ → Size**. The figure is built at exactly this size; fonts, lines and layout scale with it.

| Choice | Result |
|---|---|
| **Half A4 page** (default) | 16 × 11 cm; two figures with one-line captions fit on one A4 page with Word's default margins |
| **Custom size** | **Width** and **Height** in cm, e.g. for a template with other margins |
| **Tight crop** | larger format without margin |

### Inserting into Word

1. **Insert → Pictures** and choose the SVG file.
2. Right-click the picture → **Insert Caption**.

SVG works in Word 2019, 2021 and Microsoft 365. Older versions need the PNG (600 dpi).

In PDF and SVG the structure stays vector graphics. Text in the SVG is stored as paths: it looks the same everywhere but cannot be edited in Word.

### Second x axis

In the topic **Axes**, x axis, **Second axis** shows energy (eV) or wavenumber (10³ cm⁻¹) at the top. Intensities do not change.

## Fonts and frames

Set fonts and frames in the topic **Font**. **Format → Fonts and frames …** opens it in the current tab.

### For all tabs or just one

Every change applies at once to all tabs. With the switch **This tab only** the tab gets its own format. It starts as a copy of the default. Switch it off and the default applies again.

Everything is saved with the compound and can be undone. The card shows only what the tab has in its figure (e.g. no symbol font in CV, no frames in X-Ray).

### What you can set

| Setting | Effect |
|---|---|
| **Text font**, **Symbol font** | typefaces |
| **λ, ε in symbol font** | λ and ε in the symbol font as in Origin (default: Times New Roman) |
| **Axis title size**, **Tick label size**, **Legend size** | in pt; empty = **Automatic**, derived from the figure size |
| **Label size**, **Bold labels**, **Italic labels**, **Label colour** | the labels of bands and peaks |
| **Closed plot frame** | frame at the top and right too, as in Origin (default) |
| **Frame around structure** | rounded frame around the chemical structure |
| **Axis lines** | width of axes, frame and ticks in pt; **Auto** = as drawn |

**Reset to defaults** restores the defaults.

- At the default figure size the automatic size is 16 pt for axis titles and 14 pt for tick labels. Since 2.0.1 this is smaller than before (21 and 16 pt), in existing compounds too. You can enter the old values here.
- Your own sizes apply in preview, export and Word SI. The ε inset keeps its own sizes.
- In X-Ray they apply to the PXRD figure, in DFT to IRC and NICS scan.

### Curve width and fixed colours

The topic **Curves** holds the **Line width**. Like the fonts it applies to all tabs or to this one only, in preview, export and Word. X-Ray, DFT and Other do not have it. For SEC the line width is in the topic **Spectra**, too.

Fixed colours for curves without a measurement list are there too, for SEC in the topic **Spectra**:

- SEC: start and end
- H-Cell: charge, discharge and CE
- HRMS: measured and calculated
- EPR: fit curves
- HPLC: peak areas

Colours per measurement stay in the measurement lists. A greyed-out colour button has no effect in the figure shown; its tooltip gives the reason.

## Figure labels

In the topic **Text**, card **Figure Labels**, you hide labels, change their text or add your own. The table lists the labels of the figure shown.

The card exists in UV-Vis (ε, per series), TD-DFT, kinetics, fluorescence, HRMS, IR + EA, CV, SEC, H-Cell and EPR. It also covers own NMR spectra (1D and 2D), CV stack and spectra of a comparison, and the energy profile with its y axis.

Fixed texts are rows of the table, too: axis titles, secondary axes, legend, colour scale, inset heads and axes, table heads. For own NMR spectra these are axis titles and spectrum title; trace names have their own field.

### Hiding a label

Switch the label off in the table. It is then missing only from the figure and from every export. Table, SI line, Excel and methods text keep the value.

This differs from a deselected band in UV-Vis (ε) or IR, which also leaves the SI line.

### Entering your own text

1. Select the row in the table.
2. Change the text in the field below. The buttons set bold, italic, subscript and superscript; **Ω** inserts Greek letters and special characters. No syntax is needed.
3. The text applies 0.6 s after the last change and when you leave the field.

- For axis titles, legend and other fixed texts the field already holds the shown text. The figure then shows exactly the field.
- Greek letters there follow the setting **λ, ε in symbol font**.
- Subscripts and superscripts stay upright. Only what you make italic is italic. A typed `$` stays a `$`.
- Empty or equal to the automatic text means no own text.
- Own texts are orange in the table; the tooltip shows the automatic text.

### Changing it in the figure

Right-clicking a label offers **Edit text**, **Hide in figure** and **Reset**.

### Resetting

**Reset** restores the automatic text and shows the label again. **Reset all** acts on the view shown only. **Reset display** and presets leave your own texts alone. Every change is one undo step.

### Adding your own labels

Right-click an empty spot of the preview → **Add Label Here**. Type the text in the field below the table. Drag to move the label; the position holds for every export size.

- Remove: right-click → **Remove Label**, or **Reset** with its row selected.
- **Remove own labels** deletes all of them.
- They appear in every export (PDF, SVG, PNG, Word, PowerPoint, Copy Figure), never in the caption or methods text.
- Automatic labels keep clear of them.
- They belong to the view shown (e.g. H-Cell capacity or potential, IR or Raman).
- The SEC heatmap has no labels.

### When something is marked

| Note | Meaning | What helps |
|---|---|---|
| “Label … has its own text and differs from the table/SI” (below the preview) | your text carries a different number; table, SI, Excel and caption use the computed value | check the text or **Reset** |
| Row “… · not in figure” | the element is off, the data differ or the automatic text has changed | **Adopt** or **Reset** |

What an own text belongs to:

- Bands, peaks and masses (ε, SEC, IR, HRMS): the value. If baseline or peak search changes it, the old text no longer applies.
- CV pairs, H-Cell cycles, fluorescence maxima: the text stays and the note shows the difference.
- EPR: name and position from the field **Labels**.

## Notes on CDXML

### Exactly as in ChemDraw

Put an SVG, PDF or PNG export with the same name next to the CDXML. It is only used while it is not older than the CDXML. Otherwise it would show the old drawing, so Elucida draws from the CDXML and says so. Export again.

### Without an export

Elucida draws the structure from the CDXML coordinates: bonds, labels as written (abbreviations such as TMS or Dipp stay), arrows and texts of reaction schemes. The font is Helvetica with the metrics of Arial.

If the file contains something this drawing cannot show (embedded pictures, brackets, curved arrows …), RDKit redraws it, with a note.

### Molar mass

- The molar mass is the sum of all fragments, counter-ions included.
- If abbreviations such as Dipp or Mes cannot be resolved, **no** molar mass is set and a warning is shown. Enter it by hand.

### .cdx files

Structures are read from `.cdxml`. Save binary `.cdx` files as `.cdxml` in ChemDraw. A `.cdx` next to a synthesis scheme is only used for the editable object in Word and PowerPoint.

## Supported data

Elucida refuses unknown variants instead of guessing.

| Tab | Files | Limits and notes |
|---|---|---|
| Compound, structures | ChemDraw CDXML; drawings made in the program; SVG, PDF, PNG, JPG, TIFF as structure image; photos as HEIC, JPG, PNG, TIFF and others | formula and molar mass from CDXML |
| Synthesis | scheme as CDXML, SVG, PDF or PNG | `.cdx` of the same name for the editable object in Word and PowerPoint if the drawing editor cannot read the CDXML completely, `.emf` for a sharp preview in Word |
| NMR | Bruker TopSpin (folder), `.mnova` documents, MestReNova export as SVG or EMF, MNova report (text); DOSY experiments from TopSpin (`ser` with `difflist`) | from `.mnova` only 1D spectra with raw data |
| IR + EA | Bruker OPUS (`.0`, `.1` …) and OPUS PDF with peak labels; JCAMP-DX; text (two columns), also for Raman; EA report as PDF, image or text (`C [%]: …`) | JCAMP-DX without NTUPLES and peak tables |
| HRMS | report as `.docx` or PDF; Bruker raw data (`.d` with analysis.baf); mzML 1.1 | from `.d` only line spectra; mzML without numpress |
| HPLC + TGA | text exports from LabSolutions, ChemStation, Chromeleon, Empower (`.arw`), NETZSCH, TA Instruments, Mettler-Toledo, PerkinElmer (TGA); reports as PDF, image or ChemStation text (`*_Report.TXT`) | other text files via column selection |
| UV-Vis (ε), Kinetics | Cary CSV/TXT, Cary WinUV `.DSW`/`.BSW` | several files form one data set |
| TD-DFT | the UV-Vis formats above; ORCA (4–7.0, incl. SOC) and Gaussian; ORCA ESD (`.spectrum`); SEC series | |
| Fluorescence | Cary Eclipse CSV and `.FBSW`; decay curves as text | excitation wavelength from the metadata; no vendor formats for decay curves |
| CV | Gamry `.DTA`, EC-Lab `.mpt`, CH Instruments, Autolab NOVA, PSTrace | other text files via column selection |
| SEC | spectra from B&W Tek BWSpec, potential from Gamry `.DTA` | |
| H-Cell | Gamry charge/discharge (`.DTA` with the CHARGE_DISCHARGE folder); electrolysis as current–time measurement | |
| EPR | Bruker BES3T (`.dsc`/`.DTA`, also 2D), WinEPR (`.par`/`.spc`), Magnettech MS400 text, EasySpin simulations; calculations from ORCA or Gaussian | |
| X-Ray | CIF (Olex2/SHELXL, CCDC); powder patterns as `.xrdml`, `.xy`, `.xye` or text (2θ, intensity) | several `data_` blocks per file are possible |
| DFT | `.xyz` (also trajectories); ORCA 5.0 (CASSCF), 6 and 7.0 (`.out`, also UTF-16); Gaussian `.log`; Molden and cube; NBO; AICD (`.inc`) | NBO closed-shell only, checked with 7.0.10 via ORCA 6.0.0 |
| Other | PDF, SVG, PNG | unchanged into the SI |

## Troubleshooting

| Problem | What helps |
|---|---|
| Elucida crashed | look at the file `crash.log` (folder below) |
| “Error while drawing” | details under **Help → Log …** |
| the system warns at the first start, or updating fails | see [Download and start](#download-and-start) |
| 3D view does not use the graphics card | Elucida renders without it; the reason is in the log. If a start broke off while setting it up, it stays off until you switch on **3D views on the graphics card** again |
| `.gbw` cannot be loaded | convert it with `orca_2mkl name -molden` |
| a file is missing after switching compounds | drop it there again |
| no molar mass from the CDXML | enter the molar mass by hand |
| structure looks different from ChemDraw | export again next to the CDXML |

`crash.log` is here:

- Windows: `%LOCALAPPDATA%\Elucida`
- macOS: `~/Library/Application Support/Elucida`
- Linux: `~/.local/share/Elucida`

Folders of earlier versions (`Spectravolt`, `UVVisTool`) are renamed automatically on the first start.

**Self-test:** `Elucida --selftest <folder>` checks all tabs (reading, analysis, figures, SI and data export) and writes `selftest_report.txt`.

---

## For maintainers: building and releasing

GitHub Actions (`.github/workflows/build.yml`) builds the apps for Windows, macOS (Apple silicon and Intel) and Linux. Every built app runs a smoke test there.

### Releasing a new version

1. Raise `APP_VERSION` in `elucida/__init__.py`.
2. Add to `CHANGELOG.md` and `CHANGELOG.de.md`. Title and text of the release are generated from them. For visible changes, update both manuals too.
3. Run the self-test, commit and push to `main`.
4. **Check run:** Actions → “Build Elucida” → “Run workflow” with both fields empty. It builds all packages and runs the full self-test from source (Windows, Linux, macOS Apple silicon).
5. **Release:** when the check run is green, start the same workflow again on `main`. `release` = `vX.Y.Z`, `from_run` = number of the check run from its address (`…/actions/runs/<number>`).

With `from_run`, exactly the checked packages are published without rebuilding. The run stops if:

- the check run is not green,
- it built a different commit than the one to be published,
- its packages have expired (after 14 days),
- the tag does not match `APP_VERSION`.

On the command line:

```bash
gh workflow run build.yml --ref main
gh workflow run build.yml --ref main -f release=vX.Y.Z -f from_run=<number>
```

- Without `from_run` the release run builds anew, without the full self-test. The same is true for a pushed tag `vX.Y.Z`.
- Repeat random failures with `gh run rerun <id> --failed`.
- For a **test build without a release** the check run is enough. The packages are at the bottom of the run under “Artifacts”.

### Building locally

You need Python 3.12 and Node.js 22 or newer. `tools/build_drawing.py` downloads the drawing editor once and checks it against fixed checksums. `tools/build_nmr.py` builds the NMR page; the build stops if it is missing or out of date.

```bash
pip install -r requirements.txt pyinstaller
python tools/build_drawing.py
python tools/build_nmr.py
python Elucida.py                      # start directly from source (or: python -m elucida)
python Elucida.py --selftest out       # self-test
python tools/build.py                  # build the app → dist/
```

**Without a GUI:** `python -m elucida.core.uvvis measurement.csv` runs the analysis with default settings.

### Source layout

| File | Content |
|---|---|
| `Elucida.py` | start file (also the PyInstaller entry) |
| `elucida/app/` | main window, compound and project folders, texts, style, update, examples |
| `elucida/core/` | analysis and figures |
| `elucida/tabs/` | the modules of the tabs |
| `elucida/formats/` | readers for measurement files, ChemDraw drawing, OLE objects for Word |
| `elucida/si/` | SI lines and Word writer, Excel report |
| `elucida/exchange/` | measurement data packages (ZIP) |
| `elucida/selftest.py` | self-test (also runs in the built app) |
| `tools/` | build, release notes, icon, README screenshots |

**Data protection:** `.gitignore` excludes measurement files and photos (among them CSV, DSW/BSW, CDXML, HEIC) so that no unpublished data ends up in the repository.

## License

Elucida is licensed under the **GNU Affero General Public License v3.0** (see `LICENSE`). It comes without any warranty.

The app contains components of others under their own licenses. The overview is also in `THIRD-PARTY-NOTICES.md`.

| Component | License |
|---|---|
| PySide6/Qt | LGPL-3.0 |
| PyMuPDF | AGPL-3.0 |
| RDKit, NumPy | BSD-3-Clause |
| matplotlib | Matplotlib License |
| Pillow | MIT-CMU |
| pillow-heif | BSD-3-Clause, contains libheif (LGPL-3.0) |
| OpenCV | Apache-2.0 |
| ONNX Runtime, PyYAML, openpyxl, pyclipper, colorlog, six | MIT |
| PyObjC (macOS) | MIT |
| olefile | BSD-2-Clause |
| RapidOCR, text recognition models from PaddleOCR | Apache-2.0 |
| Shapely | BSD-3-Clause |
| OmegaConf, with the ANTLR runtime | BSD-3-Clause |
| Requests | Apache-2.0 |
| tqdm | MPL-2.0 and MIT |

**Drawing editor:** [ReShiki](https://github.com/Ameyanagi/ReShiki) (© Ameyanagi and contributors, MIT or Apache-2.0, unmodified). It contains parts from RDKit (BSD-3-Clause), OPSIN (MIT), InChI, the NMR database nmrshiftdb2 (its own database license) and others, listed in `assets/reshiki/licenses/` of the app.

ReShiki runs in Qt WebEngine/Chromium (LGPL-3.0 and others). Technical notes and updates: `docs/drawing-editor.md` (German).

**NMR evaluation page:** parts of [openNMR](https://github.com/jonathandip/openNMR) (MIT or Apache-2.0), Svelte (MIT), clsx (MIT) and icons from Lucide (ISC). License texts in `assets/opennmr/` of the app.

**Interface typeface:** Inter (SIL Open Font License 1.1, text in `assets/licenses/Inter.txt`).

**Reader for .DSW/.BSW** in `elucida/formats/parseuv_lite/`: taken from parseuv 1.0.4 (© 2026 Ricardo J. Fernández-Terán, BSD-3-Clause, see `parseuv_lite/LICENSE`).

**Background removal:** the ISNet model (Apache-2.0) is downloaded from the rembg project on first use and is not part of this repository.
