"""Auflösung beim Drehen: so hoch wie möglich, ohne dass die Bilder stocken. Reine Rechnung (kein Qt, keine Uhr), je
Zeichenfläche ein `Pace`; gefüttert mit der Rechenzeit jedes Bilds, nie mit dem Abstand der Mausereignisse."""
import math

LEVELS = (1.0, 0.87, 0.75, 0.65, 0.56, 0.48, 0.41, 0.35, 0.3, 0.25, 0.2)   # Seitenlänge; je Stufe rund ein Viertel weniger Pixel
SLOW = 0.040                                                     # s je Bild: darüber wird gesenkt …
TARGET = 0.033                                                   # … auf höchstens so viel (30 Bilder je Sekunde)
FAST = 0.026                                                     # gehoben erst, wenn auch die nächste Stufe darunter bliebe
DOWN, UP = 2, 8                                                  # so viele Bilder hintereinander, bevor sich etwas ändert
FLOOR = 0.012                                                    # so viel bleibt der Fläche mindestens, wenn alles andere schon zu lange braucht
GAIN = 0.75                                                      # gröber muss sich lohnen: mindestens ein Viertel schneller, sonst zurück


class Pace:
    """scale = Anteil der vollen Auflösung für das nächste Ziehbild."""

    def __init__(self):
        self.level, self.cost = 0, None                          # cost: s der Fläche bei voller Auflösung (zuletzt gemessen)
        self.floor = len(LEVELS) - 1                             # gröber als diese Stufe bringt nichts (gemessen)
        self._slow = self._fast = 0
        self._was = None                                         # (Stufe davor, ihre Rechenzeit): Probe nach dem Senken

    @property
    def scale(self):
        return LEVELS[self.level]

    def begin(self, guess=None):
        """Neues Ziehen: volle Auflösung, außer das letzte Bild derselben Fläche war dafür nachweislich zu langsam.
        guess: Schätzung der Rechenzeit bei voller Auflösung (z. B. aus dem Ruhebild), solange noch nichts gemessen ist."""
        self._slow = self._fast = 0
        self._was = None
        c = self.cost if self.cost is not None else guess
        self.level = 0 if c is None else min(self.floor, self._fit(c, 0.0))

    def forget(self):
        """Andere Größe, anderes Orbital, anderer Rechenweg: frühere Messungen gelten nicht mehr."""
        self.cost, self.floor = None, len(LEVELS) - 1

    def _fit(self, cost, rest):
        room = max(FLOOR, TARGET - rest)
        want = min(1.0, math.sqrt(room / max(cost, 1e-9)))
        return next((i for i, s in enumerate(LEVELS) if s <= want + 1e-9), len(LEVELS) - 1)

    def add(self, total, part):
        """Ein Ziehbild: Rechenzeit gesamt und davon der Teil, der von der Auflösung abhängt (s). -> True, wenn sich die
        Stufe ändert. Ein einzelner Ausreißer zählt nicht; bringt eine gröbere Stufe kaum Zeit, gilt wieder die feinere."""
        cost = part / self.scale ** 2
        self.cost = cost if self.cost is None else 0.5 * self.cost + 0.5 * cost
        rest = max(0.0, total - part)
        old = self.level
        if total > SLOW:
            self._slow, self._fast = self._slow + 1, 0
            if self._slow >= DOWN:
                self._slow = 0
                if self._was is not None and total > GAIN * self._was[1]:
                    self.level = self.floor = self._was[0]       # hat nichts gebracht
                    self.cost = min(self.cost, part / LEVELS[self.level] ** 2)
                    self._was = None
                elif self.level < self.floor and part > FLOOR:
                    self._was = (self.level, total)
                    self.level = min(max(self.level + 1, self._fit(self.cost, rest)), self.floor)
        else:
            self._slow, self._was = 0, None
            up = LEVELS[max(0, self.level - 1)]
            if self.level and rest + self.cost * up ** 2 < FAST:
                self._fast += 1
                if self._fast >= UP:
                    self.level, self._fast = self.level - 1, 0
            else:
                self._fast = 0
        return self.level != old