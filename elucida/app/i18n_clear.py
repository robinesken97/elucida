"""elucida/app/i18n_clear.py - Texte DE/EN zu Herkunft und Annahmen der Rechenreiter (Energieprofil, Thermochemie, TD-DFT, EPR, NICS)
und der NMR-Temperatur. Nur Daten; `i18n.py` übernimmt sie am Ende."""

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
}
