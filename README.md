<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/icon-dark.png">
    <img src="assets/icon.png" alt="Elucida" width="104">
  </picture>
</p>

<h1 align="center">Elucida</h1>

<p align="center">From raw data to supporting information.</p>

<p align="center">
  <a href="https://github.com/robinesken97/elucida/releases/latest"><img src="https://img.shields.io/github/v/release/robinesken97/elucida?label=latest%20release" alt="latest release"></a>
  <img src="https://img.shields.io/badge/Windows%20%7C%20macOS%20%7C%20Linux-informational" alt="Windows, macOS, Linux">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPL--3.0-blue" alt="AGPL-3.0"></a>
  <a href="https://doi.org/10.5281/zenodo.25569725"><img src="https://img.shields.io/badge/DOI-10.5281%2Fzenodo.25569725-blue" alt="DOI"></a>
</p>
<p align="center">
  <a href="#download">Download</a> &nbsp;·&nbsp;
  <a href="#your-first-figure">First steps</a> &nbsp;·&nbsp;
  <a href="docs/manual.en.md">Manual</a> &nbsp;·&nbsp;
  <a href="CHANGELOG.md">Changelog</a> &nbsp;·&nbsp;
  <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <img src="docs/screenshots/welcome_dark_en.png" alt="Start screen with a project and its compounds" width="900">
</p>

Elucida is a desktop program for chemists who make and characterize new compounds. It reads instrument files,
evaluates them, draws figures for publications and assembles the supporting information as a Word or PDF file. Every compound
has its own folder, and a project groups the compounds of one publication. Everything runs on your own computer, and raw
data are never modified.

## What it does

| Method | Evaluation |
|---|---|
| Synthesis | Reaction scheme, procedure, check of amounts |
| NMR | Processing of 1D and 2D data, signals, integrals, couplings, MNova figures |
| IR, Raman, elemental analysis, HRMS | Bands and assignment, check of the analysis, isotope pattern |
| HPLC, TGA, DSC | Peak areas, ee and dr, mass loss, melting enthalpy |
| UV-Vis, fluorescence, kinetics | ε from dilution series, quantum yield, lifetime, binding constant, Eyring |
| TD-DFT | Measurement and calculation in one figure, transition orbitals |
| CV, SEC, H-cell, electrolysis | E½, diffusion and k⁰, spectroelectrochemistry, cycles, faradaic yield |
| EPR | Correction, simulation, hyperfine couplings, kinetics |
| X-ray, DFT | Molecular graphics, packing, powder pattern, orbitals, energies, NICS, ACID, NBO |
| Project | Comparisons across compounds, reaction paths, combined SI, data packages for repositories |

Figures are exported as SVG, PDF, PNG and PowerPoint, values as CSV and Excel. The SI can follow a publisher's
requirements. The interface is available in German or English, light or dark.

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/eps_dark_en.png" alt="UV-Vis tab"><br><sub>UV-Vis: ε from the dilution series</sub></td>
    <td width="50%"><img src="docs/screenshots/cv_dark_en.png" alt="CV tab"><br><sub>Cyclic voltammetry</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/dft_dark_en.png" alt="DFT tab"><br><sub>DFT: geometry with HOMO</sub></td>
    <td><img src="docs/screenshots/project_dark_en.png" alt="Project page"><br><sub>A project and its compounds</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/nmr_dark_en.png" alt="NMR tab"><br><sub>NMR: spectra and their figure</sub></td>
    <td><img src="docs/screenshots/si_dark_en.png" alt="SI layout"><br><sub>SI layout with a preview of the Word pages</sub></td>
  </tr>
</table>
<sub>All images show the sample project with made-up data.</sub>

## Download

Download the file for your system from the [latest release](https://github.com/robinesken97/elucida/releases/latest)
and unpack it. Neither installation nor Python is needed.

| System | File | Start |
|---|---|---|
| Windows | `Elucida-windows-x64.zip` | `Elucida\Elucida.exe` |
| macOS, Apple silicon | `Elucida-macos-arm64.zip` | `Elucida.app` |
| macOS, Intel (macOS 14 or later) | `Elucida-macos-x64.zip` | `Elucida.app` |
| Linux | `Elucida-linux-x64.AppImage` or `.tar.gz` | make executable, then start |

Elucida is mainly used and tested on Windows. The packages for macOS and Linux pass automatic checks; 2.0.0 has had little
hands-on use there yet.
The app is not code-signed, so your system warns you on first start. The
[manual](docs/manual.en.md#download-and-start) explains how to open it anyway.

## Your first figure

1. **New → New Compound** on the start screen, choose a project and enter a name.
2. In the **Compound** tab, draw the structure or load a ChemDraw file.
3. Drag your data files into the window. Elucida sorts them into the matching tab.
4. Pick a topic below the figure and adjust it. Text, structures and legend can be dragged in the figure.
5. Click **Export** at the top right.

To try it without your own data: **Help → Show Sample Compound**.

## Supported data

| Method | Files |
|---|---|
| Structures | ChemDraw CDXML, drawings made in the program |
| NMR | Bruker TopSpin, MNova (`.mnova`, SVG, EMF, report) |
| IR, Raman | Bruker OPUS, JCAMP-DX, text |
| HRMS | Report as `.docx` or PDF, Bruker `.d`, mzML |
| HPLC, TGA, DSC | LabSolutions, ChemStation, Chromeleon, Empower, NETZSCH, TA Instruments, Mettler-Toledo, PerkinElmer (TGA), text |
| UV-Vis, fluorescence | Cary (CSV, TXT, `.DSW`, `.BSW`), Cary Eclipse (CSV, `.FBSW`) |
| CV, SEC, H-cell | Gamry `.DTA`, EC-Lab `.mpt`, CH Instruments, Autolab NOVA, PSTrace, B&W Tek BWSpec, text |
| EPR | Bruker BES3T, Magnettech text, EasySpin simulations |
| X-ray | CIF, measured powder patterns as text |
| Calculations | xyz, ORCA, Gaussian, Molden and cube files |

The [manual](docs/manual.en.md#supported-data) lists the variants that are read and their limits. Elucida refuses unknown
variants instead of guessing.

## Documentation and feedback

The [manual](docs/manual.en.md) describes all tabs and settings. Formulas, thresholds and literature are in
[How Elucida calculates](docs/methods.en.md), short workflows in the [guides](docs/manual.en.md#guides).

Please report bugs and missing formats as an
[issue](https://github.com/robinesken97/elucida/issues), naming instrument and software version. Do not attach
unpublished data.

## Citing

If you use Elucida for a publication, you can cite it like this (the version is shown under **Help → About**):

> R. Esken, *Elucida*, version 2.0.2, Zenodo, 2026, https://doi.org/10.5281/zenodo.25627649

This DOI belongs to exactly this version. Every version has its own; all of them are listed under
[10.5281/zenodo.25569725](https://doi.org/10.5281/zenodo.25569725).

## Building from source

Python 3.12. `tools/build_drawing.py` fetches the drawing editor once (with checksums), `tools/build_nmr.py` builds the
NMR page (Node.js 22 or newer).

```bash
pip install -r requirements.txt
python tools/build_drawing.py
python tools/build_nmr.py
python Elucida.py                                             # run from source
QT_QPA_PLATFORM=offscreen python Elucida.py --selftest out    # self-test, must end with “OK”
python tools/build.py                                         # packaged app in dist/ (needs pyinstaller)
```

## License

© 2026 Robin Esken. Elucida is licensed under the [AGPL-3.0](LICENSE), without warranty. Third-party components, among them the ReShiki
drawing editor, parts of openNMR and the Inter typeface, are listed with their licenses in
[THIRD-PARTY-NOTICES](THIRD-PARTY-NOTICES.md).
