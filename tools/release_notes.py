"""Release Notes aus CHANGELOG.md und CHANGELOG.de.md erzeugen (für den Release-Job in build.yml).

    python tools/release_notes.py 1.16.0 > notes.md

Nimmt den Abschnitt „## <Version> – …“ aus CHANGELOG.md (bis zum nächsten „## “), danach die Download-Tabelle. Nur Englisch
(Nutzerwunsch 2026-12-23), das deutsche Changelog ist verlinkt. Hat der Abschnitt „### Highlights“, stehen im Release nur
Einleitung und Highlights. Fehlt die Version in einem der beiden Changelogs, bricht das Skript mit Fehler ab – so erscheint
kein Release ohne Beschreibung.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

APP = "Elucida"
REPO = "robinesken97/elucida"
HERE = Path(__file__).resolve().parent.parent           # Repo-Wurzel (Changelogs)


def section(text: str, version: str) -> str | None:
    """Inhalt unter „## <version> …“ ohne die Überschrift; None, wenn es den Abschnitt nicht gibt."""
    m = re.search(rf"^## {re.escape(version)}\b.*$", text, re.M)
    if not m:
        return None
    rest = text[m.end():]
    nxt = re.search(r"^## ", rest, re.M)
    return (rest[:nxt.start()] if nxt else rest).strip()


def unwrap(text: str) -> str:
    """Feste Zeilenumbrüche der Changelogs zusammenfügen: GitHub zeigt in Release Notes jeden Umbruch an."""
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        cont = out and out[-1].strip() and s and not s.startswith(("-", "#", "|", "*")) \
            and not out[-1].lstrip().startswith(("#", "|"))
        if cont:
            out[-1] = out[-1].rstrip() + " " + s
        else:
            out.append(ln.rstrip())
    return "\n".join(out)


def short(text: str) -> str:
    """Einleitung und Highlights; ohne „### Highlights“ der ganze Abschnitt."""
    m = re.search(r"^### Highlights\s*$", text, re.M)
    if not m:
        return text
    nxt = re.search(r"^### ", text[m.end():], re.M)
    return (text[:m.end() + nxt.start()] if nxt else text).strip()


def download_table(app: str = APP) -> str:
    rows = [("Windows", "windows-x64.zip"), ("macOS Apple Silicon (M1+)", "macos-arm64.zip"),
            ("macOS Intel (macOS 14+)", "macos-x64.zip"), ("Linux (AppImage)", "linux-x64.AppImage"),
            ("Linux (folder)", "linux-x64.tar.gz")]
    lines = ["## Download", "", "| System | File |", "|---|---|"]
    lines += [f"| {s} | `{app}-{f}` |" for s, f in rows]
    lines += ["", "The app is not code-signed; see the README for the first launch. Linux AppImage: `chmod +x`, then start."]
    return "\n".join(lines)


def notes(version: str, en: str, de: str) -> str:
    missing = [n for n, t in (("CHANGELOG.md", en), ("CHANGELOG.de.md", de)) if not section(t, version)]
    if missing:
        raise ValueError(f"Version {version} fehlt in {', '.join(missing)}")
    url = f"https://github.com/{REPO}/blob/v{version}/"
    links = f"All changes in detail: [CHANGELOG.md]({url}CHANGELOG.md) ([Deutsch]({url}CHANGELOG.de.md))"
    return f"{short(unwrap(section(en, version)))}\n\n{links}\n\n{download_table()}\n"


def main(argv):
    version = argv[1].lstrip("v")
    en = (HERE / "CHANGELOG.md").read_text(encoding="utf-8")
    de = (HERE / "CHANGELOG.de.md").read_text(encoding="utf-8")
    sys.stdout.write(notes(version, en, de))


if __name__ == "__main__":
    try:
        main(sys.argv)
    except (IndexError, ValueError) as e:
        sys.exit(f"release_notes.py: {e}")
