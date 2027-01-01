"""Verbindungsname in Datei- und Ordnernamen: Zerlegen in Wörter, Kürzel („AB-12“, „3a“), Zahlen; was nur Messart, Datum,
Gerät, Lösungsmittel oder Einheit nennt, zählt nicht. Kein Qt, keine Dateien: reine Textregeln für `folder_import`."""
from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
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
fig figs abb tab tabelle table seite page teil part rev ver version av avance avneo neo avii aviii drx dpx dscn pict img vid wa sn crude roh rein pure
chi pgstat vsp vmp biologic autolab jasco agilent shimadzu perkin lambda specord nicolet tensor vertex emx elexsys emxnano miniscope fls fluoromax qtof ltq orbitrap apex ccdc
ueberblick overview uebersicht all alle si paper manuskript manuscript
""".split())
GENERIC -= {"ferrocen", "ferrocene", "fc", "do", "so"}       # kann die Verbindung selbst sein
# Oberbegriff, der erst mit dem nächsten Zeichen eine Verbindung nennt: „Probe 3“, „Verbindung A“
_LEAD = r"(?:verbindung|compound|cmpd|probe|sample|substanz|produkt|product|edukt|komplex|complex|ligand)"
_UNIT = (r"\d+(?:[.,]\d+)?[ _]?(?:mm|um|µm|μm|nm|pm|mol|mmol|umol|mv|mvs|mvps|mv-s|mv_s-1|v|ma|ua|k|c|°c|h|hr|min|sec|s|ms|us|ns|ps|mg|g|ug|ml|ul|"
         r"ppm|eq|aeq|equiv|hz|khz|mhz|ghz|cm|cm-1|m|x|w|mw|db|g|mt|scans?|d|days?|tage?|wt|%)(?![A-Za-zÄÖÜäöüß0-9])")
_DATE = r"(?:\d{4}[-_.]\d{1,2}[-_.]\d{1,2}|\d{1,2}[-_.]\d{1,2}[-_.]\d{2,4}|(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])|(?<!\d)2\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]))(?!\d)"
_NUC = (r"(?:[123]H|2D|[67]Li|1[01]B|13C|1[45]N|17O|19F|23Na|27Al|29Si|31P|51V|59Co|77Se|103Rh|11[13]Cd|11[79]Sn|12[35]Te|183W|195Pt|199Hg|207Pb)"
        r"(?:\{1?H\})?(?![A-Za-z0-9])")
_TOKEN = re.compile(rf"(?P<date>{_DATE})|(?P<nuc>{_NUC})|(?P<unit>(?i:{_UNIT}))"
                    rf"|(?P<lead>(?i:{_LEAD})[-_ ]?(?:\d+[a-z]?|[A-Za-z])(?![A-Za-zÄÖÜäöüß0-9]))"
                    r"|(?P<num>\d+[a-z]?'*(?![A-Za-z0-9]))|(?P<word>[^\W\d_]+)(?![^\W_])|(?P<mix>[^\W_]+)")


# Laborbuchnummer: Initialen, Buch (arabisch oder römisch), Seite, Ansatz oder Fraktion; oder mehrteilig wie „EXP-26-AB1234“
_ROMAN = r"(?=[IVXL])(?:XL|L?X{0,3})(?:IX|IV|V?I{0,3})"
_LET = r"[A-Za-zÄÖÜäöüß]"
_END = r"(?![A-Za-zÄÖÜäöüß0-9])"
_BOOK = re.compile(rf"(?P<a>[A-Z][A-Za-z]{{1,4}}|[a-z]{{2,4}})(?P<sep>[-_. ])(?P<b>(?i:{_ROMAN}))[-_. ]?(?P<c>\d{{1,4}}[A-Za-z]?){_END}")
_PAGE = re.compile(rf"(?P<a>[A-Z][A-Za-z]{{1,4}}|[a-z]{{2,4}})(?P<sep>[-_. ]?)(?P<b>\d{{1,2}})[-_. ](?P<c>0\d{{1,3}}[A-Za-z]?){_END}")
_TWO = re.compile(rf"(?P<a>[A-Z]{{1,5}})-(?P<b>[A-Z]{{1,5}})-?(?P<c>\d+[A-Za-z]?){_END}")
_ONE = re.compile(rf"(?P<a>{_LET}{{1,6}})(?P<sep>[-_. ]?)(?P<c>\d+[A-Za-z]?'*){_END}")
_TYPO = re.compile(rf"(?P<a>[A-Z]{{2,5}})(?P<sep>[-_. ])(?P<c>(?=(?:\D?\d){{2}})[\dOolI]{{3,5}}){_END}")      # „AB-1O3“: O statt 0
_YEAR = re.compile(r"(?:20)?[12]\d-(?=[A-Za-z])")
_MORE = re.compile(rf"-(?P<s>\d+[A-Za-z]?|{_LET}{{1,4}}\d+[A-Za-z]?|[ABDEGI-MO-Za-z]){_END}")      # „-H“, „-C“, „-F“, „-P“, „-N“ sind Kerne
_PORTION = re.compile(rf"[-_ ](?P<s>(?i:(?:F|Fr|Frac|Fraktion|Fraction|Charge|Batch|Ansatz)[-_ .]?\d+)){_END}")
_METHOD = re.compile(r"(?<![A-Za-z])(?i:uv|uvvis|vis|ir|cv|hrms|ms|ea|epr|hplc|gc|sec|cif|dft|raman|fluo|tga|dsc|cd)(?![A-Za-z])")


class Token(NamedTuple):
    text: str
    start: int
    end: int
    kind: str                       # code | num | word | mix | junk (Datum, Kern, Einheit, Messart …)
    key: str
    strong: bool = False            # Laborbuchnummer: trägt auch, wenn sie nur einmal vorkommt


def plain(s) -> str:
    """Zum Vergleichen: klein, Umlaute ausgeschrieben, ohne Trenner zwischen Buchstaben und Zahlen; „1-12“ bleibt „1-12“."""
    s = s.casefold().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"(?<=[^\W\d_])[-_ ]+(?=\d)|(?<=\d)[-_ ]+(?=[^\W\d_])|[_ ]+", "", s)


def _junk(seg) -> bool:
    lead = re.match(rf"{_LET}*", seg)[0]
    return bool(plain(seg) in GENERIC or lead and plain(lead) in GENERIC or re.fullmatch(_NUC, seg) or re.fullmatch(r"C0\d", seg)
                or re.fullmatch(f"(?i:{_UNIT})", seg) or re.fullmatch(_DATE, seg))


_ELEMENTS = set("ag al au ba be bi br ca cd ce cl co cr cs cu eu fe ga gd ge hg in ir la li lu mg mn mo na nb nd ni os pb pd pr pt rb re rh ru "
                "sb sc se si sm sn sr ta tb te ti tl tm yb zn zr".split())


def _initials(m) -> bool:
    """Steht vor der Buchnummer ein Kürzel? „Part II 3“, „Phase I 12“ und „Cu II 120“ sind keine Seiten; was auch eine Messart
    nennt („MS-II-045“), nur mit Bindestrichen und aufgefüllter Seite."""
    a, c = m["a"], m["c"]
    if re.fullmatch(f"(?i:{_UNIT})", c):                      # „EPR X 298K“
        return False
    if plain(a) in GENERIC:
        return a.isupper() and m["sep"] == "-" and c.startswith("0")
    return a.isupper() or a.islower() or len(a) <= 3 and a.lower() not in _ELEMENTS


def _code(name, i) -> Token | None:
    """Kürzel ab Stelle i, mit allen Teilen: „AB-II-045“, „EXP-26-AB1234“, „AB-123-F2“, „abc_123“, „AB-123A“. Was dahinter nur
    Messart, Kern, Einheit oder Datum nennt, gehört nicht dazu."""
    at = i
    year = _YEAR.match(name, i)
    if year:
        i = year.end()
    for form, rx in enumerate((_BOOK, _PAGE, _TWO, _ONE, _TYPO)):
        m = rx.match(name, i)
        if m is None or form == 0 and not _initials(m) or form in (1, 4) and plain(m["a"]) in GENERIC or form == 2 and (plain(m["a"]) in GENERIC or plain(m["b"]) in GENERIC):
            continue
        break
    else:
        return None
    a, c, parts = m["a"], m["c"], [m["a"]]
    digits = len(re.sub(r"\D", "", c))
    if form == 4:
        parts, strong = [a + c], True
    elif form == 3:
        lead, sep = plain(a), m["sep"]
        if re.fullmatch(_ROMAN, a) and re.search(r"[A-Za-zäöüß][-_. ]$", name[:i]):      # „Scan II 045“: „II“ ist keine Person
            return Token(m[0], at, m.end(), "junk", plain(m[0]))
        if sep in ("_", " ", ".") and not (re.fullmatch(r"[A-Z][A-Za-z]{0,2}", a) or 2 <= len(a) <= 5 and digits >= 2):
            return None
        if re.fullmatch(_NUC, c) and sep and not _METHOD.search(name[m.end():]):       # „Name-13C“ ist ein Kern, „ABC-11B_IR“ nicht
            return None
        if c[-1:].isalpha() and sep in ("_", " ", ".") and re.fullmatch(f"(?i:{_UNIT})", c):
            return None
        if plain(a + c) in GENERIC or re.fullmatch(r"C0\d", a + c):                     # „H2O“, „NEVPT2“; Kanal eines Potentiostaten
            return Token(m[0], at, m.end(), "junk", plain(m[0]))
        if lead in GENERIC and not (a.isupper() and lead in ("mo", "di", "mi", "do", "fr", "sa", "so")) and (not re.fullmatch(r"[A-Z]{1,2}", a) or len(a) == 2):      # „Messung 3“, „CV2“; „S3“ ist ein Kürzel
            return Token(m[0], at, m.end(), "junk", plain(m[0]))
        parts, strong = [a + c], len(a) >= 2 and digits >= 3 or sep == "-" and digits == 2 and len(a) <= 4 and bool(re.fullmatch(r"[A-Z]{2,4}", a))
    elif form == 2:
        parts, strong = [a, m["b"] + c], True
    elif form == 1:
        parts, strong = [a + m["b"], c], True
    else:
        parts, strong = [a, m["b"], c], True
    end = m.end()
    while True:
        n = _PORTION.match(name, end)
        if n is None:
            n = _MORE.match(name, end)
            if n is None or _junk(n["s"]):
                break
        parts.append(n["s"])
        end = n.end()
        strong = strong or bool(re.search(r"\d", n["s"])) and len(a) >= 2
    if year:
        if not strong:
            return None
        parts.insert(0, year[0][:-1])
    return Token(name[at:end], at, end, "code", "-".join(plain(re.sub(r"[-_ .]", "", x)) for x in parts), strong)


@lru_cache(20_000)                                            # dieselben Namen werden gegen jede Verbindung geprüft
def tokens(name) -> tuple[Token, ...]:
    out, i = [], 0
    while i < len(name):
        if not name[i].isalnum():
            i += 1
            continue
        m = _TOKEN.match(name, i)
        kind, text = (m.lastgroup, m.group()) if m else ("mix", name[i])
        code = _code(name, i) if kind not in ("date", "unit", "nuc") or _YEAR.match(name, i) else None
        if code is not None and kind != "lead":
            out.append(code)
            i = code.end
            continue
        if kind in ("date", "nuc", "unit"):
            kind = "junk"
        elif kind == "lead":
            kind = "code"
        elif kind in ("word", "mix"):
            if plain(text) in GENERIC or kind == "word" and len(text) == 1 and not text.isupper():
                kind = "junk"
        elif kind == "num" and not text.isdigit():            # „3a“
            kind = "code"
        out.append(Token(text, i, i + len(text), kind, plain(text)))
        i += len(text)
    if out and out[0].kind == "junk" and re.fullmatch(r"\d{1,2}[cdgk]", out[0].text) and not any(t.kind == "code" for t in out):
        out[0] = out[0]._replace(kind="code")                 # „3c_IR“: Verbindung 3c, keine 3 °C
    return tuple(out)


class Name(NamedTuple):
    label: str                      # wie geschrieben
    key: tuple                      # zum Vergleichen
    code: bool                      # Kürzel mit Zahl („AB-12“, „3a“, „Probe 3“) statt Wort
    strong: bool = False            # Laborbuchnummer
    rest: str = ""                  # steht im Namen noch dahinter und könnte eine andere Probe meinen („a“, „X2“)


def runs(name) -> list[Name]:
    """Mögliche Verbindungsnamen in einem Datei- oder Ordnernamen, der wahrscheinlichste zuerst: das erste Kürzel, sonst die
    erste Folge von Wörtern, die nichts anderes bedeuten, und deren Anfänge (längste zuerst)."""
    ts = tokens(name)
    for k, t in enumerate(ts):
        if t.kind == "code":
            rest = next((x for x in ts[k + 1:] if x.kind in ("code", "num") or x.kind == "word" and len(x.text) == 1), None)
            lone = re.match(r"[-_ ]([A-Za-z])(?![A-Za-z0-9])", name[t.end:])
            if lone and re.match(r"[-_ ]?[Bb]and", name[t.end + 2:]):        # „X-Band“
                lone, rest = None, None
            return [Name(t.text, (t.key,), True, t.strong, lone[1] if lone else rest.text if rest else "")]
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
            rest = next((x.text for x in ts[e:] if x.kind in ("code", "num") or x.kind == "word" and len(x.text) == 1), "")
            out.append(Name(name[part[0].start:part[-1].end], tuple(t.key for t in part), False, rest=rest))
    return out


def folder_name(name) -> Name | None:
    """Verbindungsname eines Ordners: ganz, wenn nichts anderes darin steht, sonst der Teil, der die Verbindung nennt."""
    rs = runs(name)
    if not rs:
        return None
    if not any(t.kind == "junk" for t in tokens(name)):
        return rs[0]._replace(label=name.strip())
    return rs[0]


def contains(name, key) -> bool:
    """Steht dieser Name (Schlüssel aus `Name`) als ganze Folge im Text? „AB-1“ steht nicht in „AB-12“ und nicht in „AB-1-2“."""
    ks = [t.key for t in tokens(name)]
    return any(tuple(ks[i:i + len(key)]) == tuple(key) for i in range(len(ks) - len(key) + 1))


def key_of(name) -> tuple | None:
    """Schlüssel eines Verbindungsnamens oder einer gemerkten Nummer; auch eine reine Zahl ab vier Stellen."""
    n = folder_name(name)
    if n is not None:
        return n.key
    return (name.strip(),) if re.fullmatch(r"\d{4,6}", name.strip()) else None


def notebook(name) -> bool:
    """Könnte eine Laborbuchnummer sein und bleibt deshalb bei der Verbindung: „AB-12“ ja, „3a“, „K1“ oder „Probe 3“ nein."""
    n = next(iter(runs(name)), None)
    return n.code and (n.strong or bool(re.match(rf"{_LET}{{2,}}[-_ ]?\d", n.label)) and not re.match(rf"(?i:{_LEAD})", n.label)) \
        if n else bool(re.fullmatch(r"\d{4,6}", name.strip()))


def page_number(name) -> str:
    """Reine Zahl am Anfang, die eine Laborbuchseite sein kann: vier bis sechs Stellen, kein Jahr, kein Tag mit Monat, keine
    Laserwellenlänge, keine laufende Nummer mit führenden Nullen; sonst ""."""
    t = next((t for t in tokens(name) if re.search(r"\w", t.text)), None)
    if t is None or t.kind != "num" or not re.fullmatch(r"[1-9]\d{3,5}", t.text) or t.text in ("1064", "1000"):
        return ""
    n = t.text
    day = lambda d, m: 1 <= int(d) <= 31 and 1 <= int(m) <= 12  # noqa: E731
    if len(n) == 4 and (1900 <= int(n) < 2100 or day(n[:2], n[2:]) or day(n[2:], n[:2])):
        return ""
    if len(n) == 6 and (day(n[4:], n[2:4]) or day(n[:2], n[2:4]) or day(n[2:4], n[:2])):
        return ""
    return n


def by_names(stems) -> dict:
    """Dateinamen ohne Endung -> {Index: Name}, nur wo der Name trägt: eine Laborbuchnummer, ein Kürzel, das mehrmals vorkommt
    oder zu einer Reihe gleich gebauter gehört („K1“, „K2“), oder ein Wortanfang, den mindestens zwei Dateien teilen."""
    cand = {i: runs(s) for i, s in enumerate(stems)}
    codes = Counter(c[0].key for c in cand.values() if c and c[0].code)
    kin = lambda k: re.sub(r"^#[a-z]$", "#a", re.sub(r"\d+", "#", k[0]))  # noqa: E731
    family = Counter(kin(k) for k in codes)
    words = Counter(n.key for c in cand.values() for n in c if not n.code)
    people = {m[0] for k in codes if (m := re.match(r"[a-z]{2,5}(?=\d|-)", k[0]))}      # „ABC-11B“ neben „ABC-12“: „ABC“ ist die Person
    out = {}
    for i, c in cand.items():
        c = [n for n in c if n.code or len(n.key) > 1 or n.key[0] not in people or not n.label.isupper()]
        if c and c[0].code:
            if c[0].strong or codes[c[0].key] > 1 or family[kin(c[0].key)] > 1:
                out[i] = c[0]
        else:
            n = next((n for n in c if words[n.key] > 1), None)
            if n is not None:
                out[i] = n
    return out
