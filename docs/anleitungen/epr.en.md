**English** | [Deutsch](epr.de.md) · [back to the manual](../manual.en.md)

# EPR: spectra, simulation and fit

**What you get:** a CW EPR figure with simulation, g value and couplings from an S = ½ fit, decay kinetics if you want them, and the Word SI.

**What you need:** Bruker BES3T files (.dsc + .DTA) or two-column text; optionally a dark spectrum, a reference such as TEMPO and EasySpin simulations as text.

![EPR tab](../screenshots/epr_dark_en.png)

## 1. Load the spectra

1. Create a compound (**New → New compound**).
2. In the **EPR** tab, drop the files into the window.
3. Check frequency, temperature, modulation and power of each run. If the field unit was only assumed, confirm it under **Field unit of the file**.

## 2. Correct

1. In the measurement card, choose the run before irradiation under **Dark spectrum**, if you have one.
2. Otherwise choose a **Baseline** in the **Correction** card. With **Smooth**, the **Width** must exceed the broadest real line.

## 3. Simulate and fit

1. Click **Simulate S = ½**.
2. Enter the nucleus groups with **Add nucleus**.
3. Set g, **ΔB_pp** and **Lorentzian fraction** roughly, then **Fit to measurement**.

The fit reports no uncertainties. Do not quote estimated ones either.

For absolute g values, also fit the reference and choose it under **Field calibration** via **⋯** → **Field and Temperature**.

## 4. Evaluate a decay (optional)

1. **View** card: **Course**, under **Intensity against** choose **Time**.
2. Choose the **Quantity** in the **Evaluation** card.
3. Turn on **Fit decay**. You need at least three spectra per temperature.

## 5. Export and SI

1. On the **SI Text** page, add species, solvent and concentration, and check the **Methods Text**.
2. **Export** writes the figure and the spectra for EasySpin.
3. In the **Export** tab, pick the figure and click **SI (Word)**.

## Read on

- [EPR tab](../manual.en.md#epr-tab-cw-epr)
- [How Elucida calculates: EPR](../methods.en.md#epr-tab-cw-epr)
- [SI section (Word)](../manual.en.md#si-section-word)

Several compounds of one project go into the complete SI together: project page → **Export** → **SI Structure**.
