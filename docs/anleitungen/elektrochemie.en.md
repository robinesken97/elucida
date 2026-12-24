**English** | [Deutsch](elektrochemie.de.md) · [back to the manual](../manual.en.md)

# Electrochemistry: CV, SEC and H-cell

**What you get:** E½, ΔE_p and peak currents vs. Fc⁰/⁺, the spectral series of a potential scan, the capacity per cycle and all of it in the Word SI.

**What you need:** CV runs (e.g. Gamry .DTA, a scan-rate series) with an internal standard, for SEC the BWSpec text exports and the .DTA of the scan, for the H-cell "Cyclic Charge Discharge".

![CV tab](../screenshots/cv_dark_en.png)

## 1. Load and reference the CV

1. In the **CV** tab, drop all scan rates into the window.
2. In the **Reference** card, choose the run with Fc or Ac₂Fc under **Standard in**.
3. Check **Standard, E°**. The default of +0.49 V for Ac₂Fc applies to CH₂Cl₂ only.

## 2. Evaluate

1. **Redox Couples** card: **Find automatically**, then check the windows.
2. Read values and notes under **Results**. If a peak sits at a window edge, widen the window.
3. Analyse the scan rates under **Plot** in the **Axes** card. ΔE_p also contains the iR drop.

## 3. SEC

1. In the **SEC** tab, load the spectra and the potential file.
2. If the instrument clock differs, enter the **Time offset**.
3. Choose **Spectra**, **A vs. E** or **Heatmap**.

The Nernst fit gives an apparent E½ only. CV values take precedence.

## 4. H-cell

1. In the **H-Cell** tab, load the main file. The folder `CHARGE_DISCHARGE` has to be next to it.
2. Check the theoretical capacity in the **Cycles** card.
3. **Leave out the first cycle** is on for new measurements. Check that this suits your cell.
4. Read retention and Coulombic efficiency under **Results**.

## 5. SI

1. On the **SI Text** pages, add details such as concentration, solvent and electrolyte, and check the methods texts.
2. In the **Export** tab, pick the figures and click **SI (Word)**.

## Read on

- [CV tab](../manual.en.md#cv-tab-cyclic-voltammetry)
- [SEC tab](../manual.en.md#sec-tab-spectroelectrochemistry)
- [H-Cell tab](../manual.en.md#h-cell-tab-chargedischarge-cycling)
- [How Elucida calculates: CV](../methods.en.md#cv-tab-cyclic-voltammetry)

Several compounds of one project go into the complete SI together: project page → **Export** → **SI Structure**.
