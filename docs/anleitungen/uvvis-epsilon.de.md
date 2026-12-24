[English](uvvis-epsilon.en.md) | **Deutsch** · [zurück zum Handbuch](../manual.de.md)

# UV-Vis: ε aus einer Verdünnungsreihe

**Was herauskommt:** ε je Bande mit Standardfehler und 95-%-Konfidenzintervall, eine Abbildung mit Spektren und Regressionen, die UV-Vis-Zeile für die SI und ein Excel-Report.

**Was du brauchst:**

- eine Verdünnungsreihe, am besten 4–6 Konzentrationen aus derselben Küvette
- Cary-CSV/TXT oder DSW/BSW-Dateien
- die Struktur als CDXML (Bild und Molmasse), optional ein Küvettenfoto

![UV-Vis (ε)](../screenshots/eps_dark_de.png)

## 1. Verbindung anlegen

1. **Neu → Neue Verbindung**.
2. Im Tab **Verbindung** die Struktur zeichnen oder laden. Die Molmasse brauchst du bei Angaben in mg/mL.

## 2. Spektren laden

1. Im Tab **UV-Vis (ε)** die Dateien ins Fenster ziehen oder **Dateien** klicken.
2. In der Karte **Messungen** die Konzentrationen prüfen. Elucida liest sie aus Namen wie `ABC-1-0p5mgml_THF` (0.5 mg/mL).
3. Fehlen sie, die **Einheit** selbst wählen und die Werte eintragen. So entsteht kein falsches ε.
4. Dort auch **Lösungsmittel** und **Schichtdicke** eintragen.

## 3. Ergebnisse prüfen

In der Karte **Banden** wählst du die Banden. Unter **Ergebnisse** stehen ε, Fehler, Achsenabschnitt und R².

- In den Fit gehen nur Punkte bis **A ≤** (Vorgabe 1.0).
- Unter 3 Punkten gibt es kein ε.
- Bei R² unter 0.98 fehlt die Bande im Bild. Bei 4 Punkten sagt das 95-%-Intervall mehr als R².
- Ein signifikanter Achsenabschnitt spricht für Probleme mit Basislinie oder Reihe.

## 4. Abbildung und Export

1. Inset, Struktur, Küvette und Labels mit der Maus zurechtschieben.
2. **Exportieren** (Strg+E).

## 5. Stabilität prüfen (optional)

Ändert sich die Lösung mit der Zeit, lade die Cary-CSV-Spektren in den Tab **Kinetik**. Trag je Spektrum eine **Reihe** ein, wähle **Verlauf** und **Zerfall fitten**.

## 6. In die SI

1. Seite **SI-Text** prüfen: UV-Vis-Zeile, Bildunterschrift, **Methodentext**.
2. Im Tab **Export** die Abbildungen wählen und **SI (Word)** klicken.

## Weiterlesen

- [UV-Vis-(ε)-Tab](../manual.de.md#uv-vis-ε-tab)
- [UV-Vis-Kinetik-Tab](../manual.de.md#uv-vis-kinetik-tab)
- [Wie Elucida rechnet: ε](../methods.de.md#uv-vis-ε-tab)

Mehrere Verbindungen eines Projekts kommen zusammen in die Gesamt-SI: Projektseite → **Export** → **SI-Aufbau**.
