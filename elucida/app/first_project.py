"""elucida/app/first_project.py - „Neue Verbindung“ ohne vorhandenes Projekt und „Neues Projekt …“: Name und Speicherort in einem
Fenster statt einer leeren Liste und einer Ordnerauswahl, in der man den Ordner erst selbst anlegen müsste."""
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from elucida.app import style as STYLE
from elucida.app.folder_page import brk
from elucida.app.i18n import T
from elucida.core import uvvis as core


class FirstProject(QDialog):
    """compound: auch nach dem Namen der Verbindung fragen. Nach `exec()`: `folder`, `title`, `compound`."""

    def __init__(self, main, compound=True):
        super().__init__(main)
        from elucida.app import main_window as MW, publication as PUB
        PRJ = MW.PRJ
        self.main, self._prj, self._pub, self.picked = main, PRJ, PUB, None
        self.setWindowTitle(T("fp_title" if compound else "fp_title_pub"))
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 18)
        v.setSpacing(14)
        v.addWidget(QLabel(T("fp_lead"), wordWrap=True))
        f = QFormLayout()
        f.setHorizontalSpacing(16)
        f.setVerticalSpacing(10)
        self.ed_project = QLineEdit(placeholderText=T("fp_project_ph"), accessibleName=T("fp_project"))
        self.ed_compound = QLineEdit(placeholderText=T("fp_compound_ph"), accessibleName=T("fp_compound"))
        docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())
        last = main.settings.value("last_project_dir", "")
        last = Path(last) if last and Path(last).is_dir() else None
        if last is not None and (PRJ.is_project(last) is not None or PUB.is_publication(last) is not None):
            last = last.parent                               # Ordner eines Projekts: das neue kommt daneben
        self.where = last or Path(docs)
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        self.lbl_where = QLabel(wordWrap=True)
        b = QPushButton(T("fp_change"))
        b.clicked.connect(self.pick_where)
        h.addWidget(self.lbl_where, 1)
        h.addWidget(b)
        f.addRow(T("fp_project"), self.ed_project)
        if compound:
            f.addRow(T("fp_compound"), self.ed_compound)
        f.addRow(T("fp_where"), row)
        v.addLayout(f)
        self.lbl_state = QLabel(wordWrap=True)
        self.lbl_state.setMinimumHeight(self.fontMetrics().lineSpacing() * 2 + 4)
        self.lbl_state.setStyleSheet(STYLE.HINT_CSS)
        v.addWidget(self.lbl_state)
        bb = QDialogButtonBox()
        self.btn_ok = bb.addButton(T("fp_create"), QDialogButtonBox.AcceptRole)
        self.btn_ok.setDefault(True)
        bb.addButton(T("cancel"), QDialogButtonBox.RejectRole)
        use = bb.addButton(T("fp_existing"), QDialogButtonBox.ActionRole)
        use.setAutoDefault(False)
        b.setAutoDefault(False)
        use.clicked.connect(self.pick_existing)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.ask_compound = compound
        for e in (self.ed_project, self.ed_compound):
            e.textChanged.connect(self.sync)
        self.ed_project.textEdited.connect(lambda _t: setattr(self, "picked", None))
        self.sync()
        self.ed_project.setFocus()

    @property
    def title(self):
        return self.ed_project.text().strip()

    @property
    def compound(self):
        return self.ed_compound.text().strip()

    @property
    def folder(self):
        """Ordner des Projekts oder None, solange der Name fehlt."""
        return self.picked or (self.where / core.safe_name(self.title) if self.title else None)

    def pick_where(self):
        d = QFileDialog.getExistingDirectory(self, T("fp_where"), str(self.where))
        if d:
            self.where, self.picked = Path(d), None
            self.sync()

    def pick_existing(self):
        """Vorhandener Ordner: Name und Ort kommen aus ihm."""
        d = QFileDialog.getExistingDirectory(self, T("fp_existing"), str(self.where))
        if d:
            self.where = Path(d).parent
            self.ed_project.setText(Path(d).name)
            self.picked = Path(d)
            self.sync()

    def sync(self):
        p = self.folder
        self.lbl_where.setText(brk(str(self.where)))
        bad = p is not None and bool(self._prj.is_project(p))
        if p is None:
            text = ""
        elif bad:
            text = T("fp_is_compound")
        elif self._pub.is_publication(p) is not None:
            text = T("fp_is_project")
        elif p.is_dir():
            text = T("fp_exists")
        else:
            text = T("fp_makes", p=str(p / core.safe_name(self.compound) if self.ask_compound and self.compound else p))
        self.lbl_state.setText(brk(text))
        self.btn_ok.setEnabled(p is not None and not bad and (not self.ask_compound or bool(self.compound)))

    def create(self):
        """Ordner anlegen und zum Projekt machen (ein vorhandenes bleibt, wie es ist). -> Ordner; OSError/ValueError."""
        p = self.folder
        if self._pub.is_publication(p) is None:
            p.mkdir(parents=True, exist_ok=True)
            self._pub.create(p, self.title)
        return p
