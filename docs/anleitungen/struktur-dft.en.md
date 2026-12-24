**English** | [Deutsch](struktur-dft.de.md) · [back to the manual](../manual.en.md)

# Crystal structure and DFT

**What you get:** an ORTEP figure, bond lengths and angles, the crystal data table, orbital pictures and an SI block with coordinates and energies in Word.

**What you need:** the CIF, outputs of ORCA 6 or 7.0 (`.out`) or Gaussian (`.log`), and a Molden or cube file for orbitals.

![X-ray tab](../screenshots/xray_dark_en.png)

## 1. Load the crystal structure

1. Create a compound (**New → New compound**).
2. Drop the CIF into the window. Elucida completes the molecule by symmetry.
3. Drag to rotate, use the wheel to zoom. Hide solvent or counterions under **Atoms**.

With disorder you first see the major part only.

## 2. Values and tables

1. Under **Measure**, click 2, 3 or 4 atoms, then **Add to Table**.
2. Check the pages **Tables** and **Caption**. Enter the CCDC number and internal reference.

Standard uncertainties come from the CIF only. A value missing there is calculated and marked as having none.

## 3. Load the calculation

1. In the **DFT** tab, load the output.
2. For CIF numbering, choose the crystal structure under **Like a Template**, then **Take over numbers**.
3. Read the **SI Text** page including its warnings, for example about imaginary frequencies.

## 4. Orbitals and comparison

1. Under **Orbitals**, choose the file with **Load orbitals …** and switch orbitals on.
2. For calculated against measured, open **⋯** → **Comparison with Calculation** in the **X-Ray** tab. Check the **Assignment**.

## 5. SI

1. Pick the figures in the **Export** tab.
2. Switch on crystal structure and DFT on the right, then click **SI (Word)**.

## Read on

- [X-Ray tab](../manual.en.md#x-ray-tab)
- [DFT tab](../manual.en.md#dft-tab)
- [How Elucida calculates: DFT](../methods.en.md#dft-tab)

Several compounds of one project go into the complete SI together: project page → **Export** → **SI Structure**.
