**English** | [Deutsch](synthese-bis-si.de.md) · [back to the manual](../manual.en.md)

# Synthesis and characterization to the SI

**What you get:** the SI section of one compound as a Word file with "Synthesis of **3a**", reaction scheme, procedure, characterization paragraph and NMR spectra.

**What you need:** the reaction scheme (CDXML or drawn in the app), NMR spectra as SVG from MestReNova, the IR file from OPUS (ideally with the OPUS PDF), the HRMS report of the mass spectrometry department and, if you have them, the elemental analysis values.

![Synthesis tab](../screenshots/synthesis_dark_en.png)

## 1. Create the compound

1. **New → New compound**, e.g. 3a.
2. In the **Compound** tab, draw the structure or load it with **Structure file …**.
3. Under **For the SI**, enter the **Melting point** or switch on **Oil**.

## 2. Describe the synthesis

1. In the **Synthesis** tab, draw the scheme or use **Choose scheme …** (**⋯** above the procedure).
2. Write the procedure with the amounts in brackets.
3. In the **Amounts** card, click **From the scheme** and add the values.
4. Fix any mismatch listed under **Amounts in the Text**.

For a scheme you can edit in Word, put a `.cdx` next to the CDXML.

## 3. NMR, IR and EA

1. Drop the SVG files into the window. In the **NMR** tab, paste the multiplet report under **SI Text** → **MNova Text**.
2. In the **IR + EA** tab, load the OPUS file and the PDF. In the **Bands** card, check what belongs in the list.
3. In the **EA** card, enter the found values, only for measured elements. Add a **Solvate** (`0.5 CH2Cl2`) if needed.

## 4. HRMS

1. Drop the report into the window.
2. In the **HRMS** tab, check the **Ion** card.
3. Choose the value in the **Found** card and look at its deviation in ppm.

## 5. Write the SI

1. Open the **Export** tab and pick the figures on the tiles, e.g. also those from [UV-Vis](uvvis-epsilon.en.md).
2. Choose the parts on the right and click **SI (Word)**.
3. Read the message: it lists what is still missing. The file is in `SI/`.

## Read on

- [Synthesis tab](../manual.en.md#synthesis-tab)
- [NMR tab](../manual.en.md#nmr-tab), also for your own Bruker raw data
- [SI section (Word)](../manual.en.md#si-section-word)

Several compounds of one project go into the complete SI together: project page → **Export** → **SI Structure**.
