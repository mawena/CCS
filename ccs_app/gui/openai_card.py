"""Carte « OpenAI et Codex » (phase 105) du bureau GTK : jetons et limites Codex, dépenses de l'API
OpenAI, clé d'administration et budget mensuel. Équivalent de `web/pages-openai.js`.

Les fonctions de texte et de niveau n'ont pas besoin de GTK (testables seules) ; la carte importe `gi`
à la construction. Les appels qui touchent le réseau (actualisation, enregistrement de la clé) se
font hors du fil GTK. La clé n'est jamais journalisée ni gardée après l'envoi."""

import time
from datetime import datetime

from .. import openai_usage

TITLE = "OpenAI et Codex"
NO_LIMITS = "Limites de l'abonnement inconnues : elles apparaissent après une première session Codex."
NO_KEY = ("Aucune clé : crée une clé d'administration sur platform.openai.com "
          "(Organisation → Admin keys) et colle-la ici. Elle reste sur cette machine.")
ALERT_NOTE = "Alerte à 80 % et 100 % du budget, et quand une limite Codex dépasse 90 %."
DAYS = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")


def tokens(n):
    """183.0 k / 4.20 M, comme la carte web."""
    n = n or 0
    if n >= 1e6:
        return f"{n / 1e6:.2f} M"
    if n >= 1e3:
        return f"{n / 1e3:.1f} k"
    return str(int(n))


def dollars(v):
    return "—" if v is None else f"{v:.2f} $"


def sessions_text(n):
    n = int(n or 0)
    return f"{n} session{'s' if n > 1 else ''}"


def gauge_level(pct):
    """'error' à 100 % et plus, 'warn' à 80 % et plus, sinon '' (gris)."""
    p = pct or 0
    return "error" if p >= 100 else "warn" if p >= 80 else ""


def gauge_fraction(pct):
    """Fraction 0..1 pour une barre de progression."""
    return max(0.0, min(100.0, pct or 0)) / 100


def pct_text(pct):
    return "—" if pct is None else f"{round(pct)} %"


def when(ts):
    """« jeu. 14:05 » (heure locale) ; vide si inconnu."""
    if not ts:
        return ""
    d = datetime.fromtimestamp(float(ts))
    return f"{DAYS[d.weekday()]} {d:%H:%M}"


def limit_rows(codex):
    """[(libellé, pourcentage, détail, niveau)] pour chaque limite de l'abonnement."""
    return [(f"Limite {l.get('name', '')}", l.get("used_pct"),
             f"remise à zéro {when(l.get('resets_at'))}" if l.get("resets_at") else "",
             gauge_level(l.get("used_pct"))) for l in codex.get("limits") or []]


def budget_row(s):
    """(libellé, pct, détail, niveau) du budget du mois, ou None sans budget."""
    b, a = s.get("budget") or {}, s.get("api") or {}
    if not b.get("monthly"):
        return None
    return ("Budget du mois", b.get("pct"), f"{dollars(a.get('month'))} sur {dollars(b['monthly'])}",
            gauge_level(b.get("pct")))


def parse_budget(text):
    """(ok, montant|None, message) : champ vide = retirer le budget ; refuse négatif ou illisible."""
    t = (text or "").strip().replace(",", ".")
    if not t:
        return True, None, "Budget retiré."
    try:
        v = float(t)
    except ValueError:
        return False, None, "Montant invalide."
    if not (v >= 0) or v == float("inf"):
        return False, None, "Montant invalide."
    return True, (v or None), ("Budget enregistré." if v else "Budget retiré.")


def releve(api, now=None):
    if not api.get("at"):
        return ""
    s = max(0, (time.time() if now is None else now) - float(api["at"]))
    ago = "à l'instant" if s < 90 else f"il y a {round(s / 60)} min" if s < 5400 else f"il y a {round(s / 3600)} h"
    return f"Relevé {ago} (toutes les heures)."


# ---- GTK ------------------------------------------------------------------------------

LEVEL_CLASS = {"error": "error", "warn": "warning", "": ""}


def _gauge(label, pct, detail, level):
    from gi.repository import Gtk
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    head = Gtk.Box(spacing=8)
    head.append(Gtk.Label(label=label, xalign=0, hexpand=True))
    val = Gtk.Label(label=pct_text(pct), xalign=1, css_classes=["heading"])
    if LEVEL_CLASS[level]:
        val.add_css_class(LEVEL_CLASS[level])
    head.append(val)
    box.append(head)
    bar = Gtk.ProgressBar(fraction=gauge_fraction(pct))
    if LEVEL_CLASS[level]:
        bar.add_css_class(LEVEL_CLASS[level])
    bar.update_property([Gtk.AccessibleProperty.LABEL], [label])
    box.append(bar)
    if detail:
        box.append(Gtk.Label(label=detail, xalign=0, wrap=True, css_classes=["caption", "dim-label"]))
    return box


def _stat(label, value, sub=""):
    from gi.repository import Gtk
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
    box.append(Gtk.Label(label=label, xalign=0, css_classes=["caption", "dim-label"]))
    box.append(Gtk.Label(label=value, xalign=0, css_classes=["title-3"]))
    if sub:
        box.append(Gtk.Label(label=sub, xalign=0, css_classes=["caption", "dim-label"]))
    return box


def _note(text, cls="dim-label"):
    from gi.repository import Gtk
    return Gtk.Label(label=text, xalign=0, wrap=True, css_classes=["caption", cls] if cls == "dim-label" else [cls])


def build(summary=None, run=None):
    """Carte « OpenAI et Codex » ; se remplit hors du fil GTK (masquée si l'état est illisible).
    chargement ; sinon la carte se remplit à l'ouverture, hors du fil GTK."""
    from gi.repository import Gtk
    from .common import card_box, caption, in_thread
    card = card_box(10, flat=True)
    card.update_property([Gtk.AccessibleProperty.LABEL], [TITLE])
    run = run or in_thread
    state = {"busy": False}

    def apply(call, ok_msg, entry=None):
        """Lance `call` hors du fil GTK, puis redessine avec le nouvel état et affiche le retour."""
        if state["busy"]:
            return
        state["busy"] = True
        status.set_label("En cours…")
        status.set_css_classes(["caption", "dim-label"])

        def work():
            try:
                call()
                return openai_usage.summary(), None
            except ValueError as e:
                return None, str(e)
            except Exception:                      # réseau, disque : jamais le contenu de la clé
                return None, "L'opération a échoué, réessaie."

        def done(res):
            state["busy"] = False
            s, err = res
            if err:
                status.set_label(err)
                status.set_css_classes(["caption", "error"])
                return
            if entry is not None:
                entry.set_text("")                  # clé vidée après succès
            render(s, ok_msg)
        run(work, done)

    status = Gtk.Label(xalign=0, wrap=True, css_classes=["caption", "dim-label"])

    def render(s, message=""):
        while (c := card.get_first_child()) is not None:
            card.remove(c)
        cx, a, b = s["codex"], s["api"], s["budget"]
        head = Gtk.Box(spacing=8)
        head.append(Gtk.Label(label=TITLE, xalign=0, hexpand=True, css_classes=["title-4"]))
        refresh = Gtk.Button(label="Actualiser", valign=Gtk.Align.CENTER)
        refresh.connect("clicked", lambda *_: apply(lambda: openai_usage.summary(refresh=True),
                                                    "Relevé actualisé."))
        head.append(refresh)
        card.append(head)

        cols = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=False, column_spacing=24,
                           row_spacing=14, min_children_per_line=1, max_children_per_line=2,
                           activate_on_single_click=False)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        left.append(Gtk.Label(label="Codex (abonnement)", xalign=0, css_classes=["heading"]))
        stats = Gtk.Box(spacing=14)
        stats.append(_stat("Aujourd'hui", tokens(cx["today"]["total"]), "jetons"))
        stats.append(_stat("Ce mois", tokens(cx["month"]["total"]), sessions_text(cx["sessions"])))
        left.append(stats)
        rows = limit_rows(cx)
        for r in rows:
            left.append(_gauge(*r))
        if not rows:
            left.append(_note(NO_LIMITS))
        cols.append(left)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        right.append(Gtk.Label(label="API OpenAI (à l'usage)", xalign=0, css_classes=["heading"]))
        if a["key"]:
            stats = Gtk.Box(spacing=14)
            stats.append(_stat("Ce mois", dollars(a.get("month"))))
            stats.append(_stat("Aujourd'hui", dollars(a.get("today"))))
            right.append(stats)
            br = budget_row(s)
            if br:
                right.append(_gauge(*br))
            if a.get("error"):
                right.append(_note(a["error"], "error"))
            if a.get("at"):
                right.append(_note(releve(a)))
        else:
            right.append(_note(NO_KEY))
        key = Gtk.PasswordEntry(hexpand=True, show_peek_icon=True,
                                placeholder_text="Nouvelle clé (sk-admin-…)" if a["key"] else "sk-admin-…")
        key.update_property([Gtk.AccessibleProperty.LABEL], ["Clé d'administration OpenAI"])
        save = Gtk.Button(label="Remplacer" if a["key"] else "Enregistrer")

        def save_key(*_):
            text = key.get_text()
            if not text.strip():
                status.set_label("Colle d'abord la clé.")
                status.set_css_classes(["caption", "error"])
                return
            apply(lambda: openai_usage.set_key(text), "Clé enregistrée.", key)
        save.connect("clicked", save_key)
        key.connect("activate", save_key)
        form = Gtk.Box(spacing=6)
        form.append(key)
        form.append(save)
        if a["key"]:
            erase = Gtk.Button(label="Effacer", css_classes=["destructive-action"])
            erase.connect("clicked", lambda *_: apply(openai_usage.clear_key, "Clé effacée."))
            form.append(erase)
        right.append(form)
        right.append(_note("Budget mensuel (dollars, vide pour aucun)"))
        bud = Gtk.Entry(hexpand=True, placeholder_text="Budget mensuel en $", input_purpose=Gtk.InputPurpose.NUMBER,
                        text="" if not b.get("monthly") else f"{b['monthly']:g}")
        bud.update_property([Gtk.AccessibleProperty.LABEL], ["Budget mensuel en dollars"])
        fix = Gtk.Button(label="Fixer")

        def fix_budget(*_):
            ok, amount, msg = parse_budget(bud.get_text())
            if not ok:
                status.set_label(msg)
                status.set_css_classes(["caption", "error"])
                return
            apply(lambda: openai_usage.set_budget(amount), msg)
        fix.connect("clicked", fix_budget)
        bud.connect("activate", fix_budget)
        bform = Gtk.Box(spacing=6)
        bform.append(bud)
        bform.append(fix)
        right.append(bform)
        right.append(_note(ALERT_NOTE))
        cols.append(right)
        card.append(cols)
        status.set_label(message)
        status.set_css_classes(["caption", "success"] if message else ["caption", "dim-label"])
        if status.get_parent() is None:
            card.append(status)

    if summary is not None:
        render(summary)
        return card
    card.append(Gtk.Label(label=TITLE, xalign=0, css_classes=["title-4"]))
    card.append(status)
    status.set_label("Chargement…")

    def first(res):
        s, err = res
        if err:
            card.set_visible(False)                 # état illisible : pas de carte
        else:
            render(s)

    def load():
        try:
            return openai_usage.summary(), None     # peut relire les coûts chez OpenAI (au plus 1 fois/h)
        except Exception:
            return None, "illisible"
    run(load, first)
    return card
