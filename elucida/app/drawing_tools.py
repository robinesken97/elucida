"""Texte, Farben und Schrift der eigenen Leisten im Strukturzeichner (frontend/reshiki/tools.js). Die Seite kennt weder
Sprache noch Design der App: sie bekommt beides vor ihrem ersten Skript als `window.elucidaUi`."""
from __future__ import annotations

import json

from PySide6.QtWidgets import QApplication

from elucida.app import i18n, style as STYLE

PREFIX = 'dt_'


def script():
    """JavaScript für den Seitenanfang (je Laden neu: Sprache und Design können gewechselt haben)."""
    text = {key[len(PREFIX):]: i18n.T(key) for key in i18n.TEXTS if key.startswith(PREFIX)}
    families = ', '.join(f'"{name}"' for name in QApplication.font().families())
    return 'window.elucidaUi = ' + json.dumps({'text': text, 'lang': i18n.get_lang(), 'colors': STYLE.colors(),
                                               'mode': STYLE._mode, 'font': families + ', system-ui, sans-serif'}, ensure_ascii=False) + ';'
