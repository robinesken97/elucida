[English](synthese-bis-si.en.md) | **Deutsch** · [zurück zum Handbuch](../manual.de.md)

# Synthese und Charakterisierung bis zur SI

**Was herauskommt:** der SI-Abschnitt einer Verbindung als Word-Datei mit „Synthesis of **3a**“, Reaktionsschema, Vorschrift, Charakterisierungsabsatz und NMR-Spektren.

**Was du brauchst:** das Reaktionsschema (CDXML oder direkt gezeichnet), NMR-Spektren als SVG aus MestReNova, die IR-Datei aus OPUS (möglichst mit OPUS-PDF), den HRMS-Bericht der Massenabteilung und, falls vorhanden, die Werte der Elementaranalyse.

![Synthese-Tab](../screenshots/synthesis_dark_de.png)

## 1. Verbindung anlegen

1. **Neu → Neue Verbindung**, z. B. 3a.
2. Im Tab **Verbindung** die Struktur zeichnen oder mit **Strukturdatei …** laden.
3. Unter **Für die SI** den **Schmelzpunkt** eintragen oder **Öl** einschalten.

## 2. Synthese beschreiben

1. Im Tab **Synthese** das Schema zeichnen oder **Schema wählen …** (**⋯** über der Vorschrift).
2. Vorschrift schreiben, Mengen in Klammern.
3. In der Karte **Mengen** **Aus dem Schema** klicken und Werte ergänzen.
4. Abweichungen unter **Mengen im Text** beheben.

Für ein in Word bearbeitbares Schema legst du eine `.cdx` neben die CDXML.

## 3. NMR, IR und EA

1. Die SVG-Dateien ins Fenster ziehen. Im Tab **NMR** unter **SI-Text** → **MNova-Text** den Multiplettbericht einfügen.
2. Im Tab **IR + EA** OPUS-Datei und PDF laden. In der Karte **Banden** prüfen, was in die Liste soll.
3. In der Karte **EA** die gefundenen Werte eintragen, nur für gemessene Elemente. Ein **Solvat** (`0.5 CH2Cl2`) kommt dazu, falls nötig.

## 4. HRMS

1. Bericht ins Fenster ziehen.
2. Im Tab **HRMS** die Karte **Ion** prüfen.
3. In der Karte **Gefunden** den Wert wählen und die Abweichung in ppm ansehen.

## 5. SI schreiben

1. Tab **Export** öffnen und auf den Kacheln die Abbildungen wählen, z. B. auch aus [UV-Vis](uvvis-epsilon.de.md).
2. Rechts die Teile wählen und **SI (Word)** klicken.
3. Die Meldung lesen: Sie nennt, was noch fehlt. Die Datei liegt unter `SI/`.

## Weiterlesen

- [Synthese-Tab](../manual.de.md#synthese-tab)
- [NMR-Tab](../manual.de.md#nmr-tab), auch für eigene Bruker-Rohdaten
- [SI-Abschnitt (Word)](../manual.de.md#si-abschnitt-word)

Mehrere Verbindungen eines Projekts kommen zusammen in die Gesamt-SI: Projektseite → **Export** → **SI-Aufbau**.
