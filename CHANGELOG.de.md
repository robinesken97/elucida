[English](CHANGELOG.md) | **Deutsch**

# Änderungen

## 2.1.0 – 2027-01-02

### Highlights
- **Projekt aus einem Ordner:** einen Ordner mit gemischten Messdaten ins Fenster ziehen. Elucida ordnet die Dateien Verbindungen zu, auch nach Laborbuchnummern, und legt erst nach deiner Bestätigung etwas an.
- **Alles mit allem vergleichen:** Messkurven aller Art in einem Bild, Größe gegen Größe, HOMO und LUMO, überlagerte Strukturen.
- **Rechnungen im NMR-Tab:** qNMR, Evans-Methode und DOSY mit Formel, allen Eingaben und deren Herkunft.
- **Kurven ablesen und anklicken:** Die Maus zeigt den nächsten Messpunkt, ein Klick bietet an, was sich dort tun lässt.
- **Klar, was jede Zahl ist:** Unterschriften und Methodentexte nennen nur, was angegeben oder gemessen ist, und jede Umrechnung mit ihrem Wert.
- **Schneller:** Start, Öffnen, Tabs, Zeichnen und Export.

### Neu
- **Projekt aus einem Ordner:** „Datei → Messdaten aus einem Ordner …“, „Neu → Projekt aus einem Ordner …“ oder den Ordner ins Fenster ziehen. Elucida erkennt Messdateien am Inhalt, ordnet sie Verbindungen zu (Unterordner, Dateiname, Angaben in der Datei), nennt zu jeder Zuordnung den Grund und legt erst nach der Bestätigung etwas an. Umbenennen, Verschieben, Zusammenlegen, Aufteilen und Auslassen geht vorher in der Liste. Der gewählte Ordner bleibt unverändert.
- **Laborbuchnummern:** Dateien wie „ABC-123_IR“, „ABC-2-045 1H“ oder „ABC II 045“ werden nach ihrer Nummer zusammengefasst, auch wenn die Nummer nur im Titel der Messung steht. Ansätze und Fraktionen bleiben getrennt. Sieht eine Nummer aus wie vertippt, bietet Elucida das Zusammenlegen an. Die Nummern stehen danach im Feld „Laborbuch-Nr.“ der Verbindung, und spätere Dateien finden darüber zu ihr.
- **Mehrere Dateien auf einmal** in die offene Verbindung: „Datei → Mehrere Dateien laden …“ oder ins Fenster ziehen. Jede geht in ihren Tab, alles zusammen ist ein Schritt für „Rückgängig“.
- **Vergleich „Messkurven“:** Lade-/Entladekurven, Elektrolysen, Chromatogramme, TGA, DSC, Raman, Isotopenmuster, Pulverdiffraktogramme, Abklingkurven, Anregungsspektren und SEC (Absorbanz gegen Potential), gestapelt oder überlagert. Je Kurve einstellbar: Reihenfolge, Farbe, Name, Faktor, Versatz und Maßstabsbalken. Was nicht auf dieselbe Achse passt (andere Referenz, Polarität, Strahlung), bleibt draußen, und ein Hinweis nennt den Grund.
- **Vergleich „Größe gegen Größe“:** ein Punkt je Verbindung, zum Beispiel E½ gegen HOMO-Energie, oder gegen eigene Werte wie Hammett-Konstanten. Auf Wunsch mit Gerade ab drei Punkten; Steigung und Achsenabschnitt mit Standardfehler, R² und die Zahl der Punkte stehen in der Bildunterschrift.
- **Vergleich „HOMO und LUMO“:** Energien mehrerer Verbindungen auf einer Achse, auf Wunsch mit Abstand und Orbitalbildern. Verschiedene Methoden, Basissätze oder Programme werden mit einem Hinweis gekennzeichnet.
- **Vergleich „Strukturen überlagern“:** Kristallstruktur gegen Rechnung oder zwei Verbindungen übereinander, mit RMSD. Die Unterschrift nennt die Zahl der Atome und ob H-Atome eingerechnet sind. Ist die Zuordnung der Atome nicht eindeutig, wird nichts überlagert.
- **Eigenschaftstabelle:** neue Spalten für Quantenausbeute, Lebensdauer, HOMO-LUMO-Abstand und Kapazitätsverlust (je Zyklus, je Tag, R² und Art des Fits).
- **Herkunft der Werte:** Neue Eigenschaftstabellen nennen in einer Fußnote Verfahren, Bedingungen und von Hand Eingetragenes (abschaltbar). Entstanden Werte einer Spalte oder Achse unter verschiedenen Bedingungen (Lösungsmittel, Methode, Referenz, Fit …), steht ein Hinweis darunter.
- **Folien aus Auswahl:** Packung, PXRD, Orbitalbilder, NTO und die Abbildungen aus „Weitere“ kommen jetzt auch auf Folien.
- **NMR, neue Seite „Rechnungen“:**
  - **qNMR:** Reinheit oder NMR-Ausbeute gegen einen internen Standard. Die Flächen kommen aus einem eigenen Spektrum oder werden eingetippt; die Molmasse kommt aus der Verbindung. Hinweise bei ungeprüfter Relaxation, überlappenden Bereichen und Werten über 100 %.
  - **Evans-Methode:** Suszeptibilität und µ_eff aus zwei angeklickten Linien oder aus Δν, mit Vergleich zum Spin-only-Wert. Feldrichtung und Herkunft der diamagnetischen Korrektur wählst du selbst, beides steht im Methodentext.
  - **DOSY:** Diffusionskoeffizienten aus einer eingefügten Tabelle oder direkt aus einer TopSpin-Messung (ser und difflist). Der hydrodynamische Radius erscheint nur mit Viskosität und Temperatur.
  - Zu jedem Ergebnis stehen Formel, alle Eingaben mit Einheit und Herkunft (Messdatei, Spektrum, Verbindung, eingetragen, Konstante), jede Korrektur mit „angewendet“ oder „nicht angewendet“ und alle Annahmen.
  - Jede Rechnung geht in Tabelle, SI, Methodentext, Excel und CSV und lässt sich einzeln aus der SI nehmen.
- **Raman, Leerwert:** Spektrum von Lösungsmittel, Küvette oder Fenster laden, im Bild zeigen und auf Wunsch abziehen (Faktor 1, von Hand oder aus einem Bereich). Banden, die auch der Leerwert zeigt, sind gekennzeichnet. Rohdaten und negative Werte bleiben, der Faktor steht in Bildunterschrift und Methodentext.
- **Werte ablesen:** Die Maus trifft jetzt die nächste gezeichnete Kurve, auch an steilen Flanken, bei Hin- und Rücklauf im CV, im Inset, auf der zweiten Achse und an Strichen (HRMS, berechnete Übergänge). Der Wert steht direkt neben dem Messpunkt. Bei normierten, geglätteten, korrigierten oder verschobenen Kurven steht der Wert aus der Datei dabei. Fits, Simulationen und Rechnungen sind als berechnet bezeichnet.
- **Kurve anklicken:** Ein Klick wählt eine Kurve. In der Karte stehen dann ihr Wert und was sich an dieser Stelle tun lässt: Wert kopieren, Farbe, Linienbreite, ausblenden und je nach Tab z. B. Bande beschriften (UV-Vis), Bande in die Liste (IR, Raman), Paar auswerten oder Basislinie (CV), Grenzen eines Peaks (HPLC, DSC) oder einer Stufe (TGA), Spektrum hervorheben (SEC), Maximum (Fluoreszenz), g-Wert (EPR), Verlauf bei dieser Wellenlänge (Kinetik). Esc oder ein Klick daneben hebt die Auswahl auf. Die Hervorhebung steht nie in Export oder SI.
- **IR und Raman:** eigene Banden lassen sich aus der Kurve in Liste und SI-Zeile aufnehmen.
- **Zerfall erster Ordnung (UV-Vis-Kinetik, EPR): „Mit Endwert“.** Für Kurven, die nicht auf null fallen. Ausgeschaltet wie bisher. R² steht jetzt immer in der Tabelle, und ein Hinweis erscheint, wenn die Gleichung die Punkte nicht gut beschreibt.
- **Synthese: „Bezugsstoff je Produktmolekül“** (Vorgabe 1). Für Dimere und ähnliche Produkte: mit 2 stimmt die Ausbeute.
- **Mehr ORCA-Versionen:** CASSCF-Ergebnisse aus ORCA 5.0 und 7.0 und NBO-Ergebnisse aus ORCA 7.0 werden gelesen. Besetzungen, die zu einem Zustandsmittel gehören, sind so bezeichnet. NEVPT2, SORCI und MC-PDFT dieser Versionen werden nicht gelesen, der DFT-Tab weist darauf hin.
- **ChemStation-Berichte als Text:** Der Tab HPLC + TGA liest den „Area Percent Report“ (`*_Report.TXT`), eine Tabelle je Detektorsignal. Die Zeilen kreuzt du an wie bei einem PDF.
- **Elementaranalyse als Text:** **Aus Bericht …** im Tab IR + EA liest auch Textdateien mit Zeilen wie `C [%]: …`.
- **Weitere Messdateien:** Bruker WinEPR (`.par` + `.spc`) im Tab EPR, PANalytical `.xrdml` für Pulverdiffraktogramme und der deutsche Textexport von Mettler-Toledo STARe.
- **PowerPoint:** Das Schema des Tabs **Synthese** ist auf der Folie ein bearbeitbares ChemDraw-Objekt, wie schon in Word. Das Bearbeiten per Doppelklick braucht ChemDraw und geht nur unter Windows.
- **Word und PowerPoint ohne .cdx:** Eine geladene ChemDraw-Datei (CDXML) wird ein bearbeitbares Objekt, ohne dass du sie vorher im Zeicheneditor speicherst. Kann der Zeicheneditor nicht alles darin lesen, bleibt das Schema ein Vektorbild. Deine Datei wird nicht verändert.
- **Beispielprojekt:** Die Vorstufe hat jetzt auch Daten in den Tabs **TD-DFT**, **CV** (eine irreversible Oxidation: Die Ergebnistabelle zeigt sie rot, weil die Rückwelle fehlt) und **DFT** (mit Orbitalübersicht). Alles ist erfunden.
- **Dateien finden:** Rechtsklick auf einen Eintrag → **Im Ordner zeigen**. Der Pfeil am Ordner-Knopf führt zu Messdaten, Abbildungen, Tabellen, SI oder Projekt.
- **README.txt im Projektordner:** Exporte legen sie an; sie erklärt den Aufbau und benennt die Reaktionspfade. Eine eigene Datei wird nie überschrieben.
- **Export mit Fortschritt:** „Alles exportieren“, die SI und die Gesamt-SI zeigen, woran sie gerade arbeiten, und lassen sich abbrechen. Die neuen Dateien ersetzen die alten erst, wenn alle fertig sind. Nach einem Abbruch liegt noch alles da wie vorher.

### Geändert
- **Erster Start:** Die leere Startseite zeigt drei Wege hinein: neue Verbindung, Ordner mit Messdaten, Beispielprojekt. Projekt und erste Verbindung legst du in einem Fenster an.
- **Ablegen trifft den richtigen Tab:** Eine Strukturdatei gilt für die ganze Verbindung, auch ohne Messdaten. Auf dem Tab **TD-DFT** bleiben Messung und Rechnung dort, auf **SEC** ist eine Gamry-Datei das Potential, auf **Synthese** ist eine CDXML das Schema. Auf **Fluoreszenz** fragt Elucida, ob eine Datei Absorption oder Emission ist.
- **SI-Text in IR + EA und HRMS:** Die Seite zeigt jetzt auch die fertige Zeile mit **Kopieren**.
- **Kristallstruktur:** Die erste CIF-Datei einer Verbindung heißt wie die Verbindung, nicht mehr wie die Datei. Der Name lässt sich wie bisher ändern.
- **ε: Lage der Banden.** Das Programm findet eine Bande weiter auf der geglätteten Kurve, nimmt als λ und für ε aber jetzt das Maximum der gemessenen, ungeglätteten Kurve. Bei unsymmetrischen Banden lagen λ und ε bisher etwas daneben (Beispiel mit erfundenen Daten: 452 nm und 11940 statt 450 nm und 12000). Schon ausgewertete Verbindungen behalten ihre Werte. Würde sich etwas ändern, steht im Tab ein Hinweis mit alten und neuen Werten und dem Link „Neu bestimmen“; rückgängig machen geht. Der Methodentext sagt, wie die Lage bestimmt wurde.
- **CV und SEC:** Die Referenzelektrode ist nicht mehr voreingestellt. Ohne Eintrag steht „reference electrode (not specified)“ an der Achse. In älteren Projekten bleibt Ag/AgNO₃ stehen; ein Hinweis steht unter dem Bild, bis du es bestätigst oder änderst.
- **CV:** „at rt“ steht nur noch in der Unterschrift, wenn es eingetragen ist. Eine eingegebene Verschiebung auf die Fc-Skala steht mit Wert in Unterschrift und Methodentext. Ist der Strom umgekehrt gezeichnet, sagt das die Bildunterschrift.
- **Fluoreszenz:** λex ist nicht mehr mit 350 nm voreingestellt. Ohne Angabe fehlt sie in der Unterschrift, und ein Hinweis erscheint. Ältere Projekte behalten ihren Wert mit einem Hinweis. Die Unterschrift nennt auch den Normierungsbereich der Absorption und ausgelassenes Streulicht.
- **HRMS:** Nennt die Datei die Ionisierung nicht, steht „HR-MS(+)“ statt „HR-MS-ESI(+)“. Die Ionisierung lässt sich jetzt wählen. In älteren Projekten bleibt ESI mit einem Hinweis stehen. Die Unterschrift sagt, aus wie vielen Scans das Spektrum gemittelt ist und dass das untere Muster berechnet ist.
- **H-Zelle:** Die Achse heißt „capacity [% of theoretical]“, bei Zellspannung „cell voltage [V]“. „Symmetric“ steht nicht mehr in der Unterschrift. Dateien mit Ladung in einer anderen Einheit als C werden abgelehnt.
- **Röntgen:** Die Schwelle der beobachteten Reflexe (z. B. I > 2σ(I)), die Verfeinerungsmethode und der GooF stehen nur noch da, wenn die CIF sie nennt. Die Unterschrift des Pulverdiffraktogramms nennt Untergrund und Skalierung.
- **IR, Raman, DSC, Quantenausbeute, Lebensdauer:** Unterschriften und Methodentexte nennen Basislinie, Skalierung, Einwaage und weitere Rechenschritte mit ihren Werten. Bei der Lebensdauer lässt sich wählen, ob die Werte gezählte Photonen sind.
- **Rechenniveau:** Unterschriften und Methodentexte nennen Dispersion, Lösungsmittel aus dem Eingabeblock und weitere Basissätze. Wörter, die keine Methode sind (z. B. `NoUseSym`), stehen nicht mehr darin.
- **Berechnete UV-Vis-Spektren:** Die Unterschrift nennt Rechenniveau, Spin-Bahn-Kopplung, Gewichte, Bandenbreite und Verschiebung. Neu ist ein Methodentext mit der Formel der Verbreiterung, auch in der Word-SI. Der Projektvergleich nennt dieselben Angaben.
- **EPR-Rechnungen:** A(iso) und A(FC) stehen nebeneinander. Abbildung und EasySpin-Skript verwenden den gedruckten Gesamtwert A(iso). Fehlt er, wird A(FC) verwendet, und der Tab sagt es. Bei Metallen ändern sich dadurch die gezeigten Kopplungen.
- **EPR-Simulationen:** Unterschrift und Methodentext nennen S, g, D und E aus der Parameterdatei und die Feldverschiebung.
- **Energieprofil in G oder H:** Eine Multireferenzstufe ohne Frequenzrechnung wird in G und H nicht gezeichnet, ihre Zellen in SI und CSV bleiben leer, und ein Hinweis nennt den Grund. Bisher stand dort die elektronische Energie.
- **Multireferenz im Energieprofil:** Die Unterschrift nennt die gemittelten Wurzeln. Ein Hinweis erscheint, wenn ein anderer Zustand tiefer liegt als der gewählte.
- **Thermochemie:** Die Texte nennen quasi-RRHO mit den gedruckten Parametern und den Skalierungsfaktor der Frequenzen. Bei mehreren Temperaturen sagt der Tab, welche gilt.
- **NMR-Temperatur:** 298 K ist als „angenommen, bitte prüfen“ gekennzeichnet, solange die Datei keine Temperatur nennt. Bestätigen oder Ändern entfernt den Hinweis.
- **IRC und NICS:** Die Unterschrift sagt, was die Reaktionskoordinate ist. Die Legende eines NICS-Scans entlang der Normalen nennt den Bereich.
- **EPR-Rechnung ohne Populationsanalyse:** ORCA-Ausgaben mit `NoPop` zeigen jetzt ihre Hyperfeinkopplungen. Die Seite „Spindichte“ nennt den Grund, warum sie leer ist.
- **Reaktionspfade, Frei zeichnen:** Mit gewähltem **Bildstil** bekommt das zusammengesetzte Bild Breite, Schriften und Linienstärken des Verlags, im Export und in der SI. Strukturen und Bilder schrumpfen mit. Die Zeichnung selbst und ihre CDXML/CDX bleiben, wie sie gezeichnet sind.
- **SI-Aufbau:** Die Liste der Kapitel liest sich wie eine Tabelle: je Kapitel ein Block, Häkchen, Name und Nummer in festen Spalten, Texte mit eigenem Zeichen.
- **Dateileiste:** Namen sind beim ersten Öffnen eines Tabs nicht mehr abgeschnitten, wenn Platz ist.
- **Tab Export, SI-Aufbau einer Verbindung:** Eine Zeile nennt, wo die Gesamt-SI des Projekts steht.
- **Ein Name:** In der englischen Oberfläche heißt die Gesamt-SI überall „Complete SI“.
- **Tempo:** Das Programm startet schneller, öffnet Verbindungen und Tabs schneller und zeichnet nach einem Klick sofort. „Rückgängig“ geht schneller, am deutlichsten bei verschobenen Beschriftungen und im DFT-Tab. Beim Tippen wartet es wie bisher, bis du kurz innehältst. In Pausen bereitet es die Tabs mit Daten vor, solange genug Arbeitsspeicher frei ist. Der erste Klick auf einen Tab zeigt ihn dann schneller. Der Wechsel zwischen hell und dunkel, das Zoomen in 3D-Bildern und das Lesen großer Cube-, AICD- und NICS-Dateien gehen schneller. Zahlen und Abbildungen sind dabei unverändert.
- **Aussehen:** Überschriften stehen in allen Tabs mittig zwischen zwei Linien, Tabellenköpfe sind grau und fett, „In die SI“ ist ein Schalter in der Titelzeile, und Karten nutzen die volle Höhe.
- **Tabellen in der SI:** mehr Abstand zwischen Kopf und erster Zeile.

### Behoben
- Summenformeln stehen auch im Methodentext mit tiefgestellten Zahlen (CH₂Cl₂), wie schon in den Bildunterschriften.
- **Nach dem SI-Export** steht in der Meldung, wenn NMR-Daten geladen, aber noch nicht bestätigt sind. Bisher hieß es, sie seien nicht vorhanden.
- **Projektseite:** Eine neue Verbindung erscheint auf der Projektseite, sobald du sie schließt.
- **„Weitere“ offen:** PDF, SVG und PNG, die bei offenem Tab „Weitere“ ins Fenster gezogen wurden, landeten als Struktur, NMR-Spektrum oder Foto statt in diesem Tab.
- **ORCA-Energien mit TD-DFT:** Enthält eine Rechnung `%tddft`, gibt ORCA als Endenergie die eines angeregten Zustands aus, auch bei einem einfachen Einzelpunkt. DFT-Tab, SI, Energietabelle, zusammengesetzte Energien, Energieprofile und Vergleichstabelle weisen jetzt darauf hin, DFT-Tab und SI nennen dazu die SCF-Energie. Die Werte selbst bleiben gleich.
- **Weitere Methoden für angeregte Zustände in ORCA:** Dasselbe gilt für ADC(2), EOM-CCSD, STEOM-CCSD und STEOM-DLPNO-CCSD, und bei ROCIS ist die Endenergie nicht die SCF-Energie. Zu welchem Zustand die Endenergie gehört, ergibt sich aus den gedruckten Zahlen.
- **Frequenzen der falschen Geometrie:** Bei ORCA-Optimierungen mit `Calc_Hess` oder `Recalc_Hess` ohne `Freq` am Ende standen H, G und die Frequenzen einer früheren Geometrie neben den endgültigen Koordinaten. Sie werden nicht mehr gezeigt, *E*_el ist jetzt die Endenergie, und der DFT-Tab nennt den Grund. In solchen Projekten ändern sich dadurch Zahlen.
- **Broken Symmetry und ⟨S²⟩:** Der SI-Text offenschaliger ORCA-Rechnungen nennt ⟨S²⟩ wie gedruckt. Eine Broken-Symmetry-Rechnung heißt auch so, mit *M*_S, und trägt nicht mehr die Multiplizität ihres High-Spin-Starts.
- **Methode berechneter Spektren:** Spektren aus EOM-CCSD, STEOM-CCSD, ADC(2), ROCIS und QD-NEVPT2 heißen in Unterschrift, Tabelle und im Namen neuer Einträge nicht mehr „TD-DFT“.
- **Natürliche Orbitale** (`.uno`, `.unso`) zeigen nur ihre Besetzung. Die Energien in diesen Dateien gehören zu anderen Orbitalen.
- **Zweiatomige Moleküle** wie O₂ wurden im DFT-Tab nicht gezeichnet („float division by zero“), wenn sie längs der z-Achse liegen, wie es die meisten Programme ausgeben. Jetzt siehst du sie von der Seite.
- **Verbindung aus dem MS-Bericht:** Beim Übernehmen der Formel im HRMS-Tab gingen Laborbuchnummer, Notiz und weitere Angaben der Verbindung verloren. Sie bleiben jetzt.
- **ORCA-Ausgaben ohne Kopfbild** werden an der Versionszeile erkannt.
- **Konvergenz bei CASSCF:** Viele konvergierte Rechnungen galten als „convergence not confirmed“, auch im SI-Text, und hatten keinen Diradikalindikator. Beides ist korrigiert.
- **Tabelle der Anregungen:** sie brach ab, wenn eine ROCIS-Ausgabe eine Zeile mit 0 eV enthielt und die Schwelle für f aus war.
- **TD-DFT auf einer Broken-Symmetry-Lösung:** Zustände sind nicht mehr als Triplett gekennzeichnet. Die gedruckte Multiplizität ist dort nur ein gerundeter Wert.
- **Zeicheneditor auf Deutsch:** Meldungen nach einem Klick, etwa wenn ein Ring nicht passt, erschienen auf Englisch.
- **Hinweise mit falschen Namen:** Einige Texte nannten Knöpfe oder Felder, die anders heißen, und einer sagte „unten rechts“ für den Knopf **Exportieren** oben rechts. „Verbindung hinzufügen“ sagt jetzt, dass die App nach Verschieben oder Kopieren fragt.
- **Zu dünne Linien in Reaktionsprofilen:** Exportierte Profile und zusammengesetzte Bilder halten die kleinste Linienstärke des Bildstils ein.
- **Excel-Mappen:** „Alles exportieren“ gleich nach dem Öffnen einer Verbindung ließ in den Excel-Mappen manche Ergebnistabellen aus (zum Beispiel HOMA, Packungskontakte, TD-DFT-Übergänge).
- **Umbenennen:** Ein noch nicht bestätigter Name bleibt bei seinem Eintrag, wenn du ein anderes Spektrum anklickst.

## 2.0.4 – 2026-12-30

### Highlights
- **Schnellerer Start:** Die App baut ihren Schriften-Cache nicht mehr bei jedem Start neu auf, was allein auf dem Mac viele Sekunden dauerte.
- **Lesbare Update-Meldung:** Die Änderungen sind formatiert, und das Fenster ist größer.

### Geändert
- **Update-Meldung:** Die Änderungen stehen als formatierter Text mit anklickbaren Links da, ohne die Download-Tabelle. Das Fenster ist größer und lässt sich verändern, und **Aktualisieren** ist vorausgewählt.

### Behoben
- **Langsamer Start der heruntergeladenen App:** Der Schriften-Cache wurde in einen temporären Ordner geschrieben und ging beim Beenden verloren. Er bleibt jetzt erhalten; neu entsteht er nur beim ersten Start nach einem Update oder nach dem Installieren einer Schrift.

## 2.0.3 – 2026-12-30

### Highlights
- **Rechnungen mit Banden nur im UV:** Der TD-DFT-Tab blieb leer, wenn eine Rechnung im Normierungsbereich kein Signal hatte.
- **CASSCF und NEVPT2 werden richtig benannt** statt als TD-DFT.

### Behoben
- **Leere Abbildung im TD-DFT-Tab:** Ohne Messung wird eine Rechnung ohne Signal im Normierungsbereich jetzt auf ihre stärkste Bande normiert, und ein Hinweis unter der Abbildung sagt das. Neben einer Messung wird sie weiterhin ausgelassen, und der Hinweis nennt, wo man den Bereich ändert.
- **Name der Methode:** Spektren aus CASSCF- und NEVPT2-Rechnungen hießen TD-DFT, auch in der Bildunterschrift und der Tabellenüberschrift der SI. Früher hinzugefügte Einträge behalten ihren Namen: Datei entfernen und neu hinzufügen, dann stimmt er.

## 2.0.2 – 2026-12-25

### Highlights
- **SI als PDF:** Die SI einer Verbindung und die Gesamt-SI des Projekts kommen als Word-Datei, als PDF oder beides.
- **SI neu gesetzt:** Inhaltsverzeichnis, Seitenzahlen S1, S2 …, nummerierte Unterkapitel, und jedes Kapitel beginnt mit seinem Methodentext auf einer neuen Seite.
- **Kleinere Word-Datei:** Die SI der Beispielverbindung schrumpft von 45 auf unter 4 MB, und die Diagramme bleiben Vektorgrafiken.
- **Speichern repariert:** Nach dem Zoomen der 3D-Ansichten im EPR-Tab ließ sich die Verbindung nicht mehr speichern.

### Neu
- **SI als PDF:** Unter **Datei** im Tab **Export** und im Reiter **Export** des Projekts wählst du **Word und PDF** (Vorgabe), **Word** oder **PDF**. Beide Dateien haben denselben Inhalt und dieselben Nummern. Im PDF sind Diagramme Vektorgrafiken, 3D-Bilder und Fotos haben bis zu 600 dpi, das Inhaltsverzeichnis lässt sich anklicken und die Kapitel stehen als Lesezeichen darin. Lässt sich das PDF nicht schreiben, bleibt die Word-Datei, und die Meldung nennt den Grund.

### Geändert
- **SI einer Verbindung:** mit Inhaltsverzeichnis auf eigener Seite, Seitenzahlen S1, S2 … und nummerierten Kapiteln wie in der SI des Projekts. Verzeichnis und Seitenzahlen lassen sich unter **SI-Form** ausschalten.
- **Kapitel der SI:** Jedes Kapitel beginnt auf einer neuen Seite mit seinem Methodentext, danach folgen auf der nächsten Seite Abbildungen und Tabellen; ein Text aus wenigen Zeilen steht direkt über ihnen. NMR, Kristallstruktur und Rechnungen haben nummerierte Unterkapitel.
- **Rechnungen in der SI:** Struktur, Angaben, Koordinaten und Orbitale jeder Rechnung stehen in einem festen Raster.
- **Seiten besser gefüllt:** Text, Abbildungen und Tabellen teilen sich eine Seite. Der Text ist überall im Blocksatz, leere Absätze sind weg, und der Text zum Pulverdiffraktogramm hat dasselbe Format wie die anderen.
- **Tabellen in der SI:** Spalten sind so breit wie ihr Inhalt, lange schmale Tabellen stehen in Blöcken nebeneinander, und kurze Tabellen werden nicht mehr über zwei Seiten geteilt.
- **Word-Datei der SI, viel kleiner:** Bilder werden für die Größe gespeichert, in der sie gedruckt werden, 3D-Bilder und Fotos mit bis zu 400 dpi. Die Abbildungen im Ordner `figures/` bleiben unverändert groß.
- **Orbitale und Packungsbilder** sind in SI, Folien und Export schärfer.
- **H-Zelle:** Die Spalte der theoretischen Kapazität heißt *Q*(theo) (= 100 %) statt nur *Q*, steht über ihren Feldern und erklärt sich beim Überfahren.
- **Kennzahlen oben rechts** erklären sich beim Überfahren. „Eingabe“ im DFT-Tab heißt jetzt **Eingabedateien**, nennt die Rechnungen ohne Eingabedatei und führt beim Klick zu ihrer Tabelle.

### Behoben
- **Speichern nach dem Zoomen im EPR-Tab:** Nach dem Zoomen der Spindichte oder der Kopplungen meldete die App „Nicht gespeichert: cannot represent an object“, und die Verbindung ließ sich nicht mehr speichern.
- **Bild- und Tabellennummern** in der Word-Datei sind so fett wie das Wort davor.
- **EPR, Legenden** von Spinzählung, Kinetik und Simulation sind immer englisch wie alle Beschriftungen in Abbildungen.
- **Methodentexte:** Zahlen in Gerätenamen wie „P-100“ werden nicht mehr hochgestellt, und die Einheit im NBO-Text hat ihren Exponenten.

## 2.0.1 – 2026-12-24

### Highlights
- **Update in der App:** neue Versionen lassen sich ab jetzt direkt in Elucida laden und einspielen.
- **NMR gestapelt:** Spektren mehrerer Verbindungen oder Bedingungen übereinander, auf Wunsch mit unterbrochener ppm-Achse.
- **Orbitalübersicht:** alle Orbitale eines Bereichs oder der aktive Raum auf einer Tafel, für die SI auf A4 angeordnet.
- **H-Zelle:** Kapazitätsverlust pro Zyklus und pro Tag aus einem Fit.
- **Ruhigere Karten:** einheitliche Abstände, klare Gruppen und kleinere Achsenschrift.

### Neu
- **Vergleich „NMR gestapelt“:** 1D-Spektren eines Kerns von mehreren Verbindungen oder von einer Verbindung unter mehreren Bedingungen übereinander auf gemeinsamer ppm-Achse. Abstand, Bereich, Farbe und Beschriftung (auf Wunsch mit Lösungsmittel, Frequenz und Temperatur) sind einstellbar, ebenso die Skalierung auf das höchste Signal eines Bereichs, ohne Lösungsmittelsignal und mit eigenem Faktor je Spektrum. Die ppm-Achse lässt sich unterbrechen: mehrere Bereiche nebeneinander im selben Maßstab, dazwischen ein Achsenbruch. Unterschrift und Methodentext nennen die gezeigten Bereiche, dazu wie die CSV jeden Faktor. Nötig sind eigene Spektren mit bestätigter Phase und Referenz; ein MNova-Bild ohne Messpunkte wird mit Grund abgelehnt.
- **NMR, Nachkommastellen in der SI:** Verschiebungen aller Kerne außer ¹H stehen in der SI mit einer Stelle, auch wenn die Zeile aus dem MNova-Text oder der Peakliste kommt. „Wie in der Quelle“ (Seite SI-Text) behält die Stellen; der eingefügte Text ändert sich nie, und Signale, die gerundet gleich wären, behalten eine Stelle mehr.
- **Update in der App:** „Aktualisieren“ in der Update-Meldung lädt die neue Version, prüft ihre Prüfsumme, und nach „Neu starten“ ersetzt Elucida sich selbst. Startet die neue Version nicht, kommt die bisherige zurück; sonst wird sie nach einer Minute entfernt. Ohne Schreibrechte bleibt es beim Link zur Release-Seite.
- **H-Zelle, Kapazitätsverlust:** Auf Wunsch gibt ein linearer oder exponentieller Fit der Entladekapazität (letzte N oder alle ausgewerteten Zyklen) den Verlust in % pro Zyklus und pro Tag mit Standardfehler und R². Der Fit lässt sich im Bild zeigen, Tabelle, CSV, Bildunterschrift und Methodentext nennen Modell, Zyklen und Bezug.
- **DFT, Orbitalübersicht:** Ein Knopf stellt alle Orbitale eines Bereichs (HOMO−3 bis LUMO+3 oder nach Nummer) in der eingestellten Ansicht auf eine Tafel, mit Nummer, HOMO/LUMO und auf Wunsch Energie darunter, α und β getrennt. Auf Wunsch kommt jedes Orbital auch als eigene, gleich große SVG. „Aktiver Raum“ zeigt bei Multireferenz-Rechnungen alle aktiven Orbitale mit der Besetzung aus der Datei. In der SI wird die Tafel für die A4-Seite neu angeordnet und bei vielen Orbitalen auf mehrere Seiten geteilt.

### Geändert
- **Seiten mit nur einem Thema** (NBO, NICS, ACID, HOMA …) haben keine Leiste mehr: Die Befehle von „⋯“ stehen unten in der Karte, und ein Knopf neben dem Seitenumschalter öffnet eine geschlossene Karte wieder. Die Zeichenfläche der Ergebnisseiten füllt ihren Rahmen.
- **Achsentitel und Achsenzahlen** sind in der automatischen Größe kleiner (bei der Standardgröße 16 und 14 pt statt 21 und 16 pt), auch in vorhandenen Projekten. Eigene Größen bleiben; die alten Werte lassen sich unter „Schrift“ eintragen.
- **Karten mit Einstellungen:** Alle Zeilen stehen in einem einheitlichen Raster mit gleichen Abständen. Unter dem Titel steht eine Linie, Gruppen haben eine Überschrift zwischen zwei Linien, und feine Linien trennen ihre Zeilen. Statt Häkchen schalten Schalter am rechten Rand Messungen, Banden, Orbitale und Fragmente an und aus. Listen haben Spaltenköpfe, Felder beginnen an einer gemeinsamen Kante, und die fertigen Zeilen für IR, Raman, EA und HRMS sehen überall gleich aus.
- **Lange Karten** (Schrift, Achsen, Labels, Bilder und weitere) sind in Gruppen mit je einer Überschrift geteilt. Hinweise mit mehreren Aussagen stehen in einzelnen Absätzen.
- **Lange Texte:** Felder für Namen und Texte brechen um und bekommen beim Schreiben weitere Zeilen, ebenso Achsentitel, Bildunterschriften und die Angaben des Projekts. Lange Dateinamen, Listeneinträge und Auswahlen werden nicht mehr gekürzt.
- **Listen in den Karten** zeigen Schalter am rechten Rand statt Kästchen.
- **HPLC + TGA, Integration:** Peaks, Stufen und DSC-Peaks stehen als Tabelle mit einer Zeile je Eintrag: Name oder Solvat, Grenzen und Ergebnis.

### Behoben
- **HPLC, Peaknamen:** ein eingetippter Name eines Peaks wurde nicht gespeichert.
- **Fenster „Exportieren“:** beim Öffnen blitzt unter Windows kein leeres Fenster mehr auf.
- **NMR, Texte:** ohne Beschriftungen im Bild war die Karte rechts abgeschnitten.
- **Zeicheneditor unter macOS:** Die Knöpfe für Rückgängig, Wiederholen, Aufräumen und Name zu Struktur hatten keine Wirkung; Kopieren und Einfügen über unsere Knöpfe nutzten die falsche Taste.

## 2.0.0 – 2026-12-23

Elucida hat eine neue Oberfläche: große Abbildung, die Einstellungen als Themen unter ihr und „Exportieren“ in jeder Ansicht oben rechts. Neu sind unter anderem der Tab „HPLC + TGA“, der SI-Aufbau mit Vorgaben der Verlage, ein überarbeiteter Reaktionspfad und ein neuer Zeicheneditor. Dazu kommen viele Korrekturen beim Lesen, Rechnen und Speichern; schon gespeicherte Zahlen ändern sich nur dort, wo vorher falsch gelesen wurde, sonst erst auf „Neu auswerten“.

### Highlights
- **Neue Oberfläche:** große Abbildung, die Einstellungen als Themen darunter und „Exportieren“ (Strg+E) in jeder Ansicht oben rechts.
- **SI von Anfang bis Ende:** Kapitel, Reihenfolge und eigene Texte festlegen, mit Vorgaben für ACS, Angewandte, Nature, Elsevier und Thieme.
- **NMR:** eigene FIDs ohne TopSpin auswerten, auch ¹⁹F, ³¹P, ¹¹B und andere Kerne, 2D-Spektren und ein Methodentext mit den verwendeten Werten.
- **Neuer Tab „HPLC + TGA“:** Chromatogramme mit Peakflächen, ee und dr, TGA und DSC.
- **UV-Vis und Fluoreszenz:** Bindungskonstanten aus Titrationen, Eyring-Parameter und relative Quantenausbeuten.
- **Elektrochemie:** CV-Dateien von mehr Geräten, Elektrolyse mit Faraday-Ausbeute, Maßstabsbalken.
- **DFT und Reaktionspfad:** ORCA 7.0, zusammengesetzte Energien, Barrieren, Konformere und Export des Diagramms als CDXML.
- **Neuer Zeicheneditor** für Strukturen und Schemata, dazu PowerPoint-Export mit bearbeitbaren Tabellen.

### Neu

#### Oberfläche
- **Tastatur und Bildschirmleser:** Die ganze Oberfläche lässt sich mit der Tastatur bedienen, ein Rahmen zeigt die Stelle, und Bildschirmleser nennen Felder, Schalter und den Inhalt der Abbildung.
- **Im Bild verschieben:** Texte, Legende, Inset, Pfeile und Strukturen lassen sich auch mit Pfeiltasten oder über Zahlenfelder versetzen, und „Text hinzufügen“ legt eigene Texte an.
- **Darstellung:** Format bietet eine auch bei Farbsehschwäche unterscheidbare Kurvenpalette und einen hohen Kontrast.
- **Entfernen in jedem Tab:** Messungen, Rechnungen, Spektren, Fotos, Struktur und Schema lassen sich samt ihren Dateien und mit Rückgängig entfernen; die Dateien kommen erst beim Schließen der Verbindung in den Papierkorb.
- **Achsentitel** brechen bei Überlänge vor der Einheit um und stehen wie andere feste Texte mit ihrem Format im Textfeld, dazu ein Knopf Ω für Sonderzeichen.
- **Zweite x-Achse** in eV oder 10³ cm⁻¹ für UV-Vis, TD-DFT und Fluoreszenz.
- **Atome nach Namen** wählen in X-Ray und DFT, zum Beispiel „C1, N2“ für einen Abstand.

#### Analytik und NMR
- **Tab „HPLC + TGA“:** Chromatogramme mit Peakflächen, ee und dr, TGA mit Massenverlust im Vergleich zum Solvatgehalt und DSC mit Schmelzenthalpie und Onset.
- **HPLC + TGA, Überlagern:** mehrere Messungen einer Verbindung in einem Bild, gestapelt oder übereinander.
- **IR** liest JCAMP-DX und einfache Textdateien, **HRMS** Rohdaten als mzML mit wählbaren Scans.
- **Berichte:** Werte der Elementaranalyse und Peaktabellen aus PDF oder Bild erscheinen mit Bildausschnitt, übernommen wird nur, was angekreuzt ist.
- **NMR, nie verarbeitete Messungen:** 1D-FIDs ohne TopSpin-Verarbeitung lassen sich auswerten, mit änderbarem Fenster und Punktzahl sowie Vorschlägen für Phase und Referenz, die zu bestätigen sind.
- **NMR, andere Kerne** (¹⁹F, ³¹P, ¹¹B, ²⁹Si, ¹⁵N …) lassen sich ganz auswerten: Integrale mit Kernzahl, große Kopplungen von Hand, breite Singuletts und Nachkommastellen je Spektrum.
- **NMR-Abbildungen** wie in MNova: jede Linie der bestätigten Signale mit Verschiebung, Integrale mit Klammer und Wert, Lösungsmittel in Grau und vorgeschlagene Ausschnitte für enge Multipletts.
- **2D-NMR** mit 1D-Spuren oben und links und beschrifteten Kreuzsignalen.
- **NMR, Methodentext:** Die SI beschreibt die Auswertung eigener 1D-Spektren mit den benutzten Werten.

#### UV-Vis und Fluoreszenz
- **Titration:** 1:1-Bindungskonstante aus einem globalen Fit über mehrere Wellenlängen mit 95-%-Intervall; legen die Daten K nicht fest, stehen dort Schranke und Grund.
- **Kinetik:** ΔH‡, ΔS‡ und ΔG‡ nach Eyring aus den Fits der Reihen oder aus eingetragenen k-Werten.
- **Fluoreszenz:** relative Quantenausbeute aus Verdünnungsreihen von Probe und Standard.
- **Fluoreszenz:** Das Feld „Emission [nm]“ legt fest, in welchem Bereich λem gesucht und normiert wird.

#### Elektrochemie
- **CV** liest auch EC-Lab (.mpt), CH Instruments, Autolab NOVA und PSTrace; bei anderen Textdateien wählt man Spalten und Einheiten selbst.
- **CV:** Das Vorzeichen des Stroms ist je Messung umkehrbar, und der SI-Text nennt es.
- **H-Cell:** Spannungs- und Energieeffizienz je Zyklus, sobald angegeben ist, dass die Zellspannung gemessen wurde.
- **H-Cell, Seite „Elektrolyse“:** Strom und Ladung gegen die Zeit mit Abzug einer Blindkurve, Faraday-Ausbeute und F/mol.
- **Maßstabsbalken** in CV und CV-Vergleich statt der Zahlen an der y-Achse.

#### DFT
- **ORCA 7.0:** Einzelpunkte, Optimierungen, Frequenzen mit IR und Raman, CPCM, TD-DFT (Singuletts), IRC, Ladungen und Spinpopulationen werden gelesen.
- **Zusammengesetzte Energien** im DFT-Tab und im Reaktionspfad: Einzelpunkt, thermische Korrektur, Solvatationsbeitrag und eigene Summanden mit Herkunft; fehlt ein Summand, gibt es keinen Wert.

#### Reaktionspfad
- **Eine Seite** statt „Gestalten“ und „Rechendaten“: Das Diagramm folgt jeder Änderung, ein Klick ins Bild führt zur passenden Einstellung.
- **Barrieren und Differenzen** (ΔG‡, ΔΔG‡) als gerechnete Pfeile, Beschriftungen mit Tief- und Hochstellung, Achsenbereich und Strukturen an den Stufen.
- **Konformere:** je Stufe tiefstes *G* oder Boltzmann-Summe; verschiedene Temperaturen oder Methoden werden gemeldet.
- **Bezug und Summen:** Der Bezug ist frei wählbar, und eine Stufe kann die Summe mehrerer Rechnungen sein, mit Prüfung von Atomen und Ladung.
- **Export:** Diagramm auch als CDXML, Barrieren und Konformere als Tabelle, in der SI auf Wunsch Methodentext, Energietabelle, Konformere und Koordinaten.

#### Vergleiche
- **Zusammenstellung:** mehrere Vergleiche und fertige Abbildungen als Felder a, b, c in einem Bild mit gleicher Schrift und ausgerichteten Achsen.
- **CV-Vergleich:** eigener Faktor je Kurve und Umschalter „Gestapelt | Überlagert“.

#### SI und Export
- **SI-Aufbau** für eine Verbindung (Tab „Export“) und für das ganze Projekt (Projektseite, Reiter „Export“): Reihenfolge, Kapitel, eigene Texte sowie Breite, Anordnung und Unterschrift der Abbildungen festlegen, mit Vorschau der Word-Seiten.
- **Vorgaben der Verlage** (ACS, Angewandte, Nature, Elsevier, Thieme) für Bildstil, SI-Form und Datenregeln, jede mit Quelle und Abrufdatum, dazu eigene Vorgaben und eine Prüfung der SI.
- **Exportieren** überall gleich (Strg+E): die gezeigte Abbildung oder alles als SVG, PowerPoint, PDF, PNG, CSV, Excel und Word, auch für Vergleiche, Reaktionspfade, Synthese, NMR und die Struktur.
- **PowerPoint** enthält die Abbildungen als SVG mit Bildunterschrift und die Tabellen als bearbeitbare Tabellen.
- **Word-SI** mit Alternativtexten für Bilder, echten Überschriften und Dokumenttitel.

### Geändert

#### Oberfläche und Geschwindigkeit
- **Neuer Zeicheneditor (ReShiki)** in Verbindung, Synthese und Reaktionspfad, deutsch und englisch, hell und dunkel; vorhandene Zeichnungen öffnen sich weiter, und ihr Stand vor dem ersten Speichern bleibt in `.editor-backups/`.
- **Fenster** passt jetzt auf Bildschirme mit 720 Punkten Höhe, und Fehlermeldungen bleiben, bis man sie schließt oder der Fehler behoben ist.
- **Große ORCA-, Molden- und Cube-Dateien** laden im Hintergrund mit Anzeige und „Abbrechen“.
- **Orbitale, NTOs und Spindichten** drehen flüssig und scharf, und Isowert und Dichteanteil werden im Hintergrund gerechnet.
- **Dunkler Canvas:** Moleküle und Isoflächen behalten Farbe und Beleuchtung; Exporte bleiben unverändert.
- **Atomlabels** sind bei Orbitalen und ab 100 Atomen zunächst aus, und Ziehen über einem Label dreht das Molekül.
- **Schneller:** Molden-Orbitale, große ORCA-Ausgaben, Atomlabels großer Moleküle, die Projektseite und die EPR-Anpassung.
- **Struktur in Fluoreszenz, TD-DFT und IR** steht ohne eigene Einstellung lesbar groß an einer freien Stelle.

#### Auswertung
- **NMR, Signalsuche und Integrale:** Rauschen, Satelliten und Lösungsmittel werden nicht mehr als Signale vorgeschlagen, die kleinste Fläche ist einstellbar, und Integrale bekommen einen festen Rand.
- **NMR, Basislinie, Referenz und Phase:** Breite Signale bleiben erhalten, eine nicht eindeutige Referenz wird nicht mehr vorgeschlagen, und die Phase wird genauer vorgeschlagen.
- **NMR:** Nach geänderter Verarbeitung stehen bestätigte Signale auf „prüfen“ und werden erst nach erneutem Bestätigen gedruckt.
- **NMR, Abbildung und SI-Text:** Die Abbildung steht groß wie in Word da, und fehlende, weil unbestätigte Signale werden genannt.
- **MNova-Dokumente:** „Neu einlesen“ bringt Abbildungen und Berichte auf den neuen Stand, statt alles doppelt anzulegen.
- **NMR-Vorhersage** nur noch für ¹H und ¹³C und nur die Lagen, ohne Kopplungen.
- **H-Cell, erster Zyklus:** „Ohne 1. Zyklus“ (für neue Messungen an) lässt ihn bei Erhalt, Effizienz und Mittelwerten weg; vorhandene Auswertungen bleiben bis „Neu auswerten“.
- **SEC, Methodentext** nennt Potentialzuordnung, Basislinie und Differenzspektren auch ohne Nernst-Fit.
- **Achsenbereiche** gelten nur für die Größe, für die sie eingestellt wurden, und eine neue Bildgröße lässt verschobene Elemente möglichst an ihrem Platz.

### Behoben

#### Oberfläche und Abbildungen
- Eigene Schriftgrößen wirken im UV-Vis-Bild auch auf das Inset und seine Tabelle.
- Ein Teilstrich-Schritt mit mehr als 50 Strichen wird mit Begründung abgelehnt.
- Automatisch platzierte Legenden und Labels liegen in Vorschau und Export gleich.
- IR und Raman mit Wellenzahlen im Bild: Legende und Struktur liegen nicht mehr auf Hilfslinien oder Kurve.
- Das Bild aus einem HRMS-PDF-Bericht wird in richtiger Druckgröße und mit mindestens 600 dpi exportiert.
- Ein hochgestelltes Minus in Vergleichslegenden erschien als Kästchen.
- Der Speicherverbrauch stieg beim Wechsel der Verbindung, beim Export der Gesamt-SI und beim Drehen von Orbitalen.

#### NMR, UV-Vis und Fluoreszenz
- NMR-Text mit Dezimalkomma, „¹H NMR“ mit hochgestellter Zahl, vertauschten Klammern oder fehlendem Punkt wird gelesen; Unklares wird gemeldet.
- „0H“ wurde gedruckt, dasselbe SVG ergab zwei Einträge, und im PNG eines NMR-Vergleichs fehlte das erste Spektrum.
- Die Referenz von ¹⁵N über ¹H nennt jetzt die gewählte Skala (NH₃ oder MeNO₂).
- Eigene NMR-Spektren liefen in PNG und PDF über die Achse hinaus.
- ε, manuelle Basislinie: Abgezogen wird der volle Mittelwert im gewählten Fenster; gespeicherte Auswertungen ändern sich erst auf „Neu auswerten“.
- ε: Zwei Einheiten in einer Serie werden abgelehnt, und eine geänderte Konzentration ändert nicht mehr die Einheit aller Serien.
- ε: Eine Schichtdicke im Probennamen („1mm cell“) wird nicht mehr als Konzentration gelesen; betroffene Verbindungen werden beim Öffnen korrigiert.
- ε: CSV-Dateien mit Dezimalkomma wurden als A = 0 gelesen.
- ε: Nach Dateien ohne Konzentration blieben Abbildung, Tabelle und SI-Text der vorigen Messung stehen.
- Fluoreszenz: Liegt λem bei der Anregungswellenlänge oder ihrem Doppelten, warnt Elucida vor Streulicht.
- TD-DFT: Faktor und Versatz stehen im Achsentitel und in der Bildunterschrift; CSV und Mausanzeige geben den echten Wert.

#### Elektrochemie, EPR und DFT
- H-Cell: y-Maximum je Größe, echte Zeiten an der Zeitachse, kein „100 %“ bei nur einem Zyklus und ein Hinweis bei vorzeitig beendeten Messungen.
- CV: Zahlen an den Peaks liegen nicht mehr auf Kurven, und eine entfernte Referenzmessung wird nicht still durch eine andere ersetzt.
- Kurven, die den Ausschnitt verlassen und wieder eintreten, bekommen keine falsche Verbindungslinie mehr.
- SEC: „0,45“ wird als 0.45 V gelesen, und Startzeiten mit Tag vor Monat oder AM/PM werden verstanden.
- EPR: Angaben wie „1p5mM“ gelten nicht mehr als Mikrowellenfrequenz.
- ORCA 5.0 mit Spin-Bahn-Kopplung (ROCIS): Als Oszillatorstärke wurde die Wellenlänge gelesen; betroffene Spektren bitte neu ansehen.
- ORCA-Rechnungen mit `UseSym`, TD-DFT-Tripletts aus ORCA 5.0 und Multireferenz-Orbitale werden richtig gelesen bzw. angeboten.
- DFT: Molden-Dateien und alte Energieprofile lassen sich entfernen.

#### Verbindung und Vergleiche
- Formel und Molmasse folgen jetzt immer der Zeichnung bzw. der getippten Formel; eine eigene Molmasse bleibt, mit Hinweis bei Abweichung.
- Elementaranalyse: „0.5 CH2Cl2 H2O“ rechnet ein ganzes H₂O, und das Feld zeigt, wie es gelesen wurde.
- HRMS ohne gefundenen Wert schreibt keine Zeile „found –“ mehr.
- Vergleiche verlieren keine schmalen Peaks mehr, und Bildunterschriften nennen nur gezeichnete Verbindungen.
- Fehlende Rohdaten oder veraltete Stände in Vergleichen werden gemeldet, statt still leere Kurven zu liefern.
- Zwei gleichnamige Vergleiche überschrieben gegenseitig ihre Dateien.
- Beim Entfernen eines Vergleichs gingen Änderungen eines anderen, offenen verloren.
- CV-Vergleiche von Square-Wave- und DPV-Messungen haben den richtigen Titel und Δ*I* an der y-Achse.

#### SI, Export und Daten
- Gesamt-SI: Fehlende Kapitel („Materials and Methods“ ohne Text, nicht gewählte Kapitel) werden gemeldet, statt Platzhalter zu schreiben oder still zu fehlen.
- Gesamt-SI: Der Export schreibt die Projektdatei nicht mehr neu, wenn sich nichts geändert hat.
- Abgewählte PNG-Abbildungen stehen nicht mehr in SI und Folien, und „&“ in eigenen Überschriften bleibt „&“.
- Ist eine Zieldatei geöffnet, bleiben alle bisherigen Dateien stehen, und lange Namen oder Namen wie „NUL“ verhindern den Export nicht mehr.
- SVG-Dateien sehen auch ohne die Schrift auf dem Rechner richtig aus.
- Scheitert das Speichern, bleibt eine Meldung mit „Erneut versuchen“, und eine von anderer Seite geänderte Projektdatei wird nicht überschrieben.
- Eine Verbindung wird ganz oder gar nicht in ein anderes Projekt verschoben.
- Exporte löschen keine gleichnamigen Dateien mehr endgültig.
- Dateien, die auf das Programmsymbol gezogen werden, landen im richtigen Tab, und ChemDraw-Dateien in Ordnern mit Umlauten werden gelesen.
- Datenpakete bereinigen auch Benutzernamen mit Leerzeichen oder Umlauten.

### Entfernt
- **Bisherige Oberfläche** mit der Spalte links und ihren Schritten.
- **Früherer Zeicheneditor** samt seiner Stöchiometrietabelle; schon übernommene Mengen bleiben.

## 1.5.1 – 2026-11-29

### Behoben
- **Update-Prüfung und Modell-Download unter macOS:** scheiterten auf manchen Macs mit „CERTIFICATE_VERIFY_FAILED“
  (die App fand keine Zertifikate); sie nutzen jetzt die mit der App gelieferten Zertifikate.

## 1.5.0 – 2026-11-28

### Neu

#### Vergleich
- **Vergleich vollständig:** neue Arten **H-Cell** und **UV-Vis-Kinetik** (Fits erster Ordnung als Schalter, Vorgabe aus),
  **SEC** und **TD-DFT** im Spektrenvergleich, **HRMS** und **Ausbeute** als Tabellenwerte, mehrere Messungen einer Verbindung.
- **Schnellvergleich** loser Dateien: Ablagefläche, Art aus der Datei gelesen, nicht erkannte Dateien mit Grund gelistet.

#### Abbildungen und Beschriftungen
- **Jeder feste Text im Bild änderbar:** Achsentitel, Zweitachsen, Legende, Farbskala, Inset-Köpfe und -Achsen,
  Tabellenköpfe in allen Tabs; in Vorschau, Export und Word-SI. Karte **Beschriftungen im Bild** gruppiert und
  aufklappbar; **Eigener Text** mit dem Texteditor des Synthese-Tabs (Knöpfe fett, kursiv, tief/hoch, keine Syntax).
- **Eigener Text in Beschriftungen im Bild:** ein getipptes `$` bleibt ein `$`; Tief- und Hochgestelltes steht aufrecht,
  nur selbst Kursivgesetztes ist kursiv; Tief-/Hochstellen wirkt auch auf ein einzelnes Zeichen; das Feld gilt 0,6 s nach
  der letzten Änderung und beim Verlassen; die Zeilenliste zeigt Text statt Markup; **Alle zurücksetzen** wirkt nur auf
  die gezeigte Ansicht.
- **Beschriftungen im Bild für eigene NMR-Spektren** (1D und 2D: Achsentitel, Titel des Spektrums; Spurnamen behalten
  ihr eigenes Feld) in Vorschau, SI und Vergleich; das Energieprofil listet seine y-Achse.
- **Schriftgrößen** für Achsentitel, Achsenzahlen und Legende (Karte Schrift und Linien, global oder **Nur dieser Tab**;
  leer = automatisch, aus der Bildgröße abgeleitet); in Vorschau, Export und Word-SI.

#### CV
- **Elektronenzahl n je Welle** gegen einen internen Ein-Elektronen-Standard (Fc, Ac2Fc) im selben Voltammogramm
  (Verhältnis der Hinpeakströme, Randles–Ševčík); D und Konzentrationen nur wie eingegeben. **Coulometrie** n = Q/(F·N).
  Grund statt Zahl, wenn n nicht angebbar ist; „scheinbar“ bei irreversibler Standardwelle; Hinweis, wenn n vom
  eingetragenen n abweicht. Karte im Schritt Auswertung, Ergebnistabelle, `_electrons.csv`, Blatt in der Mappe, Methodentext.

#### TD-DFT und 3D-Ansichten
- **NTO-Strukturen drehbar:** Ziehen dreht Loch und Teilchen gemeinsam; die eigene Ansicht wird je Zustand gespeichert
  und gilt für Export und SI. **Startansicht** in NTO, NBO, ACID, 3D-NICS und EPR-Rechnung.
- **3D-Ansichten bleiben bedienbar:** NTO, NBO, ACID, 3D-NICS und EPR-Spindichte rechnen ihr Bild nach dem Ziehen oder
  **Startansicht** im Hintergrund; eine veraltete Rechnung wird abgebrochen. Export, SI und Word warten weiter auf das volle Bild.
- **3D-Ansichten über die Grafikkarte** (Menü Format, standardmäßig an): Orbitalflächen rechnet in der Vorschau die
  Grafikkarte, beim Ziehen in voller Auflösung; Export, SI, Word und Vorschaubilder werden wie bisher gerechnet und bleiben
  gleich. Nach einem gescheiterten Grafikstart rechnet das Programm mit dem Prozessor.
- **NTO:** Die Anordnung von Loch und Teilchen bleibt beim Drehen die der automatischen Ansicht; **Startansicht** steht in
  der Darstellungskarte und ist in der Startansicht ausgegraut, wie bei NBO, ACID, 3D-NICS und der EPR-Rechnung.

### Geändert
- **Ruhigere Oberfläche:** Export-Kacheln ohne Blau (grauer Haken, abgewählte Kacheln abgeblasst); Chips mit grauer
  Fläche, wenn an; gewählte Tabellenzeile grau mit schmalem Akzentbalken am Rand; Schrittleiste ohne Nummernkreis bei nur
  einem Schritt; ruhigere Hinweise, stärkerer Kontrast bei deaktivierten Elementen; englische Knöpfe in Satzschreibung;
  helles Theme mit kräftigeren Rahmen und flachen deaktivierten Knöpfen; gestrichelter Rahmen für **Neue Verbindung** und
  die Ablagefläche des Schnellvergleichs; leerer Zustand im NMR-Tab.
- **TD-DFT-Tab** springt nicht mehr zur Projektseite und zeigt den großen Vergleich nicht mehr: ein Tab zeigt nur, was er
  selbst vergleicht oder auswertet.
- **Beispielprojekt** aus der Bibliothek wird immer neu aufgebaut und sagt das (Änderungen werden verworfen); ein
  fehlgeschlagener Aufbau zeigt einen Fehler, statt bei 96 % stehenzubleiben.
- **Dunkler Canvas:** Fotos (Küvettenfoto, Fotopaar der Fluoreszenz) behalten in der Vorschau ihre Farben; Achsen, Text,
  Kurven, Strukturen und der Pfeil zwischen den Fotos folgen dem dunklen Canvas. Export und Word-SI unverändert.
- **CV:** D, Q und N kursiv in den Karten; die Überschrift der Elektronenzahl passt in eine Zeile.
- **EPR:** Feld der Spezies mit Format-Knöpfen; X-Ray- und DFT-Felder mit Tooltips (PXRD, IRC, NICS-Scan).
- **HRMS:** Das Label am zugeordneten Peak zeigt den gefundenen Wert wie Tabelle und SI.
- **Word-SI:** Der Doppelpunkt nach „Figure Sn“ und „Table Sn“ ist nie fett; *ε* kursiv in der UV-Vis-Zeile; „cm-1“ bricht
  am Zeilenende nicht um; die Fußleiste nennt den Teil, der gerade geschrieben wird, und das Fenster zeichnet zwischen
  den Teilen neu.
- **Zeichenfläche:** Die Aktionen-Liste zeigt Ionen mit Ladung (C4H12N+, Cl-).
- **Export-Tab:** Die vier Export-Knöpfe sind gleich breit. **Datei-Menü:** Das Untermenü UV-Vis (ε) steht nur im Tab
  UV-Vis (ε).

### Behoben
- **TD-DFT:** Das eigene Normierungsfenster des ausgewählten Spektrums lässt sich wieder einstellen; Pfeile und getippte
  Zahlen springen nicht mehr auf „auto“ zurück; ohne eigenes Fenster zeigen die Felder „auto“.
- **UV-Vis-Excel-Report:** Das Diagramm A/d gegen c zeigt Punkte und Regressionsgeraden jetzt auch in der geschützten
  Ansicht (es las noch nicht berechnete Formeln, alle Punkte lagen bei y = 0); das Diagramm zeigt den Stand beim Export.
- **CV:** Der Pfeil der Messrichtung lässt sich wie ein Label auch knapp neben Strich und Spitze greifen.
- **NMR:** Spektren aus MNova-SVG schneiden die Endzahlen der ppm-Achse (10.0, 0.0) nicht mehr ab; Vorschau und Word
  nutzen eine Kopie mit Rand, die Datei selbst bleibt unverändert.
- **Einfügen aus ChemDraw** liest die Zwischenablage wie der Zeichner selbst; ist nichts lesbar, sagt eine Meldung das.
- **Beispielprojekt:** Beim ersten Aufbau bleibt die Startseite stehen, bis die Projektseite kommt (kein Sprung); das
  Küvettenfoto hat einen natürlich weißen Deckel.
- Dunkle Zeichenfläche blitzt beim Laden nicht mehr weiß auf.
- Zweimal hintereinander die Sprache wechseln wirft keinen Fehler mehr aus der Cluster-Ansicht.
- Speichern einer Datei scheitert unter Windows nicht mehr, wenn ein anderes Programm sie kurz hält (kurzer Wiederholversuch).
- Tab **Weitere** öffnet mit einem Projektzustand ohne Einträge.
- **3D-Ansichten bei 100 % Skalierung (Windows):** Das Bild beim Drehen erscheint wieder in voller Größe (dunkler Canvas;
  vorher halb so groß links oben). Nach **Startansicht** zeigen ACID, 3D-NICS und EPR-Spindichte bis zum scharfen Bild
  ein grobes Bild der neuen Ansicht, nie Molekül und Fläche in verschiedenen Drehungen.

## 1.4.0 – 2026-11-22

### Neu

#### Abbildungen und Beschriftungen
- **Beschriftungen im Bild in jedem Tab mit Abbildung** (UV-Vis, Fluoreszenz, HRMS, IR, CV, SEC, H-Cell, EPR, TD-DFT,
  Kinetik, Vergleichsstapel): eigener Text, Ausblenden und Zurücksetzen je Label (Karte und Rechtsklickmenü). **Eigene
  Zusatzlabels:** Rechtsklick auf eine freie Stelle, **Label hier einfügen**; ziehen, ausblenden, entfernen
  (**Eigene Labels entfernen**). Nie in Unterschriften oder Methodentexten.

#### Export und Tabellen
- **Tabellen je Tab:** ein CSV-Format (Komma, Dezimalpunkt, UTF-8, Köpfe „Name [Einheit]“, Rohwerte), eine Mappe
  `<Verbindung>_<Tab>_tables.xlsx` mit den Zahlen vom Bildschirm als Zahlenzellen, **Kopieren** an jeder Ergebnistabelle
  (Word und Excel).
- **Tab „Export“:** eine Karte je Abbildung und Tabelle; die Auswahl steuert **Bilder**, **Tabellen**, **PPTX** und
  **SI (Word)** über vier gleich große Knöpfe; **Alle**/**Keine**; ausgegraute Knöpfe nennen den Grund. **Alles
  exportieren** schreibt auch Tabellen.
- **Beispielprojekt** wird einmal je Version angelegt: erneutes Öffnen dauert etwa 0,2 s statt 19 s; der erste Aufbau zeigt den Fortschritt.

#### NMR
- **Vergleich eigener 1D-Spektren** (ein Kern, ein Lösungsmittel): **Einzeln**, **Überlagert** oder **Gestapelt**; mit
  Vergleichsunterkapitel in der SI exportierbar. Unterschrift mit Temperaturbereich und freiem Satz; zurückgehalten, bis
  Phase und Referenz jeder Spur bestätigt sind.
- **Vorhersage als Spur** auf Klick (nur Ansicht, nie in einer Ausgabe); Automatikbereich ¹H 9..0, ¹³C 200..0,
  erweitert um die Signale.
- Beispielprojekt: erfundene Temperaturreihe in S3.

#### HRMS
- **PDF-Berichte:** Bruker-SmartFormula-Layout wird automatisch gelesen (found aus dem Bericht, calc immer hier gerechnet,
  Warnung bei abweichendem calc des Berichts, Spektrenbild des Geräts wählbar); Kopfdaten (Pfad, Bediener, Probe) werden nie übernommen.
- **Unbekannte PDFs:** Kandidatenliste (Zeile, ppm gegen calc), nichts vorgewählt, Übernahme per Klick; **Texterkennung
  (OCR)** für Scans, auch für IR-Peakwerte. Feld für found von Hand immer verfügbar.
- **Mehr Addukte** (MeOH, MeCN, H2O, 2M, 2+, Formiat) und ein freies eigenes Ion.
- **Fremdpeaks und Reagenzien:** Hinweise auf Peaks, die zu bekannten Fremd-Ionen, Reagenzien oder Bruchstücken passen
  (5 ppm, einstellbar); nur am Bildschirm, nie in SI oder Exporten; **Eigene Fremdpeaks** je Rechner.

#### CV
- **Referenz per Klick:** Spalte Fc, **Referenz setzen** rastet auf die Peaks des Standards ein (Esc bricht ab); die
  Struktur des Standards steht über seiner Welle, in der Farbe der Referenzmessung oder schwarz.
- **D und k0 je Paar** in eigener Tabelle; k0 erst ab drei Vorschüben, als Bereich aus dEp, ohne iR-Kompensation als
  scheinbar gekennzeichnet; D nur für reversible Paare; neue `<name>_rate_fits.csv`.
- Abgelegte `.DTA`-Dateien werden nach Inhalt zugeordnet: Gamry-CV zu CV, zyklisches Laden/Entladen zu H-Cell, Bruker BES3T zu EPR.

#### Oberfläche
- **Rücksetzmenü der Tabs: Tab leeren (Daten und Einstellungen)** in jedem Tab (ein Rückgängig-Schritt, Dateien bleiben im Ordner; die Verbindung behält ihren Namen, ihre Zeichnungsdatei bleibt unverändert).
- **Menü Format, Oberflächengröße** 100/110/125/150 % je Rechner; **Jetzt neu starten** öffnet dieselbe Verbindung und denselben Tab oder die Projektseite wieder.

#### Strukturen und Salze
- **Gegenionen:** gängige Abkürzungen werden in Labels und Formeln aufgelöst (PF6, SbF6, AsF6, BF4, ClO4, OTf, NTf2,
  BArF, BPh4, OAc, NO3, HSO4, I3, SO4, N3); die Ladung wird aus dem Label gelesen (einstellige Ladung nur an einem
  einatomigen Ion wie Fe2+, „SO4 2-“ mit Leerzeichen). Mehrdeutige Labels wie SO42- und unausgeglichene Ladungen
  bekommen einen Hinweis statt einer Vermutung.
- **HRMS, Ion des Salzes:** Kation [M]+, Anion [M]- oder 2+/2-; Vorgabe ist der kohlenstoffhaltige Teil, Projekte mit
  ausgewertetem Bericht behalten das ganze Salz.
- **ChemDraw-Import:** aus ChemDraw eingefügte Ringe behalten ihre Doppelbindungen innen; ein Minus steht so hoch wie ein Plus.
- **Strukturzeichnung:** Doppelbindungen in Ringen beliebiger Größe (auch Makrozyklen) liegen innen; mittige Doppelbindungslinien (z. B. C=O) laufen bis zur Achse der Nachbarbindung.

### Geändert
- **Wechsel hell/dunkel** färbt das offene Fenster an Ort und Stelle um, statt es neu aufzubauen, und ist dadurch schneller.
- **Oberflächendurchsicht:** Tabellen, Listen und Bäume mit runden Ecken wie die Felder; die Tab-Leiste wird erst
  enger, dann geschoben (passt bei 1200 px); Meldungen stehen einzeilig in der Fußleiste („Details“ wächst nach oben);
  Ergebnistabellen ziehen erst die Zellen zusammen, dann zweizeilige Köpfe, bevor sie seitwärts scrollen; leere
  Spalten ohne Eingabe sind am Bildschirm verborgen (Dateien behalten sie); HRMS-Rohdaten und Isotope als Tabellen.
- Methodentexte und Unterschriften setzen Größen in Word und Vorschau kursiv; IR-/Raman-Peaks überall ganzzahlig.
- Einheitliche Großschreibung bei Chips, Platzhaltern, Tabellenköpfen, Hinweisen, Auswahlpunkten und Zellwerten (Symbole, Einheiten und Abkürzungen bleiben); Synthese-Spaltenkopf „eq. / %“; Schreibweise „MNova“.
- Export-Kacheln: Namen in zwei Zeilen, Symbole an die Vorschaufläche angepasst; DFT-Multireferenz-Auswertung als Karte in der linken Spalte; Abstände auf der Detailseite; einzelne Farbfelder.
- Linke Spalte in jedem Tab gleich breit; NMR-Aufnahmeparameter als Tabelle; Atomlabels in X-Ray/DFT halten Abstand;
  Labelabstände in UV-Vis/CV wachsen mit der Labelschrift.
- IR: eine PDF gilt nur an ihrem Layout als OPUS-Ausdruck; andere PDFs bieten ihre Werte als Kandidaten an.
- HRMS-Abbildungsseite: ein Satz statt der Anleitung, wenn ein Bericht oder Rohdaten kein Spektrum haben.
- CV: Zwei-Wellen-Schutz: ein Fenster mit zwei Paaren wird wie ein Randpeak markiert; vorgeschlagene Fenster enden auf halbem Weg zur Nachbarwelle.
- Tabellen nehmen weniger Zellrand, bevor sie seitwärts scrollen; kein fetter Kopf bei Auswahl.
- Beim Schließen oder Anlegen einer Verbindung werden verborgene Tabs zu Platzhaltern statt neu gebaut.
- CV: reine Referenzmessungen verlassen die Vorschubanalyse; Pfeil der Messrichtung oben links.
- Ergebnisseiten: die UV-Vis-Ergebnistabelle steht oben, **Kopieren** in ihrer Titelzeile; X-Ray-Tabellen stapeln sich
  bei schmalem Fenster; DFT-Energietabellen teilen die Namensspalte; Dateilisten so hoch wie ihre Zeilen.
- Schreibweise: „arb. u.“ für willkürliche Einheiten in Abbildungen, schmale Leerzeichen in n × Kern, Fc⁰/⁺ überall
  gleich, englische Texte mit -ize; die Wellenlänge des Raman-Lasers erscheint ganzzahlig.

### Behoben
- UV-Vis-Tab blieb nach dem Wechsel hell/dunkel leer.
- Zeichner: eine leere Zeichnung löscht Strukturdatei, Formel und Masse, statt „keine Struktur gefunden“ zu melden.
- „Alles zurücksetzen“ in der Label-Karte brachte den alten Text zurück; der IR-Tab verlor die Werte der Elementaranalyse (EA-Satz fehlte in der SI).
- Titelleiste über dem Bildschirmrand bei 150 % Skalierung (Startgeometrie begrenzt).
- MNova-SVGs mit „MS Shell Dlg 2“ oder ohne Schriftfamilie erscheinen in PDF und Word mit Arial.
- Dunkle Zeichenfläche: keine weißlichen dunklen Blau-/Grüntöne; Absturz beim Beenden durch WebEngine-Seiten; Absturz beim Beenden durch die Zwischenablage.
- Eigene NBO-Unterschriften und Dateinamen bei zwei Rechnungen; E1/2-Mittel in Abbildung und Methodentext gleich.
- Linke Spalte behält ihre Scrollposition nach dem Neuaufbau auch bei langsamem ersten Zeichnen.
- Absturz beim Zeichnen von Strukturen, die RDKit nicht bereinigen kann; Import scheiterte, wenn die Verbindung über einen Symlink geöffnet war.
- Breite Schriften (Windows): Fußleistenmeldung, NMR-Parameterspalte und gesetzte Zellen kürzen sauber.
- CV-Methodentext war in seiner Karte abgeschnitten; 3D-Atomlabels im Reaktionspfad überlappten.

## 1.3.0 – 2026-11-17

### Neu

#### Export und SI
- **Tab „Export“** (letzter Tab, Gruppe „Ausgabe“): Formate PDF, SVG, PNG und neu **PPTX** (eine Folie je Abbildung) für
  alle Abbildungen einer Verbindung; die Spalte **SI** wählt je Abbildung, was in die SI kommt.
- **Projektseite, Reiter „Export“:** Gesamt-SI (Vorlage, Kapitel, Optionen, Verbindungen) und Datensätze an einer Stelle.
- **Anforderungen der Zeitschriften:** Karte **Reinheit** im Tab Verbindung, **FID for Publication**, Bezeichner
  „Supplementary Figure“/„Figure S“ samt umgestellten Verweisen, Data Availability Statement.
- **Abbildung kopieren (SVG)** (Menü Bearbeiten, Strg+Umschalt+C / ⌘⇧C) für die rechts gezeigte Seite.
- **Schrift, Linien und Farben:** Kurvenbreite und Achsenlinien gehören zum Textformat (global oder „Nur dieser Tab“);
  feste Farbrollen (SEC Start/Ende, H-Cell, HRMS, EPR-Fits) je Abbildung wählbar.

#### NMR
- **Eigene Spektren aus Bruker-Rohdaten oder MNova-Dokumenten** (optional, Mnova-SVG bleibt Standard): Verarbeitung,
  Phase, Basislinie, Referenzierung, Integrale, Ausschnitte, Labels, 2D-Spektren; Tasten wirken ohne vorherigen Klick.
- **MNova-Export über ein installiertes MNova** (macOS und Windows; Windows noch nicht an einer echten Installation geprüft).
- Einzelne TopSpin-Dateien (fid, ser, acqus, 1r …) lassen sich wie in MNova ablegen.
- **Prüfungen:** Kernzahl gegen die Summenformel; ¹³C-Signale bei Lösungsmittel- oder Verunreinigungssignalen
  (Fulmer 2010); Verbindungsnummer und Messangaben im Spektrum; Prüfung des Achsenbereichs.

#### UV-Vis, Photophysik, TD-DFT
- **UV-Vis-Titration** im Kinetik-Tab (Äquivalente je Spektrum).
- **Fluoreszenz:** Lebensdauer aus Abklingkurven (1–2 Exponentiale, IRF), Kennwerte, Anregungsspektrum.
- **TD-DFT:** Tabelle der Anregungen und natürliche Übergangsorbitale (NTO).

#### IR, MS, Elementaranalyse
- Berechnetes gegen gemessenes IR (Frequenzen aus ORCA/Gaussian); **Raman**-Spektren.
- Elementaranalyse als Doppelbestimmung mit der 0,4-%-Prüfung; HRMS wie von den Zeitschriften verlangt mit 5 ppm geprüft.

#### CV
- Karte **Messbedingungen** mit dem Aufbau-Text, den die Zeitschriften verlangen.
- Pulsverfahren aus Gamry-Dateien (DPV, Square-Wave).

#### EPR
- Spindichte und berechnete Hyperfeinkopplungen aus Gaussian 16 und ORCA 4–6.1, Zuordnung zu den experimentellen
  Gruppen, **EasySpin-Startskript**.
- Messparameter und Einheit der Kopplungen in der Bildunterschrift; **Spinzählung** gegen eine Kalibrierung.

#### X-Ray
- **Packungsbild** mit Kontakten zwischen Molekülen und Symmetriecodes.
- **Pulverdiffraktogramm (PXRD)** aus der CIF, wahlweise gegen eine Messung.
- **Aromatizität (HOMA)**, auch im DFT-Tab.

#### DFT
- **3D-NICS** und **ACID** (aus der AICD-Ausgabe).
- **NBO-7**-Analyse (Ladungen, Wiberg-Indizes, NRT-Resonanzstrukturen).
- **Energietabelle** mit xyz-Koordinaten wie von den Zeitschriften verlangt; Atomladungen.

### Geändert
- **„Darstellung zurücksetzen“** (vorher „Alles auf Standard“) setzt nur das Aussehen einer Abbildung zurück, nie Daten
  oder Zahlen.
- Der Tab **„UV-Vis-Overlay“ heißt jetzt „TD-DFT“**; in der Tab-Leiste „TD-DFT“ und „Kinetik“.
- λ-Labels stehen knapp über ihrer Bande; der Pfeil der CV-Messrichtung steht über dem Voltammogramm.
- **Nichts wechselt von selbst:** abgelegte Dateien und Messdaten aus einem anderen Tab bleiben im offenen Tab, mit
  Einblendung und Punkt am Ziel-Tab.
- **Eine Meldung nach jedem Export** (Exportieren, SI, Gesamt-SI, Datenpakete).
- **Reaktionspfad** im Rahmen der Tabs (eine Reiterzeile, Aktionen daneben).
- **Schneller:** beim Wechsel der Verbindung werden die zuvor geöffneten Tabs nicht mehr alle neu gebaut; Orbitale und
  Flächen drehen ruhiger.
- Einheiten im Tabellenkopf statt in den Zellen; CV-Potentiale und Kinetik wie in Abbildung und Methodentext.
- Ergebnisseiten ohne Daten sind ausgeblendet.

### Behoben
- **Laden einer Vorlage löschte Daten** (Rechnungen und Auswerteeinstellungen wurden mitgetragen).
- **Verbindungsnamen mit Punkt** („S3.1“) ergaben Exporte namens „S3.pdf“.
- **Reaktionspfad:** Profil in PNG/PDF verschoben; ein vor dem Einsetzen des Profils geschlossener Pfad blieb leer.
- **Strengere Leser:** abgeschnittene oder beschädigte Dateien (ORCA/Gaussian, Gamry, BWSpec, Cary, EPR-Text, Cube)
  werden mit klarer Meldung abgelehnt statt verkürzt oder falsch gelesen; alte Projekte mit solchen Dateien öffnen weiter.
- **Datenpaket und Verschieben von Ordnern:** neue Rechnungs- und Messdateien (IR-Rechnung, EPR, ACID, NBO, Raman) fehlten.
- **SI und Word:** DFT- und EPR-Teile mit und ohne Messspektren, Abwahl von Abbildungen, Verweise, Unterschriften.
- **Zahlen:** kein „−0.000“ mehr; HRMS-ppm, Fluoreszenz- und CV-Werte gerundet wie in den Tabellen.
- Viele Details in EPR, X-Ray-Packung/PXRD, NMR, NTO/NICS/NBO und der Oberfläche (Beschriftungen, ausgegraute Karten,
  dunkles Design).

## 1.1.0 – 2026-11-13

### Neu
- **Neue Tabs:** H-Cell (Laden und Entladen) und UV-Vis-Kinetik.
- **Projektseite: Vergleich** mehrerer Verbindungen (CV-Stapel, UV-Vis-Overlay, Eigenschaftstabelle; Normierung auf eine
  Bande).
- **X-Ray:** Vergleich mit einer berechneten Geometrie.
- **EPR:** Basislinie nach Wahl, isotherme Zerfälle und Arrhenius, gemeinsamer Fit mehrerer S = ½-Spezies, Simulation
  unter der Messung.
- **CV:** Diffusionskoeffizient aus der Randles-Ševčík-Steigung.
- **Energieprofil** mit Multireferenz-Plateaus (CASSCF, NEVPT2, SORCI); Plateaus lassen sich ziehen.
- **SEC:** Ansicht „Heatmap“; **Overlay:** SORCI-Spektren.
- Mehrere Strukturen in einem Bild haben denselben Maßstab.

### Geändert
- Felder mit „auto“ oder „aus“ lassen sich mit einem Klick zurückstellen.
- CV: Basislinie endet 0,20 V vor dem Peak; die Stromdichte nimmt die eingetragene Elektrodenfläche.
- Mengenprüfung erlaubt über die Rundung hinaus nur 0,01 %; Kristalldaten-Tabelle in Normschreibweise.
- Einheitliche Tabellen und Listen in allen Tabs.

### Behoben
- EPR: Feldeinheit von Textdateien wird nicht mehr geraten; fehlende Kerne ergänzt; Unterschriften, Rampen und g nach
  der Kalibrierung.
- Einheitliche Atommassen (IUPAC 2021) und kaufmännische Rundung überall, auch im Excel-Report.
- Mindestbreite des Fensters, Seitenaufbau in Word und mehrere Details im Layout.

## 1.0.0 – 2026-11-11

Erste stabile Version.

### Was Elucida kann
- **Eine Verbindung, alle Daten:** Tabs in der Reihenfolge der SI – Verbindung (Name, Formel, Zeichnung), Synthese
  (Schema, Vorschrift, Mengenprüfung), NMR (MNova), IR + EA, HRMS, UV-Vis (ε aus Verdünnungsreihen), UV-Vis-Overlay mit
  TD-DFT, Fluoreszenz, CV, SEC, EPR, X-Ray (CIF), DFT (Geometrien, Orbitale, Energieprofil, NICS, Multireferenz) und
  fremde Abbildungen.
- **Abbildungen wie für die Publikation:** PDF, SVG und PNG in fester Größe, mit Struktur, Beschriftungen und
  Bildunterschrift; Vorschau maßstabsgetreu.
- **SI auf Knopfdruck:** Word-Abschnitt je Verbindung und Gesamt-SI für das ganze Projekt, Methodentexte der Auswertungen,
  Datenpakete für das Repositorium.
- **Projekte:** Übersicht mit Checkliste je Verbindung, Suche, Reaktionspfade über mehrere Verbindungen, Anbindung an den
  Rechencluster.
- **Zeichnen im Programm**; ChemDraw-Dateien werden unverändert übernommen.
- Deutsch und Englisch, helles und dunkles Design, Windows, macOS und Linux.
