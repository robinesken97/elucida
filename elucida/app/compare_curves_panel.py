"""elucida/app/compare_curves_panel.py - neue Oberfläche von „Messkurven“: die y-Achse zeigt auch logarithmisch ihre wirklichen Werte."""
from elucida.app.compare_ui import ComparePanel


class CurvesPanel(ComparePanel):
    def shown_range(self, k):
        lo, hi, own = super().shown_range(k)
        if k == "y" and not own and (getattr(self.F, "cfg", None) or {}).get("y_log"):
            return 10.0 ** lo, 10.0 ** hi, own
        return lo, hi, own
