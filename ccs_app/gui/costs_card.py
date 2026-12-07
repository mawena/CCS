"""Carte « Coûts par jour » de l'onglet Analyse (phase 77.2) : abonnement (équivalent API) et
API réelle séparés, filtre par projet. L'appli tourne en local : l'agrégation
`costs.by_project_day` est appelée directement, dans un fil (comme le reste de l'onglet)."""

from gi.repository import Gtk

from .. import core, costs
from .charts import API_RGB, SESSION_RGB, CostBars
from .common import caption, card_box, in_thread
from .costs_data import ALL, SIDES, daily_series, dollars, project_choices, totals


def _swatch(rgb):
    area = Gtk.DrawingArea(content_width=10, content_height=10, valign=Gtk.Align.CENTER)

    def draw(_a, cr, w, h):
        cr.set_source_rgb(*rgb)
        cr.rectangle(0, 0, w, h)
        cr.fill()
    area.set_draw_func(draw)
    return area


class CostsCard(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.report = None
        self.project = ALL
        self.choices = []
        self.loading = 0            # numéro du dernier chargement (une réponse périmée est ignorée)
        card = card_box(8)
        head = Gtk.Box(spacing=8)
        head.append(Gtk.Label(label="Coûts par jour", xalign=0, hexpand=True, css_classes=["heading"]))
        self.model = Gtk.StringList()
        self.filter = Gtk.DropDown(model=self.model, tooltip_text="Filtrer par projet",
                                   valign=Gtk.Align.CENTER)
        self.filter.connect("notify::selected", self.on_filter)
        head.append(self.filter)
        card.append(head)
        self.total = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        card.append(self.total)
        self.chart = CostBars()
        card.append(self.chart)
        legend = Gtk.Box(spacing=14)
        self.legend_values = {}
        for (side, label), rgb in zip(SIDES, (SESSION_RGB, API_RGB)):
            item = Gtk.Box(spacing=6)
            item.append(_swatch(rgb))
            item.append(Gtk.Label(label=label))
            value = Gtk.Label(css_classes=["dim-label"])
            self.legend_values[side] = value
            item.append(value)
            legend.append(item)
        card.append(legend)
        self.note = caption("")
        card.append(self.note)
        self.append(card)
        self.total.set_label("Calcul des coûts…")

    def load(self, days):
        self.loading += 1
        ticket = self.loading
        self.total.set_label("Calcul des coûts…")

        def work():
            try:
                return costs.by_project_day(core.paths().config_dir / "projects", days), None
            except Exception as e:      # journal illisible : la carte le dit, l'onglet reste utilisable
                return None, str(e)
        in_thread(work, lambda r: ticket == self.loading and self.show(*r))

    def show(self, report, error):
        if error:
            self.report = None
            self.total.set_label(f"Coûts indisponibles : {error}")
            self.chart.set_data([])
            return
        self.report = report
        self.choices = project_choices(report)
        values = [v for v, _l in self.choices]
        if self.project not in values:
            self.project = ALL
        self.model.splice(0, self.model.get_n_items(), [label for _v, label in self.choices])
        self.filter.set_selected(values.index(self.project))
        self.draw()

    def on_filter(self, *_):
        i = self.filter.get_selected()
        if self.report is None or not 0 <= i < len(self.choices):
            return
        if self.choices[i][0] != self.project:
            self.project = self.choices[i][0]
            self.draw()

    def draw(self):
        t = totals(self.report, self.project)
        days = self.report.get("days", 0)
        text = f"{dollars(t['total'])} sur {days} jours"
        if self.project != ALL:
            text += f" · {self.project}"
        self.total.set_label(text)
        for side, _label in SIDES:
            self.legend_values[side].set_label(dollars(t[side]))
        self.chart.set_data(daily_series(self.report, self.project))
        note = ("Abonnement : ce qu'il aurait coûté au tarif de l'API. API : dépenses réelles des "
                "fournisseurs passés par le proxy.")
        if t["unknown"]:
            note += " Certains tarifs sont inconnus (comptés 0 $)."
        self.note.set_label(note)
