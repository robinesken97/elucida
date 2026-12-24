**English** | [Deutsch](uvvis-epsilon.de.md) · [back to the manual](../manual.en.md)

# UV-Vis: ε from a dilution series

**What you get:** ε for each band with standard error and 95 % confidence interval, a figure with spectra and regressions, the UV-Vis line for the SI and an Excel report.

**What you need:**

- a dilution series, ideally 4–6 concentrations measured in the same cuvette
- Cary CSV/TXT or DSW/BSW files
- the structure as CDXML (picture and molar mass), optionally a cuvette photo

![UV-Vis (ε)](../screenshots/eps_dark_en.png)

## 1. Create the compound

1. **New → New compound**.
2. In the **Compound** tab, draw or load the structure. You need the molar mass for values in mg/mL.

## 2. Load the spectra

1. In the **UV-Vis (ε)** tab, drop the files into the window or click **Files**.
2. Check the concentrations in the **Measurements** card. Elucida reads them from names such as `ABC-1-0p5mgml_THF` (0.5 mg/mL).
3. If they are missing, choose the **Unit** yourself and enter the values. This prevents a wrong ε.
4. Enter the **Solvent** and **Path length** there as well.

## 3. Check the results

Pick the bands in the **Bands** card. **Results** shows ε, its error, the intercept and R².

- Only points up to **A ≤** (default 1.0) enter the fit.
- Fewer than 3 points give no ε.
- With R² below 0.98 the band is left out of the figure. With 4 points, the 95 % interval tells you more than R².
- A significant intercept points to a problem with the baseline or the series.

## 4. Figure and export

1. Drag inset, structure, cuvette and labels into place.
2. **Export** (Ctrl+E).

## 5. Check stability (optional)

If the solution changes with time, load the Cary CSV spectra into the **Kinetics** tab. Enter a series for each spectrum, choose **Course** and **Fit decay**.

## 6. Into the SI

1. Check the **SI Text** page: UV-Vis line, caption, **Methods Text**.
2. In the **Export** tab, pick the figures and click **SI (Word)**.

## Read on

- [UV-Vis (ε) tab](../manual.en.md#uv-vis-ε-tab)
- [UV-Vis kinetics tab](../manual.en.md#uv-vis-kinetics-tab)
- [How Elucida calculates: ε](../methods.en.md#uv-vis-ε-tab)

Several compounds of one project go into the complete SI together: project page → **Export** → **SI Structure**.
