"""Laborbuchnummern, die einander verdächtig ähnlich sehen: am Gerät vertippt, mit und ohne Buchnummer, römisch und arabisch.
Nur Vorschläge, zusammengelegt wird erst auf Zusage des Nutzers. Kein Qt. Aufbau einer Nummer: Kürzel der Person, Laborbuch
(römisch, arabisch oder gar nicht), Experiment, danach Ansatz oder Fraktion."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import NamedTuple

ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50}
GLYPH = str.maketrans("oil", "011")
# Anzeichen mit Gewicht; die schwachen gelten nur mit Beleg (`support`)
SCORE = {"joined": 9, "zeros": 8, "glyph": 8, "roman": 7, "letter": 6, "book": 5, "swap": 3, "digit": 3}


class Number(NamedTuple):
    person: str
    book: int | None
    roman: bool
    exp: str
    rest: str                       # Ansatz, Fraktion: „a“, „-f2“

    @property
    def n(self):
        return int(self.exp)


class Hint(NamedTuple):
    to: list                        # eine Gruppe oder Verbindung; zwei, wenn beide gleich gut passen
    why: str                        # Schlüssel aus SCORE
    key: tuple                      # eigene Nummer
    keys: list                      # die ähnlichen Nummern, wie `to`


def roman(s) -> int:
    v = [ROMAN[c] for c in s]
    return sum(-a if a < b else a for a, b in zip(v, v[1:] + [0]))


def parse(key) -> Number | None:
    """Schlüssel aus `folder_names` -> Aufbau; None für andere Nummern (ELN) und Namen."""
    if len(key) != 1:
        return None
    k = key[0]
    m = re.fullmatch(r"([a-zäöüß]{2,5})-([ivxl]+)-(\d+)([a-z]?(?:-.+)?)", k)
    if m:
        return Number(m[1], roman(m[2]), True, m[3], m[4])
    m = re.fullmatch(r"([a-zäöüß]{2,5})(\d{1,2})-(\d{2,4})([a-z]?(?:-.+)?)", k)
    if m:
        return Number(m[1], int(m[2]), False, m[3], m[4])
    m = re.fullmatch(r"([a-zäöüß]{2,6})(\d{1,5})([a-z]?(?:-.+)?)", k)
    return Number(m[1], None, False, m[2], m[3]) if m else None


def splits(x: Number):
    """„abcii045“ ohne Trennzeichen: mögliche Kürzel mit Buch („abc“, 2)."""
    for i in range(2, len(x.person)):
        tail = x.person[i:]
        if x.book is None and re.fullmatch(r"(?:x[lv]|l?x{0,3})(?:ix|iv|v?i{0,3})", tail):
            yield Number(x.person[:i], roman(tail), True, x.exp, x.rest)


def one_edit(a, b) -> bool:
    """Ein Buchstabe anders, zu viel, zu wenig oder zwei benachbarte vertauscht."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        d = [i for i in range(len(a)) if a[i] != b[i]]
        return len(d) == 1 or len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]]
    a, b = sorted((a, b), key=len)
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def digits(exp):
    """Ziffernfolgen, aus denen `exp` durch einen Tippfehler entstanden sein kann: {Folge: Anzeichen}."""
    out = {}
    for i in range(len(exp) - 1):
        if exp[i] != exp[i + 1]:
            out[exp[:i] + exp[i + 1] + exp[i] + exp[i + 2:]] = "swap"
        else:
            out[exp[:i] + exp[i + 1:]] = "digit"              # doppelt getippt
    return {k: v for k, v in out.items() if k and k[0] != "0"}


def canon(keys) -> dict:
    """{„abcii045“: „abc-ii-045“}: ohne Trennzeichen geschrieben und in diesem Ordner eindeutig, also dieselbe Nummer. Gibt es
    „ABCI“ oder „ABCII“ auch als Person, bleibt es ein Vorschlag."""
    numbers = {k: p for k in keys if (p := parse(k))}
    by, people, out = defaultdict(list), Counter(p.person for p in numbers.values()), {}
    for k, p in numbers.items():
        by[p].append(k)
    for k, p in numbers.items():
        cuts = list(splits(p))
        hits = [x for c in cuts for x in by.get(c, ())]
        if len(hits) == 1 and people[p.person] == 1 and sum(c.person in people for c in cuts) == 1:
            out[k] = hits[0]
    return out


class _One:
    def __init__(self, x, keys, files, kinds, fixed):
        self.x, self.files, self.kinds, self.fixed = x, files, set(kinds), fixed
        self.numbers = {k: parse(k) for k in keys if len(k) == 1 and re.search(r"[a-z]{2}.*\d", k[0])}


def suggest(groups, known=(), asked=()) -> dict:
    """{id(Gruppe): Hint}, je Gruppe höchstens einer. groups: [(Gruppe, Schlüssel, Dateien, Messarten)], known: [(Verbindung,
    Schlüssel)] im Zielprojekt, asked: Paare {Schlüssel, Schlüssel}, die der Nutzer schon getrennt gelassen hat."""
    ones = [_One(g, keys, n, kinds, False) for g, keys, n, kinds in groups] + [_One(k, keys, 99, (), True) for k, keys in known]
    people, loose, books, size = Counter(), Counter(), Counter(), defaultdict(Counter)
    same, near, glyphs = defaultdict(list), defaultdict(list), defaultdict(list)
    flat = lambda k: re.sub(r"[-_.]", "", k[0])  # noqa: E731
    for o in ones:
        for k, p in o.numbers.items():
            glyphs[flat(k).translate(GLYPH)].append((o, k, p))
            if p is None:
                continue
            people[p.person] += 1
            loose[p.person] += p.book is None
            books[p.person, p.book] += 1
            size[p.person, p.book][len(p.exp)] += 1
            same[p.n, p.rest].append((o, k, p))
            near[p.person, p.book, p.rest].append((o, k, p))

    def found(o, k, p):
        """Womit `k` verwechselt sein kann: (Anzeichen, _One, Schlüssel)."""
        for q, kq, _p in glyphs[flat(k).translate(GLYPH)]:
            if flat(kq) != flat(k) and (p is None or p.book is None or books[p.person, p.book] == 1):
                yield "glyph", q, kq
        if p is None:
            return
        cuts = {(c.person, c.book) for c in splits(p)} if people[p.person] == 1 else ()
        for q, kq, x in same[p.n, p.rest]:
            if (x.person, x.book) in cuts and x.roman:
                yield "joined", q, kq
            elif x.person == p.person:
                if x.book == p.book and x.roman != p.roman:
                    yield "roman", q, kq
                elif x.book == p.book and x.exp != p.exp:
                    yield "zeros", q, kq
                elif p.book is None and x.book is not None and loose[p.person] == 1:     # sonst schreibt die Person immer ohne Buch
                    yield "book", q, kq
            elif x.book == p.book and x.exp == p.exp and people[p.person] == 1 and o.files <= q.files and one_edit(p.person, x.person):
                yield "letter", q, kq
        if p.rest or o.files != 1:
            return
        alone = size[p.person, p.book][len(p.exp)] == 1       # sonst hat keine Nummer der Person so viele Ziffern
        typed = digits(p.exp)
        row = {x.n for _q, _k, x in near[p.person, p.book, p.rest]}
        if {p.n - 1, p.n + 1} & row:                          # steht in der Reihe der Experimente: wohl ein eigenes
            return
        for q, kq, x in near[p.person, p.book, p.rest] if alone or "swap" in typed.values() else ():
            if q.files < 2 or o.kinds & q.kinds:              # Beleg: eine einzelne Datei, und dort fehlt genau diese Messung
                continue
            why = typed.get(x.exp) or ("digit" if len(x.exp) == len(p.exp) + 1 and any(x.exp[:i] + x.exp[i + 1:] == p.exp for i in range(len(x.exp))) else "")
            if why == "swap" or why and alone:
                yield why, q, kq

    out, pairs = {}, set()
    todo = [o for o in ones if not o.fixed]
    for o in sorted(reversed(todo), key=lambda o: o.files):    # die Nummer mit weniger Dateien ist eher die vertippte
        best = {}
        for k, p in o.numbers.items():
            for why, q, kq in found(o, k, p):
                if q is not o and frozenset((k, kq)) not in asked and frozenset((id(o), id(q))) not in pairs and \
                        SCORE[why] > SCORE.get(best.get(id(q), ("",))[0], 0):
                    best[id(q)] = (why, q, k, kq)
        top = max((SCORE[x[0]] for x in best.values()), default=0)
        first = [x for x in best.values() if SCORE[x[0]] == top]
        if not first or len(first) > 2:
            continue
        pairs |= {frozenset((id(o), id(x[1]))) for x in first}
        out[id(o.x)] = Hint([x[1].x for x in first], first[0][0], first[0][2], [x[3] for x in first])
    return out
