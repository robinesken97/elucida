[English](epr.en.md) | **Deutsch** · [zurück zum Handbuch](../manual.de.md)

# EPR: Spektren, Simulation und Fit

**Was herauskommt:** eine CW-EPR-Abbildung mit Simulation, g-Wert und Kopplungen aus einem S = ½-Fit, auf Wunsch eine Zerfallskinetik, und die Word-SI.

**Was du brauchst:** Bruker-BES3T-Dateien (.dsc + .DTA) oder zweispaltigen Text; optional ein Dunkelspektrum, eine Referenz wie TEMPO und EasySpin-Simulationen als Text.

![EPR-Tab](../screenshots/epr_dark_de.png)

## 1. Spektren laden

1. Verbindung anlegen (**Neu → Neue Verbindung**).
2. Im Tab **EPR** die Dateien ins Fenster ziehen.
3. Je Messung Frequenz, Temperatur, Modulation und Leistung prüfen. Eine nur angenommene Feldeinheit unter **Feldeinheit der Datei** bestätigen.

## 2. Korrigieren

1. In der Karte der Messung unter **Dunkelspektrum** die Messung vor dem Bestrahlen wählen, falls vorhanden.
2. Sonst in der Karte **Korrektur** eine **Basislinie** wählen. Bei **Glatt** muss die **Breite** größer sein als die breiteste echte Linie.

## 3. Simulieren und fitten

1. **S = ½ simulieren** klicken.
2. Mit **Kern hinzufügen** die Kerngruppen eintragen.
3. g, **ΔB_pp** und **Lorentz-Anteil** grob einstellen, dann **An Messung fitten**.

Der Fit gibt keine Unsicherheiten aus. Gib auch keine geschätzten an.

Für absolute g-Werte fittest du zusätzlich die Referenz und wählst sie über **⋯** → **Feld und Temperatur** unter **Feldkalibrierung**.

## 4. Zerfall auswerten (optional)

1. Karte **Ansicht**: **Verlauf**, unter **Intensität gegen** **Zeit**.
2. In der Karte **Auswertung** die **Größe** wählen.
3. **Zerfall fitten** einschalten. Je Temperatur brauchst du mindestens drei Spektren.

## 5. Export und SI

1. Auf der Seite **SI-Text** Spezies, Lösungsmittel und Konzentration ergänzen, **Methodentext** prüfen.
2. **Exportieren** schreibt die Abbildung und die Spektren für EasySpin.
3. Im Tab **Export** die Abbildung wählen, **SI (Word)** klicken.

## Weiterlesen

- [EPR-Tab](../manual.de.md#epr-tab-cw-epr)
- [Wie Elucida rechnet: EPR](../methods.de.md#epr-tab-cw-epr)
- [SI-Abschnitt (Word)](../manual.de.md#si-abschnitt-word)

Mehrere Verbindungen eines Projekts kommen zusammen in die Gesamt-SI: Projektseite → **Export** → **SI-Aufbau**.
