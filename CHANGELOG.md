**English** | [Deutsch](CHANGELOG.de.md)

# Changelog

## 2.1.0 – 2027-01-02

### Highlights
- **Project from a folder:** drag a folder with mixed measurement files into the window. Elucida assigns the files to compounds, also by lab notebook numbers, and creates nothing before you confirm.
- **Compare anything with anything:** measured curves of all kinds in one figure, quantity vs. quantity, HOMO and LUMO, superposed structures.
- **Calculations in the NMR tab:** qNMR, Evans method and DOSY with the formula, all inputs and where they come from.
- **Read and click curves:** the mouse shows the nearest measured point, a click offers what can be done there.
- **Clear what every number is:** captions and methods texts state only what was entered or measured, and every conversion with its value.
- **Faster:** start, opening, tabs, drawing and export.

### New
- **Project from a folder:** “File → Data from a folder …”, “New → Project from a folder …” or drag the folder into the window. Elucida recognizes measurement files by their content, assigns them to compounds (subfolders, file names, information inside the file), gives the reason for every assignment and creates nothing before you confirm. Rename, move, merge, split and leave out in the list first. The chosen folder is not changed.
- **Lab notebook numbers:** files such as “ABC-123_IR”, “ABC-2-045 1H” or “ABC II 045” are grouped by their number, also when the number is only in the title of the measurement. Batches and fractions stay separate. If a number looks misspelt, Elucida offers to merge it. The numbers are kept in the field “Lab notebook no.” of the compound, and later files find their compound through it.
- **Several files at once** into the open compound: “File → Load several files …” or drag them into the window. Each goes to its tab, and all together are one undo step.
- **“Measured Curves” comparison:** charge–discharge curves, electrolyses, chromatograms, TGA, DSC, Raman, isotope patterns, powder patterns, decays, excitation spectra and SEC (absorbance vs. potential), stacked or overlaid. Order, colour, name, factor, shift and scale bar can be set per curve. Anything that does not fit the same axis (other reference, polarity, radiation) is left out, and a note gives the reason.
- **“Quantity vs. Quantity” comparison:** one point per compound, for example E½ against HOMO energy, or against your own values such as Hammett constants. Optional straight line from three points on; slope and intercept with standard error, R² and the number of points are given in the caption.
- **“HOMO and LUMO” comparison:** energies of several compounds on one axis, optionally with the gap and orbital pictures. Different methods, basis sets or programs are flagged.
- **“Overlay of Structures” comparison:** crystal structure against calculation, or two compounds superposed, with RMSD. The caption gives the number of atoms and whether H atoms are included. If the atom assignment is ambiguous, nothing is superposed.
- **Property table:** new columns for quantum yield, lifetime, HOMO-LUMO gap and capacity loss (per cycle, per day, R² and type of fit).
- **Sources of the values:** new property tables state the technique, the conditions and anything entered by hand in a footnote (can be switched off). If values in one column or on one axis were obtained under different conditions (solvent, method, reference, fit …), a note below says so.
- **Slides from the selection:** packing, PXRD, orbital pictures, NTOs and the figures from “Other” now go onto slides too.
- **NMR, new “Calculations” page:**
  - **qNMR:** purity or NMR yield against an internal standard. Areas come from a spectrum with raw data or are typed; the molar mass comes from the compound. Notes for unchecked relaxation, overlapping ranges and values above 100%.
  - **Evans method:** susceptibility and µ_eff from two clicked lines or from Δν, compared with the spin-only value. You choose the field direction and the source of the diamagnetic correction; the methods text states both.
  - **DOSY:** diffusion coefficients from a pasted table or directly from a TopSpin experiment (ser and difflist). The hydrodynamic radius appears only with viscosity and temperature.
  - Every result comes with its formula, all inputs with unit and origin (data file, spectrum, compound, entered, constant), every correction as “applied” or “not applied”, and all assumptions.
  - Each calculation goes into table, SI, methods text, Excel and CSV, and each can be left out of the SI.
- **Raman blank:** load the spectrum of solvent, cuvette or window, show it in the figure and subtract it if you wish (factor 1, by hand or from a range). Bands that the blank also shows are marked. Raw data and negative values are kept; caption and methods text state the factor.
- **Reading values:** the mouse now finds the nearest drawn curve, also on steep flanks, on the forward and reverse scan of a CV, in the inset, on the second axis and on sticks (HRMS, calculated transitions). The value stands next to the measured point. For normalized, smoothed, corrected or shifted curves the value from the file is stated as well. Fits, simulations and calculations are named as calculated.
- **Click a curve:** a click selects a curve. The card then shows its value and what can be done at this point: copy the value, color, line width, hide, and depending on the tab e.g. label a band (UV-Vis), add a band to the list (IR, Raman), evaluate a couple or set the baseline (CV), limits of a peak (HPLC, DSC) or a step (TGA), highlight a spectrum (SEC), maximum (fluorescence), g value (EPR), trace at this wavelength (kinetics). Esc or a click beside the curves clears the selection. The highlight never appears in exports or the SI.
- **IR and Raman:** own bands can be added from the curve to the list and the SI line.
- **First-order decay (UV-Vis kinetics, EPR): “With final value”.** For curves that do not fall to zero. Off as before. R² is now always in the table, and a note appears when the equation does not describe the points well.
- **Synthesis: “Reference molecules per product”** (default 1). For dimers and similar products: with 2 the yield is right.
- **More ORCA versions:** CASSCF results of ORCA 5.0 and 7.0 and NBO results of ORCA 7.0 are read. Occupations that belong to a state average are labelled as such. NEVPT2, SORCI and MC-PDFT of these versions are not read, and the DFT tab says so.
- **ChemStation reports as text:** the HPLC + TGA tab reads the “Area Percent Report” (`*_Report.TXT`), one table per detector signal. You tick the rows as for a PDF.
- **Elemental analysis as text:** **From Report …** in the IR + EA tab also reads text files with lines such as `C [%]: …`.
- **More measurement files:** Bruker WinEPR (`.par` + `.spc`) in the EPR tab, PANalytical `.xrdml` for powder patterns, and the German text export of Mettler-Toledo STARe.
- **PowerPoint:** the scheme of the **Synthesis** tab is an editable ChemDraw object on the slide, as it already is in Word. Editing by double-click needs ChemDraw and works on Windows only.
- **Word and PowerPoint without .cdx:** a loaded ChemDraw file (CDXML) becomes an editable object without being saved in the drawing editor first. If the drawing editor cannot read everything in it, the scheme stays a vector picture. Your file is not changed.
- **Example project:** the precursor now also has data in the **TD-DFT**, **CV** (an irreversible oxidation: the results table marks it red, because there is no reverse wave) and **DFT** tabs (with an orbital overview). All of it is invented.
- **Finding files:** right-click an entry → **Show in folder**. The arrow next to the folder button leads to data, figures, tables, SI or the project.
- **README.txt in the project folder:** exports add it; it explains the structure and names the reaction paths. A file of your own is never overwritten.
- **Export with progress:** "Export all", the SI and the complete SI show what they are working on and can be cancelled. New files replace the old ones only when all of them are ready. After cancelling, everything is as it was before.

### Changed
- **First start:** The empty start page offers three ways in: new compound, folder with data, example project. Project and first compound are created in one window.
- **Dropped files reach the right tab:** A structure file applies to the whole compound, even without measurements. On the **TD-DFT** tab, measurement and calculation stay there; on **SEC**, a Gamry file is the potential; on **Synthesis**, a CDXML is the scheme. On **Fluorescence**, Elucida asks whether a file is absorption or emission.
- **SI Text in IR + EA and HRMS:** the page now also shows the finished line with **Copy**.
- **Crystal structure:** the first CIF of a compound is named after the compound instead of the file. You can still change the name.
- **ε: band position.** A band is still found on the smoothed curve, but λ and ε are now taken at the maximum of the measured, unsmoothed curve. For asymmetric bands both were slightly off (example with invented data: 452 nm and 11940 instead of 450 nm and 12000). Compounds already evaluated keep their values. If something would change, the tab shows a note with the old and new values and the link “Determine again”; this can be undone. The methods text says how the position was found.
- **CV and SEC:** the reference electrode is no longer preset. Without an entry the axis says “reference electrode (not specified)”. Older projects keep Ag/AgNO₃; a note stays below the figure until you confirm or change it.
- **CV:** “at rt” appears in the caption only if it was entered. An entered shift to the Fc scale is given with its value in the caption and methods text. If the current is drawn with reversed sign, the caption says so.
- **Fluorescence:** λex is no longer preset to 350 nm. Without it the caption leaves it out and a note appears. Older projects keep their value with a note. The caption also gives the normalization range of the absorption and omitted scattered light.
- **HRMS:** if the file does not state the ionization, the line reads “HR-MS(+)” instead of “HR-MS-ESI(+)”. The ionization can now be chosen. Older projects keep ESI with a note. The caption says how many scans were averaged and that the lower pattern is calculated.
- **H cell:** the axis reads “capacity [% of theoretical]”, and “cell voltage [V]” for a cell voltage. “Symmetric” is no longer in the caption. Files with the charge in another unit than C are refused.
- **X-ray:** the threshold for observed reflections (e.g. I > 2σ(I)), the refinement method and GooF appear only if the CIF states them. The caption of the powder pattern states background and scaling.
- **IR, Raman, DSC, quantum yield, lifetime:** captions and methods texts give baseline, scaling, sample mass and further steps with their values. For lifetimes you can choose whether the values are photon counts.
- **Level of theory:** Captions and methods texts name the dispersion correction, a solvent from the input block and further basis sets. Words that are not a method (e.g. `NoUseSym`) no longer appear.
- **Calculated UV-Vis spectra:** The caption states level of theory, spin–orbit coupling, weights, band width and shift. There is a new methods text with the broadening formula, also in the Word SI. The project comparison states the same.
- **EPR calculations:** A(iso) and A(FC) are shown side by side. Figure and EasySpin script use the printed total A(iso). If it is missing, A(FC) is used and the tab says so. For metals this changes the couplings shown.
- **EPR simulations:** Caption and methods text give S, g, D and E from the parameter file and the field shift.
- **Energy profile in G or H:** A multireference level without a frequency calculation is not drawn in G and H, its cells in SI and CSV stay empty, and a note gives the reason. Before, its electronic energy was listed there.
- **Multireference in the energy profile:** The caption names the averaged roots. A note appears if another state is lower than the selected one.
- **Thermochemistry:** The texts name quasi-RRHO with the printed parameters and the frequency scaling factor. With several temperatures the tab says which one is used.
- **NMR temperature:** 298 K is marked “assumed, please check” as long as the file gives no temperature. Confirming or editing it removes the note.
- **IRC and NICS:** The caption says what the reaction coordinate is. The legend of a NICS scan along the normal gives its range.
- **EPR calculation without population analysis:** ORCA outputs with `NoPop` now show their hyperfine couplings. The Spin Density page says why it is empty.
- **Reaction paths, Draw freely:** in the chosen **Figure Style**, the composed picture gets the width, fonts and line widths of the publisher, in the export and in the SI. Structures and pictures shrink with it. The drawing itself and its CDXML/CDX stay as drawn.
- **SI structure:** the outline reads like a table: one block per chapter, check box, name and number in fixed columns, texts with their own sign.
- **File bar:** names are no longer cut off when a tab is opened for the first time and there is room.
- **Export tab, SI Structure of a compound:** a line names the place of the complete SI of the project.
- **One name:** "Combined SI" is now called "Complete SI" everywhere.
- **Speed:** The program starts faster, opens compounds and tabs faster and draws right after a click. Undo is faster, most of all for moved labels and on the DFT tab. While you type it still waits until you pause. It prepares the tabs with data while you pause, as long as enough memory is free, so the first click on a tab shows it sooner. Switching between light and dark, zooming in 3D pictures and reading large cube, AICD and NICS files are faster. Numbers and figures are unchanged.
- **Appearance:** headings are centred between two lines in all tabs, table headers are gray and bold, “Include in SI” is a switch in the heading row, and cards use the full height.
- **Tables in the SI:** more space between the header and the first row.

### Fixed
- Chemical formulas in methods texts have subscripts too (CH₂Cl₂), as in the captions.
- **After the SI export** the message says when NMR data are loaded but not confirmed yet. Before, it called them missing.
- **Project page:** a new compound appears on the project page as soon as you close it.
- **Tab “Other” open:** PDF, SVG and PNG files dropped while the tab “Other” was open ended up as structure, NMR spectrum or photo instead of in that tab.
- **ORCA energies with TD-DFT:** ORCA prints the energy of an excited state as its final energy as soon as the calculation contains `%tddft`, even in a plain single point. The DFT tab, the SI, the energy table, composite energies, energy profiles and the comparison table now say so and, in the DFT tab and the SI, give the SCF energy. The values themselves are unchanged.
- **Other excited-state methods in ORCA:** the same applies to ADC(2), EOM-CCSD, STEOM-CCSD and STEOM-DLPNO-CCSD, and with ROCIS the final energy is not the SCF energy. Which state the final energy belongs to is worked out from the printed numbers.
- **Frequencies of the wrong geometry:** if an ORCA optimization was started with `Calc_Hess` or `Recalc_Hess` and has no `Freq` at the end, the app combined H, G and the frequencies of an earlier geometry with the final coordinates. They are no longer shown, *E*_el is now the final energy, and the DFT tab says why. This changes numbers in such projects.
- **Broken symmetry and ⟨S²⟩:** the SI text of open-shell ORCA calculations gives ⟨S²⟩ as printed. A broken-symmetry calculation is named as such with *M*_S and no longer carries the multiplicity of its high-spin start.
- **Method of calculated spectra:** spectra from EOM-CCSD, STEOM-CCSD, ADC(2), ROCIS and QD-NEVPT2 are no longer called “TD-DFT” in the caption, the table and the name of new entries.
- **Natural orbitals** (`.uno`, `.unso`) show only their occupation. The energies in these files belong to other orbitals.
- **Diatomic molecules** such as O₂ were not drawn in the DFT tab (“float division by zero”) if they lie along the z axis, as most programs write them. They are now shown from the side.
- **Compound from the MS report:** taking over the formula in the HRMS tab deleted the notebook number, the note and other entries of the compound. They are kept.
- **ORCA outputs without the banner** are recognized by their version line.
- **CASSCF convergence:** many converged calculations were reported as “convergence not confirmed”, also in the SI text, and had no diradical indicator. Both are corrected.
- **Table of excitations:** it failed if a ROCIS output had a row with 0 eV and the threshold for f was off.
- **TD-DFT on a broken-symmetry solution:** states are no longer marked as triplets. The printed multiplicity is only a rounded value there.
- **Drawing editor in German:** messages after a click, e.g. when a ring does not fit, appeared in English.
- **Hints with wrong names:** some texts named buttons or fields that are called differently, and one said "bottom right" for the button **Export** at the top right. "Add compound" now says that the program asks whether to move or copy the folder.
- **Lines too thin in reaction profiles:** exported profiles and composed pictures keep the minimum line width of the figure style.
- **Excel workbooks:** "Export all" right after opening a compound left some result tables out of the Excel workbooks (for example HOMA, packing contacts, TD-DFT transitions).
- **Renaming:** a name that is still being typed stays with its entry when you click another spectrum.

## 2.0.4 – 2026-12-30

### Highlights
- **Faster start:** the app no longer rebuilds its font cache at every start, which on the Mac alone took many seconds.
- **Update message readable:** the changes are formatted, and the window is larger.

### Changed
- **Update message:** the changes are shown as formatted text with clickable links, without the download table. The window is larger and can be resized, and **Update** is the preselected button.

### Fixed
- **Slow start of the downloaded app:** the font cache was written to a temporary folder and lost when the app closed. It is now kept; only the first start after an update or after installing a font builds it again.

## 2.0.3 – 2026-12-30

### Highlights
- **Calculations with bands in the UV only:** the TD-DFT tab stayed empty when a calculation had no signal in the normalization range.
- **CASSCF and NEVPT2 are named correctly** instead of TD-DFT.

### Fixed
- **Empty figure in the TD-DFT tab:** without a measurement, a calculation with no signal in the normalization range is now normalized to its strongest band, and a note under the figure says so. Next to a measurement it is still left out, and the note says where to change the range.
- **Name of the method:** spectra from CASSCF and NEVPT2 calculations were labelled TD-DFT, also in the figure caption and the table heading of the SI. Entries added before keep their name: remove the file and add it again to rename it.

## 2.0.2 – 2026-12-25

### Highlights
- **SI as PDF:** the SI of a compound and the complete SI of a project are written as a Word file, a PDF or both.
- **SI with a new layout:** table of contents, page numbers S1, S2 …, numbered subchapters, and every chapter starts on a new page with its methods text.
- **Smaller Word file:** the SI of the example compound shrinks from 45 to less than 4 MB, and plots stay vector graphics.
- **Saving repaired:** after zooming the 3D views in the EPR tab, the compound could no longer be saved.

### New
- **SI as PDF:** under **File** in the **Export** tab and in the project's **Export** tab, choose **Word and PDF** (default), **Word** or **PDF**. Both files have the same content and the same numbers. In the PDF, plots are vector graphics, 3D pictures and photos have up to 600 dpi, the table of contents is clickable, and the chapters are bookmarks. If the PDF cannot be written, the Word file is kept and the message names the reason.

### Changed
- **SI of a compound:** with a table of contents on its own page, page numbers S1, S2 … and numbered chapters as in the SI of the project. Contents and page numbers can be turned off under **SI Format**.
- **Chapters of the SI:** every chapter starts on a new page with its methods text, and figures and tables follow on the next page; a text of a few lines is placed directly above them. NMR, crystal structure and calculations have numbered subchapters.
- **Calculations in the SI:** structure, details, coordinates and orbitals of each calculation are set in a fixed grid.
- **Pages filled better:** text, figures and tables share a page. Text is justified throughout, empty paragraphs are gone, and the text on powder diffraction has the same format as the others.
- **Tables in the SI:** columns are as wide as their content, long narrow tables are set in blocks side by side, and short tables are no longer split over two pages.
- **Word file of the SI, much smaller:** pictures are stored for the size at which they are printed, 3D pictures and photos with up to 400 dpi. The figures in the folder `figures/` keep their full size.
- **Orbitals and packing pictures** are sharper in SI, slides and export.
- **H-cell:** the column of the theoretical capacity is called *Q*(theo) (= 100 %) instead of just *Q*, is placed above its fields and explains itself on hover.
- **Key figures at the top right** explain themselves on hover. “Input” in the DFT tab is now called **Input files**, names the calculations without an input file and leads to their table on click.

### Fixed
- **Saving after zooming in the EPR tab:** after zooming the spin density or the couplings, the app reported “Not saved: cannot represent an object”, and the compound could no longer be saved.
- **Figure and table numbers** in the Word file are as bold as the word before them.
- **EPR, legends** of spin counting, kinetics and simulation are always in English like all labels in figures.
- **Methods texts:** numbers in instrument names such as “P-100” are no longer superscripts, and the unit in the NBO text has its exponent.

## 2.0.1 – 2026-12-24

### Highlights
- **Update inside the app:** from now on new versions can be downloaded and installed directly in Elucida.
- **NMR stack:** spectra of several compounds or conditions above each other, optionally with a broken ppm axis.
- **Orbital overview:** all orbitals of a range or the active space in one figure, arranged for A4 in the SI.
- **H-cell:** capacity loss per cycle and per day from a fit.
- **Calmer cards:** equal spacing, clear groups and smaller axis fonts.

### Added
- **Comparison “NMR stack”:** 1D spectra of one nucleus, from several compounds or from one compound under several conditions, on a common ppm axis. Gap, range, color and label (optionally with solvent, frequency and temperature) can be set, as can scaling to the highest signal of a range, without the solvent signal and with a factor of your own per spectrum. The ppm axis can be broken: several ranges side by side at the same scale with an axis break between them. Caption and methods text state the ranges shown and, like the CSV, every factor. It needs own spectra with confirmed phase and reference; an MNova image without data points is refused with the reason.
- **NMR, decimals in the SI:** shifts of all nuclei except ¹H are given with one decimal in the SI, also when the line comes from the MNova text or the peak list. “As in the source” (SI Text page) keeps the decimals; the pasted text never changes, and signals that would become equal after rounding keep one more decimal.
- **Update inside the app:** “Update” in the update message downloads the new version, verifies its checksum, and after “Restart” Elucida replaces itself. If the new version does not start, the previous one is restored; otherwise it is removed after a minute. Without write permission the link to the release page remains.
- **H-cell, capacity loss:** on request a linear or exponential fit of the discharge capacity (last N or all evaluated cycles) gives the loss in % per cycle and per day with standard error and R². The fit can be shown in the figure; table, CSV, caption and methods text state model, cycles and reference.
- **DFT, orbital overview:** one button puts all orbitals of a range (HOMO−3 to LUMO+3 or by number) into one figure in the current view, with number, HOMO/LUMO and optionally the energy below, α and β apart. On request each orbital is also written as an SVG of its own, all the same size. “Active space” shows all active orbitals of multireference calculations with the occupation from the file. In the SI the figure is arranged anew for the A4 page and split over several pages when there are many orbitals.

### Changed
- **Pages with a single topic** (NBO, NICS, ACID, HOMA …) no longer have a bar: the commands of “⋯” are at the bottom of the card, and a button next to the page switch opens a closed card again. The drawing area of the result pages fills its frame.
- **Axis titles and axis numbers** are smaller in the automatic size (16 and 14 pt instead of 21 and 16 pt at the standard size), also in existing projects. Sizes you set yourself stay; the old values can be entered under “Font”.
- **Cards with settings:** all rows follow one grid with equal spacing. A line runs below the title, groups have a title between two lines, and fine lines separate their rows. Switches at the right edge replace the ticks that turn measurements, bands, orbitals and fragments on and off. Lists have column headers, fields start at a common edge, and the finished IR, Raman, EA and HRMS lines look the same everywhere.
- **Long cards** (font, axes, labels, pictures and more) are divided into groups with a title each. Notes with several statements are set as separate paragraphs.
- **Long texts:** name and text fields wrap and gain lines while you type, as do axis titles, captions and the project details. Long file names, list entries and choices are no longer cut off.
- **Lists in the cards** show switches at the right edge instead of check boxes.
- **HPLC + TGA, integration:** peaks, steps and DSC peaks are a table with one row each: name or solvate, limits and result.

### Fixed
- **HPLC, peak names:** a name typed in for a peak was not saved.
- **“Export” window:** no empty window flashes up on Windows when it opens.
- **NMR, texts:** without labels in the figure the card was cut off on the right.
- **Drawing editor on macOS:** the buttons for undo, redo, clean up and name to structure had no effect; copy and paste from our buttons used the wrong key.

## 2.0.0 – 2026-12-23

Elucida has a new interface: a large figure, the settings as topics below it and “Export” at the top right of every view. New are, among others, the “HPLC + TGA” tab, the SI layout with publisher presets, a reworked reaction path and a new drawing editor. Many fixes in reading, calculating and saving are included; saved numbers change only where data had been misread, otherwise only on “Re-evaluate”.

### Highlights
- **New interface:** a large figure, the settings as topics below it, and “Export” (Ctrl+E) at the top right of every view.
- **SI from start to finish:** arrange chapters, order and your own texts, with presets for ACS, Angewandte, Nature, Elsevier and Thieme.
- **NMR:** evaluate your own FIDs without TopSpin, including ¹⁹F, ³¹P, ¹¹B and other nuclei, 2D spectra and a methods text with the values used.
- **New tab “HPLC + TGA”:** chromatograms with peak areas, ee and dr, TGA and DSC.
- **UV-Vis and fluorescence:** binding constants from titrations, Eyring parameters and relative quantum yields.
- **Electrochemistry:** CV files from more instruments, electrolysis with faradaic yield, scale bars.
- **DFT and reaction path:** ORCA 7.0, composite energies, barriers, conformers and export of the diagram as CDXML.
- **New drawing editor** for structures and schemes, and PowerPoint export with editable tables.

### Added

#### Interface
- **Keyboard and screen readers:** the whole interface works with the keyboard, a frame shows where you are, and screen readers name fields, switches and the content of the figure.
- **Moving things in the figure:** text, legend, inset, arrows and structures can also be moved with the arrow keys or number fields, and “Add Text” creates your own text.
- **Appearance:** Format offers a curve palette that stays distinguishable with colour vision deficiency, and high contrast.
- **Remove in every tab:** measurements, calculations, spectra, photos, structure and scheme can be removed with their files and with Undo; the files go to the trash only when you close the compound.
- **Axis titles** that are too long wrap before the unit and appear with their format in the text field, like other fixed texts, with an Ω button for special characters.
- **Second x axis** in eV or 10³ cm⁻¹ for UV-Vis, TD-DFT and fluorescence.
- **Atoms by name** in X-Ray and DFT, for example “C1, N2” for a distance.

#### Analytics and NMR
- **“HPLC + TGA” tab:** chromatograms with peak areas, ee and dr, TGA with mass loss compared with the solvate content and DSC with melting enthalpy and onset.
- **HPLC + TGA, overlay:** several measurements of a compound in one figure, stacked or superimposed.
- **IR** reads JCAMP-DX and plain text files, **HRMS** raw data as mzML with selectable scans.
- **Reports:** elemental analysis values and peak tables from PDF or image appear with an image crop, and only what you tick is used.
- **NMR, unprocessed measurements:** 1D FIDs without TopSpin processing can be evaluated, with adjustable window and number of points and with phase and reference suggestions that you confirm.
- **NMR, other nuclei** (¹⁹F, ³¹P, ¹¹B, ²⁹Si, ¹⁵N …) can be evaluated completely: integrals with nuclei, large couplings by hand, broad singlets and decimals per spectrum.
- **NMR figures** look like MNova: every line of the confirmed signals with its shift, integrals with bracket and value, solvent in grey and suggested insets for narrow multiplets.
- **2D NMR** with 1D traces at the top and left and labelled cross peaks.
- **NMR methods text:** the SI describes the evaluation of your own 1D spectra with the values used.

#### UV-Vis and fluorescence
- **Titration:** 1:1 binding constant from a global fit over several wavelengths with a 95% interval; if the data do not define K, the limit and the reason are shown.
- **Kinetics:** ΔH‡, ΔS‡ and ΔG‡ from the Eyring equation, using the fits of the series or rate constants you enter.
- **Fluorescence:** relative quantum yield from dilution series of sample and standard.
- **Fluorescence:** the field “Emission [nm]” sets the range in which λem is searched and the spectrum is normalized.

#### Electrochemistry
- **CV** also reads EC-Lab (.mpt), CH Instruments, Autolab NOVA and PSTrace; for other text files you choose the columns and units.
- **CV:** the sign of the current can be reversed per measurement, and the SI text states it.
- **H-Cell:** voltage and energy efficiency per cycle once you state that the cell voltage was recorded.
- **H-Cell, “Electrolysis” page:** current and charge against time with subtraction of a blank, faradaic yield and F/mol.
- **Scale bar** in CV and CV comparisons instead of numbers on the y axis.

#### DFT
- **ORCA 7.0:** single points, optimizations, frequencies with IR and Raman, CPCM, TD-DFT (singlets), IRC, charges and spin populations are read.
- **Composite energies** in the DFT tab and in reaction paths: single point, thermal correction, solvation term and own terms with their origin; if a term is missing there is no value.

#### Reaction path
- **One page** instead of “Design” and “Computed data”: the diagram follows every change, and a click in the figure leads to the matching setting.
- **Barriers and differences** (ΔG‡, ΔΔG‡) as computed arrows, labels with subscript and superscript, axis range and structures at the levels.
- **Conformers:** lowest *G* or Boltzmann sum per level; differing temperatures or methods are reported.
- **Reference and sums:** the reference is freely selectable, and a level can be the sum of several calculations, with a check of atoms and charge.
- **Export:** the diagram also as CDXML, barriers and conformers as a table, and on request methods text, energy table, conformers and coordinates in the SI.

#### Comparisons
- **Composite figure:** several comparisons and finished figures as panels a, b, c in one image with the same font and aligned axes.
- **CV comparison:** a factor per curve and a “Stacked | Overlaid” switch.

#### SI and export
- **SI layout** for a compound (“Export” tab) and for the whole project (project page, “Export” tab): choose order, chapters and own texts as well as width, arrangement and caption of the figures, with a preview of the Word pages.
- **Publisher presets** (ACS, Angewandte, Nature, Elsevier, Thieme) for figure style, SI format and data rules, each with its source and the date it was read, plus your own presets and a check of the SI.
- **Export** works the same everywhere (Ctrl+E): the figure shown or everything as SVG, PowerPoint, PDF, PNG, CSV, Excel and Word, also for comparisons, reaction paths, synthesis, NMR and the structure.
- **PowerPoint** contains the figures as SVG with their caption and the tables as editable tables.
- **Word SI** with alternative text for pictures, real headings and a document title.

### Changed

#### Interface and speed
- **New drawing editor (ReShiki)** in Compound, Synthesis and reaction path, in German and English, light and dark; existing drawings still open, and their state before the first save stays in `.editor-backups/`.
- **The window** now fits on screens 720 points high, and error messages stay until you close them or the error is fixed.
- **Large ORCA, Molden and cube files** load in the background with progress and “Cancel”.
- **Orbitals, NTOs and spin densities** rotate smoothly and stay sharp, and isovalue and density fraction are computed in the background.
- **Dark canvas:** molecules and isosurfaces keep their colours and lighting; exports are unchanged.
- **Atom labels** start hidden with orbitals and from 100 atoms on, and dragging over a label rotates the molecule.
- **Faster:** Molden orbitals, large ORCA outputs, atom labels of large molecules, the project page and the EPR fit.
- **Structure in fluorescence, TD-DFT and IR** is drawn at a readable size in a free spot unless you set it yourself.

#### Evaluation
- **NMR signal search and integrals:** noise, satellites and solvent are no longer suggested as signals, the smallest area is adjustable, and integrals get a fixed margin.
- **NMR baseline, reference and phase:** broad signals are kept, an ambiguous reference is no longer suggested, and the phase suggestion is more accurate.
- **NMR:** after a change of processing, confirmed signals are set to “check” and printed only after confirming them again.
- **NMR figure and SI text:** the figure is shown large, as in Word, and signals missing because they are not confirmed are pointed out.
- **MNova documents:** “Read Again” updates figures and reports instead of creating everything twice.
- **NMR prediction** now only for ¹H and ¹³C and only shifts, without couplings.
- **H-Cell, first cycle:** “Skip first cycle” (on for new measurements) leaves it out of retention, efficiency and means; existing evaluations stay until “Re-evaluate”.
- **SEC methods text** states potential assignment, baseline and difference spectra also without a Nernst fit.
- **Axis ranges** apply only to the quantity they were set for, and a new figure size keeps moved elements in place where possible.

### Fixed

#### Interface and figures
- Custom font sizes also apply to the inset of the UV-Vis figure and its table.
- A tick step with more than 50 ticks is refused with a reason.
- Automatically placed legends and labels are in the same place in preview and export.
- IR and Raman with wavenumbers in the figure: legend and structure no longer lie on guide lines or the curve.
- The image from an HRMS PDF report is exported at the correct print size with at least 600 dpi.
- A superscript minus in comparison legends appeared as a box.
- Memory use grew when switching compounds, exporting the combined SI and rotating orbitals.

#### NMR, UV-Vis and fluorescence
- NMR text with decimal commas, a superscript “¹H NMR”, swapped brackets or a missing full stop is read; anything ambiguous is reported.
- “0H” was printed, the same SVG gave two entries, and the PNG of an NMR comparison lacked the first spectrum.
- The reference of ¹⁵N via ¹H now states the chosen scale (NH₃ or MeNO₂).
- Own NMR spectra ran past the axis in PNG and PDF.
- ε, manual baseline: the full mean value in the chosen window is subtracted; saved evaluations change only on “Re-evaluate”.
- ε: two units in one series are refused, and changing a concentration no longer changes the unit of all series.
- ε: a path length in a sample name (“1mm cell”) is no longer read as a concentration; affected compounds are corrected on opening.
- ε: CSV files with decimal commas were read as A = 0.
- ε: after files without a concentration, figure, table and SI text of the previous measurement stayed.
- Fluorescence: if λem lies at the excitation wavelength or twice its value, Elucida warns about scattered light.
- TD-DFT: factor and offset appear in the axis title and caption; CSV and mouse readout give the true value.

#### Electrochemistry, EPR and DFT
- H-Cell: y maximum per quantity, true times on the time axis, no “100%” for a single cycle and a note for measurements that ended early.
- CV: peak numbers no longer lie on curves, and a removed reference measurement is not silently replaced by another one.
- Curves that leave the plotted range and re-enter it no longer get a false connecting line.
- SEC: “0,45” is read as 0.45 V, and start times with the day first or AM/PM are understood.
- EPR: entries such as “1p5mM” are no longer taken as the microwave frequency.
- ORCA 5.0 with spin–orbit coupling (ROCIS): the wavelength was read as the oscillator strength; please check affected spectra again.
- ORCA calculations with `UseSym`, TD-DFT triplets from ORCA 5.0 and multireference orbitals are read and offered correctly.
- DFT: Molden files and old energy profiles can be removed.

#### Compound and comparisons
- Formula and molar mass now always follow the drawing or the typed formula; your own molar mass stays, with a hint if it differs.
- Elemental analysis: “0.5 CH2Cl2 H2O” counts one full H₂O, and the field shows how it was read.
- HRMS without a found value no longer writes a line “found –”.
- Comparisons no longer lose narrow peaks, and captions name only the compounds drawn.
- Missing raw data or outdated snapshots in comparisons are reported instead of silently giving empty curves.
- Two comparisons with the same name overwrote each other's files.
- Removing a comparison lost changes of another one that was still open.
- CV comparisons of square-wave and DPV measurements have the correct title and Δ*I* on the y axis.

#### SI, export and data
- Combined SI: missing chapters (“Materials and Methods” without text, chapters not selected) are reported instead of leaving placeholders or vanishing silently.
- Combined SI: exporting no longer rewrites the project file when nothing has changed.
- Deselected PNG figures no longer appear in SI and slides, and “&” in own headings stays “&”.
- If a target file is open, all previous files are kept, and long names or names such as “NUL” no longer prevent the export.
- SVG files look right on computers without the font.
- If saving fails, a message with “Try again” stays, and a project file changed elsewhere is not overwritten.
- A compound is moved to another project completely or not at all.
- Exports no longer permanently delete files of the same name.
- Files dropped onto the program icon go to the right tab, and ChemDraw files in folders with umlauts are read.
- Data packages also remove user names with spaces or umlauts.

### Removed
- **The former interface** with the column on the left and its steps.
- **The former drawing editor** including its stoichiometry table; amounts already taken over remain.

## 1.5.1 – 2026-11-29

### Fixed
- **Update check and model download on macOS:** failed on some Macs with “CERTIFICATE_VERIFY_FAILED”
  (the app found no certificates); it now uses the certificates shipped with the app.

## 1.5.0 – 2026-11-28

### New

#### Comparison
- **Comparison complete:** new kinds **H-Cell** and **UV-Vis kinetics** (first-order fits as an option, off by default),
  **SEC** and **TD-DFT** in the spectra comparison, **HRMS** and **yield** as table values, several measurements of one compound.
- **Quick comparison** of loose files: drop area, kind read from the file, unrecognised files listed with the reason.

#### Figures and labels
- **Every fixed text in a figure is editable:** axis titles, secondary axes, legend, colour scale, inset heads and axes,
  table heads, in all tabs; in preview, export and Word SI. Card **Figure Labels** grouped and collapsible; **Own text**
  uses the text editor of the synthesis tab (bold, italic, sub-/superscript buttons, no syntax).
- **Own text in Figure Labels:** a typed `$` stays a `$`; sub- and superscripts stay upright, only text you made italic is
  italic; sub-/superscript also works on a single character; the field applies 0.6 s after the last change and on
  leaving it; the row list shows the text instead of markup; **Reset All** acts on the shown view only.
- **Figure Labels for own NMR spectra** (1D and 2D: axis titles, spectrum title; trace names keep their own field) in
  preview, SI and comparison; the energy profile lists its y axis.
- **Font sizes** for axis titles, tick numbers and legend (card Fonts and Lines, globally or **This Tab Only**; empty =
  automatic, derived from the figure size); in preview, export and Word SI.

#### CV
- **Electron count n per wave** against an internal one-electron standard (Fc, Ac2Fc) in the same voltammogram
  (ratio of forward peak currents, Randles–Ševčík); D and concentrations only as entered. **Coulometry** n = Q/(F·N).
  A reason instead of a number when n cannot be given; "apparent" for an irreversible standard wave; hint when n differs
  from the entered n. Card in step Evaluation, results table, `_electrons.csv`, workbook sheet, methods text.

#### TD-DFT and 3D views
- **NTO structures rotatable:** dragging turns hole and particle together; the own view is stored per state and used in
  export and SI. **Reset view** in NTO, NBO, ACID, 3D NICS and the EPR calculation.
- **3D views stay usable:** NTO, NBO, ACID, 3D NICS and EPR spin density compute their image in the background after
  a drag or **Reset view**; an outdated computation is cancelled. Export, SI and Word still wait for the full image.
- **3D views on the graphics card** (Format menu, on by default): orbital surfaces render on the GPU in the preview and
  stay at full resolution while dragging; export, SI, Word and thumbnails are computed as before and unchanged. After a
  failed graphics start the program uses the processor.
- **NTO:** the arrangement of hole and particle stays that of the automatic view while rotating; **Reset view** sits in
  the display card and is greyed out at the start view, as in NBO, ACID, 3D NICS and the EPR calculation.

### Changed
- **Quieter interface:** export tiles without blue (grey check mark, deselected tiles faded); chips with a grey area when
  on; selected table rows grey with a thin accent bar at the edge; step bar without number circle for a single step;
  quieter hints, stronger contrast for disabled controls; sentence case for English buttons; light theme with stronger
  control borders and flat disabled buttons; dashed frame for **New compound** and the quick-comparison drop area;
  NMR empty state.
- **TD-DFT tab** no longer jumps to the project page or shows the big comparison: a tab shows only what it compares or
  evaluates itself.
- **Example project** opened from the library is always built fresh and says so (changes are discarded); a failed build
  shows an error instead of staying at 96 %.
- **Dark canvas:** photos (cuvette photo, fluorescence photo pair) keep their original colours in the preview; axes, text,
  curves, structures and the arrow between the photos follow the dark canvas. Export and Word SI unchanged.
- **CV:** D, Q and N italic in the cards; the electron-count heading fits one line.
- **EPR:** species field with format buttons; X-Ray and DFT fields with tooltips (PXRD, IRC, NICS scan).
- **HRMS:** the label at the assigned peak shows the found value, like table and SI.
- **Word SI:** the colon after "Figure Sn" and "Table Sn" is never bold; *ε* italic in the UV-Vis line; "cm-1" never
  breaks at the line end; the footer names the part being written and the window repaints between parts.
- **Drawing:** the Actions list shows ions with their charge (C4H12N+, Cl-).
- **Export tab:** the four export buttons have the same width. **File menu:** the UV-Vis (ε) submenu appears only in the
  UV-Vis (ε) tab.

### Fixed
- **TD-DFT:** the own normalisation window of the selected spectrum can be set again; arrows and typed values no longer
  jump back to "auto"; without an own window the fields show "auto".
- **UV-Vis Excel report:** the A/d chart now shows its points and regression lines also in Protected View (it read
  formulas that Excel had not calculated yet, so all points sat at y = 0); the chart shows the state at export.
- **CV:** the scan direction arrow can be grabbed a little beside its line and tip, like a label.
- **NMR:** spectra from MNova SVG no longer lose the end labels of the ppm axis (10.0, 0.0); preview and Word use a copy
  with a margin, the file itself is unchanged.
- **ChemDraw paste** reads the clipboard as the drawing editor itself does; when nothing on it can be read, a message says so.
- **Example project:** the first build stays on the start page until the project page opens (no jump); the cuvette
  photo has a natural white cap.
- Dark drawing canvas no longer flashes white while loading.
- Switching the language twice in a row no longer raises an error from the cluster view.
- Saving a file no longer fails on Windows when another program holds it for a moment (short retry).
- Tab **Other** opens with a project state that has no entries.
- **3D views at 100 % display scaling (Windows):** the image while rotating is drawn at full size again (dark canvas;
  it was half size in the top-left corner). After **Reset view**, ACID, 3D NICS and EPR spin density show a coarse image
  of the new view until the sharp one is ready, never the molecule and the surface in different rotations.

## 1.4.0 – 2026-11-22

### New

#### Figures and labels
- **Figure Labels in every tab with a figure** (UV-Vis, fluorescence, HRMS, IR, CV, SEC, H-Cell, EPR, TD-DFT, kinetics,
  comparison stacks): own text, hide and reset per label (card and right-click menu). **Own extra labels:** right-click an
  empty spot, **Add Label Here**; drag, hide, remove (**Remove Own Labels**). Never in captions or methods text.

#### Export and tables
- **Tables per tab:** one CSV format (comma, decimal point, UTF-8, headers "name [unit]", raw values), a workbook
  `<compound>_<Tab>_tables.xlsx` with the on-screen numbers as numeric cells, **Copy** on every result table (Word and Excel).
- **Export tab:** one card per figure and table; the selection drives **Images**, **Tables**, **PPTX** and **SI (Word)**
  from four equal buttons; **All**/**None**; disabled buttons say why. **Export All** writes tables too.
- **Example project** is built once per version: opening it again takes about 0.2 s instead of 19 s; the first build shows progress.

#### NMR
- **Comparison of own 1D spectra** (one nucleus, one solvent): **Single**, **Overlaid** or **Stacked**; exportable with a
  comparison subchapter in the SI. Caption with temperature range and a free sentence; withheld until phase and reference
  of every trace are confirmed.
- **Prediction lane** on click (view only, never in any output); auto range ¹H 9..0, ¹³C 200..0 widened by the signals.
- Example project: invented temperature series in S3.

#### HRMS
- **PDF reports:** Bruker SmartFormula layout read automatically (found from the report, calc always computed here, warning
  when the report's calc differs, instrument spectrum image selectable); header data (path, operator, sample) never taken over.
- **Unknown PDFs:** candidate list (line, ppm against calc), nothing preselected, taken over by a click; **text recognition
  (OCR)** for scans, also for IR peak values. Manual found field always available.
- **More adducts** (MeOH, MeCN, H2O, 2M, 2+, formate) and a free own ion.
- **Contaminants and Reagents:** hints for peaks matching known contaminants, reagents or fragments (5 ppm, adjustable);
  on screen only, never in SI or exports; **Own Contaminants** per computer.

#### CV
- **Reference by click:** column Fc, **Set Reference** snaps to the standard's peaks (Esc cancels); the standard's
  structure sits above its wave, in the reference colour or black.
- **D and k0 per couple** in their own table; k0 only from at least three scan rates, as a range from dEp, marked apparent
  without iR compensation; D only for reversible couples; new `<name>_rate_fits.csv`.
- Dropped `.DTA` files are routed by content: Gamry CV to CV, cyclic charge-discharge to H-Cell, Bruker BES3T to EPR.

#### Interface
- **Tab reset menu: Clear Tab (Data and Settings)** in every tab (one undo step, files stay in the folder; the compound keeps its name, its drawing file is never changed).
- **Format menu, Interface Size** 100/110/125/150 % per computer; **Restart Now** reopens the same compound and tab, or the project page.

#### Structures and salts
- **Counter-ions:** common abbreviations are resolved in labels and formulas (PF6, SbF6, AsF6, BF4, ClO4, OTf, NTf2,
  BArF, BPh4, OAc, NO3, HSO4, I3, SO4, N3); the charge is read from the label (a single-digit charge only on a monatomic
  ion such as Fe2+, "SO4 2-" with a space). Ambiguous labels such as SO42- and unbalanced charges get a hint instead of a guess.
- **HRMS, Ion of the Salt:** cation [M]+, anion [M]- or 2+/2-; default is the carbon-containing part, projects with an
  evaluated report keep the whole salt.
- **ChemDraw import:** rings pasted from ChemDraw keep their double bonds inside; a minus charge sits level with a plus.
- **Structure drawing:** double bonds in rings of any size (macrocycles too) go inside the ring; centred double-bond lines (e.g. C=O) run to the axis of the neighbouring bond.

### Changed
- **Light/dark switch** recolours the open window in place instead of rebuilding it, so it is faster.
- **Interface review:** tables, lists and trees with rounded corners like the fields; the tab bar tightens before it
  scrolls (fits at 1200 px); notices sit in the footer in one line (Details grows upward); result tables tighten cells,
  then use two-line headers before scrolling; empty non-input columns are hidden on screen (files keep them); HRMS raw
  data and isotopes as tables.
- Methods texts and captions typeset quantities in italics in Word and in the preview; IR/Raman peaks are integers everywhere.
- Consistent capitalisation of chips, placeholders, table headers, hints, drop-down items and cell values (symbols, units and abbreviations unchanged); synthesis column header "eq. / %"; MNova spelling.
- Export tiles: names on two lines, symbols scaled to the preview card; DFT multireference evaluation is a card in the left column; spacing on the details page; lone colour swatches.
- Left column equally wide in every tab; NMR acquisition parameters as a table; X-Ray/DFT atom labels keep apart;
  UV-Vis/CV label gaps grow with the label font size.
- IR: a PDF counts as an OPUS printout only by its layout; other PDFs offer their values as candidates.
- HRMS figure page: one sentence instead of the guide when a report or raw data has no spectrum.
- Two-wave guard in CV: a window holding two couples is flagged like an edge peak; suggested windows end halfway to the neighbour.
- Tables use less cell padding before they scroll sideways; no bold header on selection.
- Closing or creating a compound turns hidden tabs into placeholders instead of rebuilding them.
- CV: reference-only measurements leave the scan-rate analysis; scan arrow top left.
- Result pages: the UV-Vis results table sits on top with **Copy** in its title row; X-Ray tables stack in a narrow
  window; DFT energy tables share the name column; file lists are as high as their rows.
- Typography: "arb. u." for arbitrary units, thin spaces in n × nucleus, Fc⁰/⁺ written the same everywhere, -ize spelling
  in English texts; the Raman laser wavelength is shown as an integer.

### Fixed
- UV-Vis tab stayed empty after a light/dark switch.
- Drawing editor: an empty drawing clears structure file, formula and mass instead of "no structure found".
- Reset All in the label card brought back the old text; IR tab lost the elemental analysis values (EA sentence missing in the SI).
- Window title bar above the screen edge at 150 % scaling (startup geometry clamped).
- MNova SVGs with "MS Shell Dlg 2" or no font family render with Arial in PDF and Word.
- Dark canvas colours: no whitish dark blues/greens; crash at quit from WebEngine pages; crash at exit from the clipboard.
- Distinct NBO captions and file names for two calculations; E1/2 mean consistent between figure and methods text.
- Left column keeps its scroll position after a rebuild even when the first render is slow.
- Crash when drawing structures RDKit cannot sanitize; importing files failed when the compound was opened through a symlink.
- Wide fonts (Windows): footer notice, NMR parameter column and typeset cells shorten cleanly.
- CV methods text was cut off in its card; 3D atom labels in the reaction path overlapped.

## 1.3.0 – 2026-11-17

### New

#### Export and SI
- **Export tab** (last tab, group "Output"): formats PDF, SVG, PNG and the new **PPTX** (one slide per figure) for all
  figures of a compound; column **SI** selects per figure what goes into the SI.
- **Project page, tab "Export":** complete SI (template, chapters, options, compounds) and datasets in one place.
- **Journal requirements:** card **Purity** in the Compound tab, **FID for Publication**, "Supplementary Figure"/"Figure S"
  labels with converted references, Data Availability Statement.
- **Copy Figure (SVG)** (Edit menu, Ctrl+Shift+C / ⌘⇧C) for the page shown on the right.
- **Fonts, lines and colours:** line width and axis lines belong to the text format (global or "This tab only"); fixed
  colour roles (SEC start/end, H-Cell, HRMS, EPR fits) can be chosen per figure.

#### NMR
- **Own spectra from Bruker raw data or MNova documents** (optional; the MNova SVG stays the default): processing,
  phase, baseline, referencing, integrals, insets, labels, 2D spectra; keys work without a click first.
- **MNova export through an installed MNova** (macOS and Windows; Windows not yet tested on a real installation).
- Single TopSpin files (fid, ser, acqus, 1r …) can be dropped like in MNova.
- **Checks:** nucleus count against the molecular formula; ¹³C signals at solvent or impurity shifts (Fulmer 2010);
  compound number and conditions on the spectrum; axis range check.

#### UV-Vis, photophysics, TD-DFT
- **UV-Vis titration** in the kinetics tab (equivalents per spectrum).
- **Fluorescence:** lifetime from decay curves (1–2 exponentials, IRF), photophysical properties, excitation spectrum.
- **TD-DFT:** table of excitations and natural transition orbitals (NTO).

#### IR, MS, elemental analysis
- Calculated against measured IR (ORCA/Gaussian frequencies); **Raman** spectra.
- Elemental analysis in duplicate with the 0.4 % check; HRMS judged at 5 ppm like the journals do.

#### CV
- Card **Measurement Conditions** with the setup text the journals ask for.
- Gamry pulse voltammetry files (DPV, square wave).

#### EPR
- Spin density and calculated hyperfine couplings from Gaussian 16 and ORCA 4–6.1, assignment to the experimental
  groups, **EasySpin start script**.
- Acquisition parameters and coupling unit in the caption; **spin counting** against a calibration.

#### X-Ray
- **Packing figure** with intermolecular contacts and symmetry codes.
- **Powder pattern (PXRD)** calculated from the CIF, optionally against a measurement.
- **Aromaticity (HOMA)**, also in the DFT tab.

#### DFT
- **3D NICS** and **ACID** (from AICD output).
- **NBO 7** analysis (charges, Wiberg indices, NRT resonance structures).
- **Energy table** with xyz coordinates as the journals require; atomic charges.

### Changed
- **"Reset display"** (was "Reset all to defaults") resets only the look of a figure, never data or numbers.
- The tab **"UV-Vis overlay" is now "TD-DFT"**; the tab bar says "TD-DFT" and "Kinetics".
- λ labels sit just above their band; the CV scan-direction arrow sits above the voltammogram.
- **Nothing switches by itself:** dropped files and data opened from another tab stay in the open tab, with a notice
  and a dot on the target tab.
- **One message after every export** (Export, SI, complete SI, data packages).
- **Reaction path** in the frame of the tabs (one tab row, actions beside it).
- **Faster:** switching compounds no longer rebuilds every tab opened before; smoother rotating of orbitals and surfaces.
- Units in table headers instead of cells; CV potentials and kinetics written like figure and methods text.
- Result pages without data are hidden.

### Fixed
- **Loading a preset deleted data** (calculations and analysis settings were carried along).
- **Compound names with a dot** ("S3.1") gave exports named "S3.pdf".
- **Reaction path:** profile shifted in PNG/PDF; a path closed before the profile went in stayed empty.
- **Stricter readers:** truncated or damaged files (ORCA/Gaussian, Gamry, BWSpec, Cary, EPR text, cube) are refused
  with a clear message instead of being read short or wrong; old projects with such a file still open.
- **Data package and moving folders:** new calculation and measurement files (IR calculation, EPR, ACID, NBO, Raman)
  were missing.
- **SI and Word:** DFT and EPR parts with or without measured spectra, figure deselection, references, captions.
- **Numbers:** no more "−0.000"; HRMS ppm, fluorescence and CV values rounded like the tables.
- Many details in EPR, X-Ray packing/PXRD, NMR, NTO/NICS/NBO and the interface (labels, greyed cards, dark theme).

## 1.1.0 – 2026-11-13

### New
- **New tabs:** H-Cell (charge–discharge cycling) and UV-Vis Kinetics.
- **Project page: Comparison** of several compounds (CV stack, UV-Vis overlay, property table; normalisation to a band).
- **X-Ray:** comparison with a calculated geometry.
- **EPR:** choice of baseline, isothermal decays and Arrhenius, joint fit of several S = ½ species, simulation below the
  measurement.
- **CV:** diffusion coefficient from the Randles–Ševčík slope.
- **Energy profile** with multireference levels (CASSCF, NEVPT2, SORCI); levels can be dragged.
- **SEC:** heatmap view; **Overlay:** SORCI spectra.
- Several structures in one figure share the same scale.

### Changed
- Fields with "auto" or "off" reset with one click.
- CV: baseline ends 0.20 V before the peak; current density uses the entered electrode area.
- Amount check allows only 0.01 % beyond rounding; crystal-data table in standard notation.
- Uniform tables and lists across all tabs.

### Fixed
- EPR: field unit of text files no longer guessed; missing nuclei added; captions, ramps and g after calibration.
- Consistent atomic weights (IUPAC 2021) and rounding half up everywhere, also in the Excel report.
- Minimum window width, Word page layout and several layout details.

## 1.0.0 – 2026-11-11

First stable version.

### What Elucida does
- **One compound, all data:** tabs in the order of the SI – Compound (name, formula, drawing), Synthesis (scheme,
  procedure, amount check), NMR (MNova), IR + EA, HRMS, UV-Vis (ε from dilution series), UV-Vis overlay with TD-DFT,
  Fluorescence, CV, SEC, EPR, X-ray (CIF), DFT (geometries, orbitals, energy profile, NICS, multireference) and
  external figures.
- **Publication-ready figures:** PDF, SVG and PNG at a fixed size, with structure, labels and caption; the preview is
  true to scale.
- **SI at the push of a button:** Word section per compound and a complete SI for the whole project, methods texts of
  the analyses, data packages for the repository.
- **Projects:** overview with a checklist per compound, search, reaction paths across compounds, connection to the
  compute cluster.
- **Drawing inside the program**; ChemDraw files are taken over unchanged.
- German and English, light and dark design, Windows, macOS and Linux.
