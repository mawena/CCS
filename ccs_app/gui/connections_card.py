"""Tableau des connexions (phase 104) sur l'écran des comptes : machines × (Claude, Codex, clés),
d'après le relevé de la dernière synchronisation (`connections_board.load()`), avec les alertes.

Les fonctions de texte n'ont pas besoin de GTK (testables seules) ; la carte importe `gi` à la
construction."""

import time

from .. import connections_board

STATES = {"ok": ("success", "connecté"), "dead": ("error", "morte"),
          "absent": ("dim-label", "absent"), "unreachable": ("dim-label", "injoignable")}
ALERT_CLASS = {"error": "error", "warn": "warning", "info": "dim-label"}
FINE = "Toutes les connexions sont en ordre."
EMPTY = "Pas encore de relevé : il arrive avec la prochaine synchronisation des machines (3 min au plus)."


def ago(ts, now=None):
    """« il y a 5 min » pour un horodatage en secondes ; vide si inconnu."""
    if not ts:
        return ""
    s = max(0, (time.time() if now is None else now) - float(ts))
    if s < 90:
        return "à l'instant"
    if s < 5400:
        return f"il y a {round(s / 60)} min"
    if s < 129600:
        return f"il y a {round(s / 3600)} h"
    return f"il y a {round(s / 86400)} j"


def expiry(ts, now=None):
    """« expire dans N j » (ou « expirée », « expire aujourd'hui ») ; vide si inconnu."""
    if not ts:
        return ""
    d = round((float(ts) - (time.time() if now is None else now)) / 86400)
    return "expirée" if d < 0 else "expire aujourd'hui" if d == 0 else f"expire dans {d} j"


def state_info(state):
    """(classe CSS, libellé) d'un état ; état inconnu : neutre."""
    return STATES.get(state) or ("dim-label", state or "?")


def claude_detail(m, now=None):
    c = m.get("claude") or {}
    return " · ".join(x for x in (c.get("account") or "", expiry(c.get("expires"), now)) if x)


def codex_detail(m, now=None):
    c = m.get("codex") or {}
    return f"renouvelée {ago(c.get('refreshed'), now)}" if c.get("state") == "ok" and c.get("refreshed") else ""


def cells(board, now=None):
    """Lignes du tableau : (en-têtes, [ [machine, (état, détail)…] ], [ (machine, raison) ])."""
    keys = board.get("providers") or []
    head = ["Machine", "Claude", "Codex"] + [f"Clé {k}" for k in keys]
    rows = []
    for m in board.get("machines") or []:
        rows.append([m.get("id", ""),
                     ((m.get("claude") or {}).get("state"), claude_detail(m, now)),
                     ((m.get("codex") or {}).get("state"), codex_detail(m, now))]
                    + [("ok" if (m.get("keys") or {}).get(k) else "absent", "") for k in keys])
    away = [(u.get("id", ""), u.get("why", "")) for u in board.get("unreachable") or []]
    return head, rows, away


def _state_box(state, detail):
    from gi.repository import Gtk
    cls, label = state_info(state)
    box = Gtk.Box(spacing=6, valign=Gtk.Align.START)
    box.append(Gtk.Label(label="●", css_classes=[cls], valign=Gtk.Align.START))
    col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    col.append(Gtk.Label(label=label, xalign=0, css_classes=[cls] if cls != "dim-label" else []))
    if detail:
        col.append(Gtk.Label(label=detail, xalign=0, wrap=True, css_classes=["caption", "dim-label"]))
    box.append(col)
    return box


def build(board=None, now=None):
    """Carte « Connexions » ; None s'il n'y a pas de relevé local (cette machine ne synchronise pas)."""
    from gi.repository import Gtk
    from .common import card_box, caption
    board = connections_board.load() if board is None else board
    if not board:
        return None
    card = card_box(10, flat=True)
    card.update_property([Gtk.AccessibleProperty.LABEL], ["Connexions des machines"])
    head = Gtk.Box(spacing=8)
    head.append(Gtk.Label(label="Connexions", xalign=0, css_classes=["title-4"]))
    head.append(caption(f"relevé {ago(board.get('at'), now)}".strip()))
    card.append(head)
    alerts = board.get("alerts") or []
    if alerts:
        for a in alerts:
            card.append(Gtk.Label(label=("● " if a.get("level") != "info" else "○ ") + a.get("text", ""),
                                  xalign=0, wrap=True, css_classes=[ALERT_CLASS.get(a.get("level"), "dim-label")]))
    else:
        card.append(Gtk.Label(label=FINE, xalign=0, css_classes=["success"]))
    titles, rows, away = cells(board, now)
    grid = Gtk.Grid(column_spacing=24, row_spacing=10, margin_top=6)
    for c, t in enumerate(titles):
        grid.attach(Gtk.Label(label=t, xalign=0, css_classes=["caption-heading", "dim-label"]), c, 0, 1, 1)
    r = 1
    for row in rows:
        grid.attach(Gtk.Label(label=row[0], xalign=0, valign=Gtk.Align.START, css_classes=["heading"]), 0, r, 1, 1)
        for c, (state, detail) in enumerate(row[1:], start=1):
            grid.attach(_state_box(state, detail), c, r, 1, 1)
        r += 1
    for mid, why in away:
        grid.attach(Gtk.Label(label=mid, xalign=0, css_classes=["heading", "dim-label"]), 0, r, 1, 1)
        grid.attach(_state_box("unreachable", why), 1, r, max(1, len(titles) - 1), 1)
        r += 1
    scroll = Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                child=grid)
    card.append(scroll)
    return card
