[English](struktur-dft.en.md) | **Deutsch** · [zurück zum Handbuch](../manual.de.md)

# Kristallstruktur und DFT

**Was herauskommt:** eine ORTEP-Abbildung, Bindungslängen und Winkel, die Kristalldatentabelle, Orbitalbilder und ein SI-Block mit Koordinaten und Energien in Word.

**Was du brauchst:** die CIF, Ausgaben von ORCA 6 oder 7.0 (`.out`) bzw. Gaussian (`.log`) und für Orbitale eine Molden- oder Cube-Datei.

![X-Ray-Tab](../screenshots/xray_dark_de.png)

## 1. Kristallstruktur laden

1. Verbindung anlegen (**Neu → Neue Verbindung**).
2. Die CIF ins Fenster ziehen. Elucida vervollständigt das Molekül über die Symmetrie.
3. Ziehen dreht, das Mausrad zoomt. Unter **Atome** Lösungsmittel oder Gegenionen ausblenden.

Bei Fehlordnung siehst du zunächst nur den Hauptteil.

## 2. Werte und Tabellen

1. Unter **Messen** 2, 3 oder 4 Atome anklicken, dann **In die Tabelle**.
2. Auf den Seiten **Tabellen** und **Bildunterschrift** prüfen. CCDC-Nummer und interne Referenz eintragen.

Standardabweichungen kommen nur aus der CIF. Fehlt ein Wert dort, wird er berechnet und ohne Standardabweichung markiert.

## 3. Rechnung laden

1. Im Tab **DFT** die Ausgabe laden.
2. Für CIF-Nummern unter **Wie eine Vorlage** die Kristallstruktur wählen, dann **Nummern übernehmen**.
3. Die Seite **SI-Text** samt Warnungen lesen, etwa zu imaginären Frequenzen.

## 4. Orbitale und Vergleich

1. Unter **Orbitale** mit **Orbitale laden …** die Datei wählen und Orbitale einschalten.
2. Für berechnet gegen gemessen im Tab **X-Ray** **⋯** → **Vergleich mit Rechnung** öffnen. Die **Zuordnung** prüfen.

## 5. SI

1. Im Tab **Export** die Abbildungen wählen.
2. Rechts Kristallstruktur und DFT einschalten, **SI (Word)** klicken.

## Weiterlesen

- [X-Ray-Tab](../manual.de.md#x-ray-tab)
- [DFT-Tab](../manual.de.md#dft-tab)
- [Wie Elucida rechnet: DFT](../methods.de.md#dft-tab)

Mehrere Verbindungen eines Projekts kommen zusammen in die Gesamt-SI: Projektseite → **Export** → **SI-Aufbau**.
