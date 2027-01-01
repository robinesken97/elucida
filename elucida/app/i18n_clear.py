"""elucida/app/i18n_clear.py - Texte DE/EN zu Herkunft und Annahmen der Rechenreiter (Energieprofil, Thermochemie, TD-DFT, EPR, NICS)
und der NMR-Temperatur sowie zu Angaben, die weder Datei noch Nutzer gemacht haben (Elektrode, λex, Ionisierung …). Nur Daten;
`i18n.py` übernimmt sie am Ende (gleichnamige Einträge dort gelten nicht mehr)."""

TEXTS = {
    "lvl_lower": ("{name}: Gewählt ist Wurzel {root} mit Multiplizität {mult}. Tiefer liegt Wurzel {root2} mit Multiplizität {mult2} "
                  "({de} {unit}). Zustand unter „Zustand“ wechseln, falls der tiefste gemeint ist.",
                  "{name}: root {root} with multiplicity {mult} is selected. Root {root2} with multiplicity {mult2} is lower "
                  "({de} {unit}). Change it under “State” if you want the lowest state."),
    "lvl_temps": ("Die Ausgabe enthält die Thermochemie bei mehreren Temperaturen ({all}). Verwendet wird die letzte: {t}.",
                  "The output contains the thermochemistry at several temperatures ({all}). The last one is used: {t}."),
    # NMR: Temperatur ohne Angabe in der Datei
    "nmrt_note": ("298 K: angenommen, bitte prüfen. Die Datei nennt keine Temperatur.", "298 K: assumed, please check. The file does not state a temperature."),
    "nmrt_confirm": ("298 K bestätigen", "Confirm 298 K"),
    "nmrt_confirm_tip": ("Die Messung war bei 298 K. Der Hinweis verschwindet. Eine andere Temperatur oben eintragen.",
                         "The measurement was at 298 K. The note disappears. Enter another temperature above."),
    # EPR-Rechnung: welcher isotrope Wert
    "epr_a_iso": ("Bild und EasySpin-Skript verwenden A_iso, den gedruckten Gesamtwert mit Spin-Bahn-Beitrag. Er wird mit dem Experiment "
                  "verglichen. A_FC ist nur der Fermi-Kontakt-Anteil.",
                  "The figure and the EasySpin script use A_iso, the printed total value including the orbital contribution. It is the one to "
                  "compare with the experiment. A_FC is the Fermi contact part only."),
    "epr_a_total": ("Gezeigt ist A_iso, der gedruckte Gesamtwert. Er ist hier bei allen Kernen gleich dem Fermi-Kontakt-Anteil A_FC.",
                    "Shown is A_iso, the printed total value. Here it equals the Fermi contact part A_FC for all nuclei."),
    "epr_a_fc": ("Gezeigt ist A_FC, der Fermi-Kontakt-Anteil: Die Ausgabe nennt keinen Gesamtwert A_iso. Bei Metallen und schweren Atomen "
                 "fehlt damit der Spin-Bahn-Beitrag.",
                 "Shown is A_FC, the Fermi contact part: the output gives no total value A_iso. For metals and heavy atoms the orbital "
                 "contribution is therefore missing."),
    # CV und SEC: Bezugselektrode
    "ec_ref_ph": ("Z. B. Ag/AgNO₃", "E.g. Ag/AgNO₃"),
    "ec_ref_tip": ("Gegen welche Elektrode wurde gemessen? Gamry-Dateien nennen sie nicht. Der Name steht an der Achse und in den Texten.",
                   "Which electrode was the potential measured against? Gamry files do not state it. The name appears on the axis and in "
                   "the texts."),
    "ec_ref_empty": ("Die Referenzelektrode ist nicht angegeben. Bitte unter „Referenz“ eintragen, z. B. Ag/AgNO₃.",
                     "The reference electrode is not specified. Please enter it under “Reference”, e.g. Ag/AgNO₃."),
    "ec_ref_unstated": ("{axis} war bisher voreingestellt und steht in keiner Datei. Bitte unter „Referenz“ bestätigen oder ändern.",
                        "{axis} was the earlier default and is not stated in any file. Please confirm or change it under “Reference”."),
    "ec_ref_ok": ("{ref} stimmt", "{ref} is correct"),
    "ec_ref_ok_tip": ("Der Wert war voreingestellt. Ein Klick bestätigt ihn, der Hinweis verschwindet.",
                      "This value was a default. One click confirms it and removes the note."),
    "cmp_ref_unstated": ("Die Referenzelektrode ist bei den Verbindungen nicht angegeben. Die Potentiale sind nur vergleichbar, wenn alle "
                         "gegen dieselbe gemessen wurden.",
                         "The reference electrode is not specified for these compounds. The potentials are comparable only if all were "
                         "measured against the same one."),
    "sec_beyond": ("{n} gezeigte Spektren wurden vor oder nach der Potentialmessung aufgenommen. Sie tragen das erste bzw. letzte "
                   "gemessene Potential.",
                   "{n} of the spectra shown were recorded before or after the potential record. They carry its first or last potential."),
    "cap_temp_ph": ("Z. B. rt", "E.g. rt"),
    # Fluoreszenz: Anregungswellenlänge
    "fl_ex_missing": ("λex ist nicht angegeben, die Datei nennt sie nicht. Bitte bei „Emission“ eintragen; ohne sie fehlt sie in der "
                      "Unterschrift, und Streulicht wird nicht erkannt.",
                      "λex is not specified and the file does not state it. Please enter it under “Emission”; without it, it is missing "
                      "in the caption and scattered light is not recognized."),
    "fl_ex_preset": ("λex = 350 nm war bisher voreingestellt und steht in keiner Datei. Bitte bei „Emission“ bestätigen oder ändern.",
                     "λex = 350 nm was the earlier default and is not stated in any file. Please confirm or change it under “Emission”."),
    "fl_ex_ok": ("350 nm stimmt", "350 nm is correct"),
    # HRMS: Ionisierung
    "ms_ionis": ("Ionisierung", "Ionization"),
    "ms_ionis_file": ("Laut Datei", "From the file"),
    "ms_ionis_tip": ("Steht in der HRMS-Zeile, z. B. HR-MS-ESI(+). „Laut Datei“ nimmt, was Bericht oder Rohdaten nennen.",
                     "Appears in the HRMS line, e.g. HR-MS-ESI(+). “From the file” takes what the report or raw data state."),
    "ms_ionis_none": ("⚠ Die Datei nennt die Ionisierung nicht. Bitte unter „Ion“ wählen, z. B. ESI.",
                      "⚠ The file does not state the ionization. Please choose it under “Ion”, e.g. ESI."),
    "ms_pdf_ionis": ("⚠ {ion} war bisher voreingestellt und steht in keiner Datei. Bitte unter „Ion“ die Ionisierung wählen.",
                     "⚠ {ion} was the earlier default and is not stated in any file. Please choose the ionization under “Ion”."),
    # Synthese: Ausbeute
    "syn_per": ("Bezugsstoff je Produktmolekül", "Reference molecules per product"),
    "syn_per_tip": ("Wie viele Moleküle des Bezugsstoffs stecken in einem Produktmolekül? Meist 1. Entsteht ein Dimer, 2: dann sind aus "
                    "2 mmol Bezugsstoff und 1 mmol Produkt 100 % Ausbeute.",
                    "How many molecules of the reference compound go into one product molecule? Usually 1. For a dimer enter 2: 2 mmol of "
                    "reference compound and 1 mmol of product are then a yield of 100%."),
    "syn_per_short": (", {n} je Produktmolekül", ", {n} per product molecule"),
    "cv_invert_note": ("Der Strom ist in der Abbildung umgekehrt gezeichnet (US-Konvention). Tabelle und Ergebnis-CSV sind nicht "
                       "umgekehrt.",
                       "The figure shows the current with reversed sign (US convention). Table and results CSV are not reversed."),
    # ε: Lage der Banden
    "band_pos_old": ("Die Bandenlagen stammen aus einer geglätteten Kurve. Am gemessenen Maximum wäre es: {what}. Die bisherigen "
                     "Werte bleiben bis zum Klick auf „Neu bestimmen“.",
                     "The band positions come from a smoothed curve. At the measured maximum it would be: {what}. The previous values "
                     "stay until you click “Determine again”."),
    "cmp_kept_rule": ("Im Tab der Verbindung nach früherer Regel ausgewertet: {names}. Die Werte ändern sich erst mit dem Link im "
                      "Hinweis dieses Tabs.",
                      "Evaluated by an earlier rule in the tab of the compound: {names}. The values change only with the link in the "
                      "note of that tab."),
    "band_pos_again": ("Neu bestimmen", "Determine again"),
    # Lebensdauer: Zählraten oder nicht
    "fluo_counts": ("Messwerte sind", "Data are"),
    "fluo_counts_auto": ("Automatisch erkannt", "Detected automatically"),
    "fluo_counts_yes": ("Gezählte Photonen", "Photon counts"),
    "fluo_counts_no": ("Andere Intensität", "Other intensity"),
    "fluo_counts_tip": ("Gezählte Photonen werden nach ihrer Zählstatistik gewichtet, dazu gibt es χ². „Automatisch“ hält ganze Zahlen dafür. "
                        "Stammen ganze Zahlen von einem Oszilloskop (z. B. mV), „Andere Intensität“ wählen.",
                        "Photon counts are weighted by their counting statistics, and χ² is given. “Automatically” takes whole numbers for "
                        "counts. If whole numbers come from an oscilloscope (e.g. mV), choose “Other intensity”."),
    # H-Zelle
    "hcell_charge_unit": ("{f}: Die Ladung steht in „{u}“ statt in C. Diese Dateiart wird nicht gelesen.",
                          "{f}: the charge is given in “{u}” instead of C. This kind of file is not read."),
    "hcell_ref_missing": ("Gegen welche Elektrode gemessen wurde, steht nicht in der Datei. Bitte unter „Referenz“ eintragen.",
                          "The file does not state the reference electrode. Please enter it under “Reference”."),
    "hcell_volt_missing": ("Die Datei nennt nicht, ob E die Zellspannung oder ein Potential gegen eine Referenz ist. Bitte unter "
                           "„Gemessenes Potential“ wählen.",
                           "The file does not state whether E is the cell voltage or a potential vs. a reference. Please choose it under "
                           "“Recorded Potential”."),
    # Zerfall erster Ordnung (UV-Vis-Kinetik und EPR)
    "kin_end": ("Mit Endwert", "With final value"),
    "kin_end_tip": ("Einschalten, wenn am Ende ein Rest bleibt (Produkt absorbiert auch, Zerfall bleibt stehen). Ohne Haken fällt die Kurve "
                    "auf null. Mindestens vier Punkte.",
                    "Switch on if something remains at the end (the product also absorbs, the decay stops). Without it the curve falls to "
                    "zero. At least four points."),
    "kin_end_col": ("Endwert", "Final value"),
    "kin_end_none": ("kein Fit mit Endwert (mindestens vier Punkte, und die Kurve muss sichtbar flacher werden)",
                     "no fit with a final value (at least four points, and the curve must visibly level off)"),
    "kin_trend": ("{what}: Die Punkte weichen mehr als zufällig von der Fitkurve ab, die Gleichung passt also nicht gut. Bleibt am Ende "
                  "ein Rest, „Mit Endwert“ einschalten.",
                  "{what}: the points deviate from the fitted curve by more than chance, so the equation does not describe them well. If "
                  "something remains at the end, switch on “With final value”."),
    "kin_trend_end": ("{what}: Auch mit Endwert liegen die Punkte abschnittsweise über und unter der Fitkurve. Vermutlich ist es kein "
                      "einfacher Zerfall erster Ordnung.",
                      "{what}: even with a final value the points lie above and below the fitted curve in stretches. It is probably not a "
                      "simple first-order decay."),
    "kin_trend_short": ("Fit passt nicht gut", "fit does not describe the data well"),
}
