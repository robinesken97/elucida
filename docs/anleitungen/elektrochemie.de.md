[English](elektrochemie.en.md) | **Deutsch** · [zurück zum Handbuch](../manual.de.md)

# Elektrochemie: CV, SEC und H-Zelle

**Was herauskommt:** E½, ΔE_p und Peakströme gegen Fc⁰/⁺, die Spektrenserie beim Potentialscan, die Kapazität je Zyklus und alles zusammen in der Word-SI.

**Was du brauchst:** CV-Messungen (z. B. Gamry-.DTA, eine Scanraten-Serie) mit internem Standard, für SEC BWSpec-Textexporte und die .DTA des Scans, für die H-Zelle „Cyclic Charge Discharge“.

![CV-Tab](../screenshots/cv_dark_de.png)

## 1. CV laden und referenzieren

1. Im Tab **CV** alle Scanraten ins Fenster ziehen.
2. In der Karte **Referenz** unter **Standard in** die Messung mit Fc oder Ac₂Fc wählen.
3. **Standard, E°** prüfen. Die Vorgabe +0.49 V für Ac₂Fc gilt nur für CH₂Cl₂.

## 2. Auswerten

1. Karte **Redoxpaare**: **Automatisch finden**, Fenster kontrollieren.
2. Unter **Ergebnisse** die Werte und Hinweise lesen. Liegt ein Peak am Fensterrand, das Fenster vergrößern.
3. In der Karte **Achsen** unter **Auftragung** die Scanraten auswerten. ΔE_p enthält auch den iR-Abfall.

## 3. SEC

1. Im Tab **SEC** Spektren und Potential-Datei laden.
2. Weicht die Geräteuhr ab, den **Zeitversatz** eintragen.
3. **Spektren**, **A gegen E** oder **Heatmap** wählen.

Der Nernst-Fit liefert nur ein scheinbares E½. CV-Werte haben Vorrang.

## 4. H-Zelle

1. Im Tab **H-Cell** die Hauptdatei laden. Der Ordner `CHARGE_DISCHARGE` muss daneben liegen.
2. In der Karte **Zyklen** die theoretische Kapazität prüfen.
3. **Ersten Zyklus auslassen** ist für neue Messungen an. Prüf, ob das zu deiner Zelle passt.
4. Unter **Ergebnisse** Erhalt und Coulomb-Effizienz ablesen.

## 5. SI

1. Auf den Seiten **SI-Text** Angaben wie Konzentration, Lösungsmittel und Leitsalz ergänzen und Methodentexte prüfen.
2. Im Tab **Export** die Abbildungen wählen, **SI (Word)** klicken.

## Weiterlesen

- [CV-Tab](../manual.de.md#cv-tab-cyclovoltammetrie)
- [SEC-Tab](../manual.de.md#sec-tab-spektroelektrochemie)
- [H-Cell-Tab](../manual.de.md#h-cell-tab-laden-und-entladen)
- [Wie Elucida rechnet: CV](../methods.de.md#cv-tab-cyclovoltammetrie)

Mehrere Verbindungen eines Projekts kommen zusammen in die Gesamt-SI: Projektseite → **Export** → **SI-Aufbau**.
