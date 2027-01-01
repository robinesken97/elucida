"""Verbindungsname in Datei- und Ordnernamen: Zerlegen in Wörter, Kürzel („AB-12“, „3a“), Zahlen; was nur Messart, Datum,
Gerät, Lösungsmittel oder Einheit nennt, zählt nicht. Kein Qt, keine Dateien: reine Textregeln für `folder_import`."""
from __future__ import annotations

import re
from collections import Counter
from typing import NamedTuple

# Wörter, die nie eine Verbindung nennen (klein geschrieben, ohne Umlaute wie „ae“)
GENERIC = set("""
uv vis uvvis nir abs absorbance absorption absorptionsspektrum absorptionsspektren extinktion eps epsilon cary titration
kinetik kinetics kinetic stabilitaet stability decay lifetime lebensdauer irf prompt fluoreszenz fluorescence emission excitation anregung
em ex exc pl plqy qy
nmr nmrs cosy hsqc hmqc hmbc noesy roesy tocsy dept apt dosy hoesy proton carbon fid topspin mnova mestrenova bruker bbfo pdata zg
ir ftir atr opus raman infrarot infrared jcamp
ms hrms lcms esi apci ei maldi massenspektrum masse mass massspec
ea elementaranalyse elemental analysis chn chns
cv cvs dpv swv ca cp lsv gamry zyklovoltammetrie voltammetrie voltammetry voltammogramm voltammogram cyclovoltammetry electrochemistry
elektrochemie echem elektrolyse electrolysis charge discharge laden entladen cell zelle hcell cycling zyklen zyklus cycle cycles
sec spektroelektrochemie spectroelectrochemistry sweep
epr esr xepr xband qband simulation sim
xray kristall crystal kristallstruktur structure struktur cif xrd pxrd scxrd checkcif
dft orca gaussian opt freq sp tddft td calc calculation rechnung rechnungen geometry geometrie optimierung optimization homo lumo spin
cube molden input output out inp xyz
hplc gc lc chromatogramm chromatogram chrom report bericht peaks tga dsc thermo thermal
foto photo bild image picture img cuvette kuevette kuvette scheme schema synthese synthesis reaktion reaction
messung messungen measurement measurements measure data daten rohdaten raw rawdata export exporte exports exported figures figure abbildungen
spektrum spektren spectrum spectra spec spektrensatz kurve curve plot plots neu new alt old final kopie copy test tests versuch versuche ansatz
charge batch run lauf scan scans nr no nummer file files datei dateien serie series reihe verduennung verduennungsreihe dilution blank
baseline basislinie background untergrund referenz reference ref probe proben sample samples verbindung verbindungen compound compounds substanz
substanzen temp misc sonstiges sonstige other others andere weitere verschiedenes unsortiert ordner unterordner folder subfolder desktop downloads download
konz conc concentration konzentration
thf dcm mecn acn dmf dmso toluene toluol benzol benzene hexan hexane pentan pentane methanol meoh etoh ethanol ether et2o aceton acetone chloroform
cdcl3 cd2cl2 cd3cn c6d6 thfd8 dmsod6 tbapf6 tbabf4 ferrocen ferrocene fc wasser water h2o d2o
januar februar maerz april mai juni juli august september oktober november dezember january february march may june july october december
jan feb mar apr jun jul aug sep sept okt oct nov dez dec mo di mi do fr sa so
und and mit with in of der die das the von fuer for vs at bei
whatsapp screenshot bildschirmfoto snapshot readme notizen notes literatur literature pdf word excel
ch2cl2 chcl3 b3lyp pbe pbe0 bp86 tpssh r2scan svp tzvp def2 d3 d4 zora cpcm smd casscf nevpt2 nbo nics epr
alte altes alter alten neue neues neuer neuen erste erster erstes zweite zweiter zweites dritte letzte first second third last gut gute good bad
schlecht nochmal wiederholung repeat again mal backup archiv archive
ueberblick overview uebersicht all alle si paper manuskript manuscript
""".split())
GENERIC -= {"ferrocen", "ferrocene", "fc", "do", "so"}       # kann die Verbindung selbst sein
# Oberbegriff, der erst mit dem nächsten Zeichen eine Verbindung nennt: „Probe 3“, „Verbindung A“
_LEAD = r"(?:verbindung|compound|cmpd|probe|sample|substanz|produkt|product|edukt|komplex|complex|ligand)"
_UNIT = (r"\d+(?:[.,]\d+)?[ _]?(?:mm|um|µm|μm|nm|pm|mol|mmol|umol|mv|mvs|mvps|mv-s|mv_s-1|v|ma|ua|k|c|°c|h|hr|min|sec|s|ms|us|ns|ps|mg|g|ug|ml|ul|"
         r"ppm|eq|aeq|equiv|hz|khz|mhz|ghz|cm|cm-1|m|x|w|mw|db|g|mt|scans?|d|days?|tage?|wt|%)(?![A-Za-zÄÖÜäöüß0-9])")
_DATE = r"(?:\d{4}[-_.]\d{1,2}[-_.]\d{1,2}|\d{1,2}[-_.]\d{1,2}[-_.]\d{2,4}|(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])|(?<!\d)2\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]))(?!\d)"
_NUC = r"\d{1,3}(?:H|D|B|C|N|O|F|P|Al|Si|Se|Sn|Pt|Te|Cd|Li|Rh|V)(?:\{1?H\})?(?![A-Za-z0-9])"
_TOKEN = re.compile(rf"(?P<date>{_DATE})|(?P<nuc>{_NUC})|(?P<unit>(?i:{_UNIT}))"
                    rf"|(?P<lead>(?i:{_LEAD})[-_ ]?(?:\d+[a-z]?|[A-Za-z])(?![A-Za-zÄÖÜäöüß0-9]))"
                    r"|(?P<code>(?:[A-Za-zÄÖÜäöüß]{1,6}-?|[A-Z][A-Za-z]{0,2}[_ ])\d+(?:-\d+)*(?:[a-z](?![A-Za-z]))?'*)(?![A-Za-z0-9])"
                    r"|(?P<num>\d+[a-z]?'*(?![A-Za-z0-9]))|(?P<word>[^\W\d_]+)(?![^\W_])|(?P<mix>[^\W_]+)")


class Token(NamedTuple):
    text: str
    start: int
    end: int
    kind: str                       # code | num | word | mix | junk (Datum, Kern, Einheit, Messart …)
    key: str


def plain(s) -> str:
    """Zum Vergleichen: klein, Umlaute ausgeschrieben, ohne Trenner zwischen Buchstaben und Zahlen; „1-12“ bleibt „1-12“."""
    s = s.casefold().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"(?<=[^\W\d_])[-_ ]+(?=\d)|(?<=\d)[-_ ]+(?=[^\W\d_])|[_ ]+", "", s)


def tokens(name) -> list[Token]:
    out, i = [], 0
    for m in _TOKEN.finditer(name):
        if m.start() < i:
            continue
        kind, text = m.lastgroup, m.group()
        if kind == "code":
            lead = re.match(r"[^\W\d_]+", text)[0]
            if plain(text) in GENERIC or re.fullmatch(r"C0\d", text):       # „H2O“, „NEVPT2“; Kanal eines Potentiostaten
                kind = "junk"
            elif plain(lead) in GENERIC and not re.fullmatch(r"[A-Z]{1,2}", lead):       # „Messung 3“, „CV2“; „S3“, „CA1“ sind Kürzel
                kind = "junk"
            elif plain(lead) in GENERIC and len(lead) == 2:
                kind = "junk"
        elif kind in ("date", "nuc", "unit"):
            kind = "junk"
        elif kind == "lead":
            kind = "code"
        elif kind in ("word", "mix"):
            if plain(text) in GENERIC or kind == "word" and len(text) == 1 and not text.isupper():
                kind = "junk"
        elif kind == "num" and not text.isdigit():           # „3a“
            kind = "code"
        out.append(Token(text, m.start(), m.end(), kind, plain(text)))
        i = m.end()
    return out


class Name(NamedTuple):
    label: str                      # wie geschrieben
    key: tuple                      # zum Vergleichen
    code: bool                      # Kürzel mit Zahl („AB-12“, „3a“, „Probe 3“) statt Wort


def runs(name) -> list[Name]:
    """Mögliche Verbindungsnamen in einem Datei- oder Ordnernamen, der wahrscheinlichste zuerst: das erste Kürzel, sonst die
    erste Folge von Wörtern, die nichts anderes bedeuten, und deren Anfänge (längste zuerst)."""
    ts = tokens(name)
    for k, t in enumerate(ts):
        if t.kind == "code":
            return [Name(t.text, (t.key,), True)]
    k = next((k for k, t in enumerate(ts) if t.kind in ("word", "mix")), None)
    if k is None:
        return []
    j = k
    while j < len(ts) and ts[j].kind != "junk":
        j += 1
    out = []
    for e in range(j, k, -1):
        part = ts[k:e]
        if sum(len(t.text) for t in part if t.kind != "num") >= 3:
            out.append(Name(name[part[0].start:part[-1].end], tuple(t.key for t in part), False))
    return out


def folder_name(name) -> Name | None:
    """Verbindungsname eines Ordners: ganz, wenn nichts anderes darin steht, sonst der Teil, der die Verbindung nennt."""
    rs = runs(name)
    if not rs:
        return None
    if not any(t.kind == "junk" for t in tokens(name)):
        return Name(name.strip(), rs[0].key, rs[0].code)
    return rs[0]


def contains(name, key) -> bool:
    """Steht dieser Name (Schlüssel aus `Name`) als ganze Folge im Text? „AB-1“ steht nicht in „AB-12“ und nicht in „AB-1-2“."""
    ks = [t.key for t in tokens(name)]
    return any(tuple(ks[i:i + len(key)]) == tuple(key) for i in range(len(ks) - len(key) + 1))


def by_names(stems) -> dict:
    """Dateinamen ohne Endung -> {Index: Name}, nur wo der Name trägt: ein Kürzel, das mehrmals vorkommt oder zu einer Reihe
    gleich gebauter gehört („AB-11“, „AB-12“), oder ein Wortanfang, den mindestens zwei Dateien teilen."""
    cand = {i: runs(s) for i, s in enumerate(stems)}
    codes = Counter(c[0].key for c in cand.values() if c and c[0].code)
    family = Counter(re.sub(r"\d+", "#", k[0]) for k in codes)
    words = Counter(n.key for c in cand.values() for n in c if not n.code)
    out = {}
    for i, c in cand.items():
        if c and c[0].code:
            if codes[c[0].key] > 1 or family[re.sub(r"\d+", "#", c[0].key[0])] > 1:
                out[i] = c[0]
        else:
            n = next((n for n in c if words[n.key] > 1), None)
            if n is not None:
                out[i] = n
    return out
