"""Relance d'un chat bloqué (réglage `stuck_chat`).

Un chat est « bloqué » quand Claude est censé travailler (tour en cours, état `busy`) mais que
plus rien ne bouge depuis `minutes` minutes : aucune ligne de la CLI, aucun événement dans le
fil. Ne comptent pas : un chat qui attend une permission ou une réponse de l'utilisateur (état
`permission`, questions comprises), ni un chat en pause de quota (limite en attente de levée,
quota d'une IA gratuite épuisé) : c'est `limit_resume` qui s'en occupe.

Pour un même blocage : un avis à la détection (et, si `action` vaut « nudge », un seul message
« Continue. » envoyé comme un message normal), puis un second avis si le chat est toujours
bloqué une période plus tard, puis plus rien. Toute nouvelle activité réarme le suivi.

Logique pure : le pont (`server/bridge_chat.py`, `stuck_pass`) lit l'état du moteur, appelle
`step` chaque minute et exécute les actions rendues.
"""

DEFAULTS = {"enabled": True, "minutes": 15, "action": "notify"}
ACTIONS = ("notify", "nudge")
MINUTES = (1, 1440)          # bornes du délai, en minutes
TEXT = "Continue."           # message de relance


def config(settings):
    """Réglage `stuck_chat` lu sans jamais lever : valeur invalide → défaut."""
    raw = (settings or {}).get("stuck_chat") if isinstance(settings, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    enabled = raw.get("enabled", DEFAULTS["enabled"])
    enabled = enabled if isinstance(enabled, bool) else DEFAULTS["enabled"]
    minutes = raw.get("minutes", DEFAULTS["minutes"])
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)):
        minutes = DEFAULTS["minutes"]
    elif not MINUTES[0] <= minutes <= MINUTES[1]:
        minutes = DEFAULTS["minutes"]
    action = raw.get("action", DEFAULTS["action"])
    action = action if action in ACTIONS else DEFAULTS["action"]
    return {"enabled": enabled, "minutes": int(minutes), "action": action}


class Watch:
    """Suivi d'un chat : le blocage en cours, s'il y en a un."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.mark = None         # dernière activité connue au moment de la détection
        self.alert_at = None     # instant du premier avis
        self.alerts = 0          # avis envoyés pour ce blocage (2 au plus)
        self.nudged = False      # « Continue. » déjà envoyé pour ce blocage

    def absorb(self, last):
        """Après la relance : l'activité qu'elle a elle-même produite ne réarme pas le suivi."""
        if self.mark is not None and last is not None:
            self.mark = max(self.mark, last)


def step(watch, busy, last, now, cfg, excluded=False):
    """Un passage. `busy` : tour en cours (état `busy`) ; `last` : dernière activité (horodatage) ;
    `excluded` : permission, question ou pause de quota en cours. Renvoie une liste d'actions :
    ("notify", minutes, second) — avis à envoyer, `minutes` d'inactivité, `second` vrai pour
    le second avis — et ("nudge",) — envoyer TEXT au chat."""
    if not cfg["enabled"] or not busy or excluded or last is None:
        watch.reset()
        return []
    if watch.mark is not None and last > watch.mark:
        watch.reset()            # le chat a bougé : nouveau départ
    period = cfg["minutes"] * 60
    idle_min = int((now - last) // 60)
    if watch.alerts == 0:
        if now - last < period:
            return []
        watch.mark, watch.alert_at, watch.alerts = last, now, 1
        actions = [("notify", idle_min, False)]
        if cfg["action"] == "nudge" and not watch.nudged:
            watch.nudged = True
            actions.append(("nudge",))
        return actions
    if watch.alerts == 1 and now - watch.alert_at >= period:
        watch.alerts = 2
        return [("notify", idle_min, True)]
    return []


def message(minutes, second, nudged):
    """Texte de l'avis (fil du chat et notification)."""
    if second:
        return f"Le chat ne bouge toujours plus depuis {minutes} min : regarde ce qui se passe."
    if nudged:
        return f"Le chat ne bouge plus depuis {minutes} min : « {TEXT} » envoyé pour le relancer."
    return f"Le chat ne bouge plus depuis {minutes} min alors qu'il est censé travailler."
