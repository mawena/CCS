"""`ccs market …` : commandes de Market (Facebook Marketplace et sites de Lomé), appelées surtout par
Claude dans le chat Market. Voir `market.py`."""

import concurrent.futures
import dataclasses
import json
import sys

ACTIONS = {"search": "chercher", "seller": "vendeur", "item": "annonce", "status": "etat",
           "login": "connexion", "alert": "alerte"}


def add_parser(sub, command, sub_action):
    """Sous-commande `market` (`command`, `sub_action` : les assistants `_command` et `_action`
    de la CLI ; anciens noms français acceptés, absents de l'aide)."""
    mk = command(sub, "market", "Market : chercher sur Facebook Marketplace et les sites de Lomé")
    mk_sub = mk.add_subparsers(dest="action", required=True, metavar="<action>")

    def action(name, help):
        return sub_action(mk_sub, name, ACTIONS[name], help)
    s = action("search", "annonces d'une recherche, par site : prix | titre | ville | lien")
    s.add_argument("query", help="mots cherchés")
    s.add_argument("--min", type=int, help="prix minimum (CFA)")
    s.add_argument("--max", type=int, help="prix maximum (CFA)")
    s.add_argument("--city", help="ville Marketplace (défaut : lome)")
    s.add_argument("--limit", type=int, help="annonces au plus par site")
    s.add_argument("--site", help="sites à interroger, séparés par des virgules (défaut : tous) : facebook, "
                                  "coinafrique, assigame, togogoo, assivito, achetia, nicelia, lkm, blokode")
    v = action("seller", "toutes les annonces d'un vendeur Facebook (lien ou numéro)")
    v.add_argument("url")
    v.add_argument("--limit", type=int, help="annonces au plus (défaut : 600)")
    i = action("item", "détails d'une annonce : état, description, vendeur")
    i.add_argument("url")
    action("status", "session Facebook, Chrome, profil Firefox, autres sites")
    action("login", "reprendre la session Facebook ouverte dans le Firefox de navi.mawena.cloud")
    al = action("alert", "alertes : prévenu d'une nouvelle annonce ou d'une baisse de prix")
    al_sub = al.add_subparsers(dest="alert", required=True, metavar="<action>")
    aa = al_sub.add_parser("add", help="créer une alerte")
    aa.add_argument("query", help="mots tous présents dans le titre (« macbook »)")
    aa.add_argument("--any", help="au moins un de ces termes, séparés par des virgules (« m1,m2,m3 »)")
    aa.add_argument("--not", dest="none", help="aucun de ces termes (« coque,chargeur »)")
    aa.add_argument("--min", type=int, help="prix minimum (CFA)")
    aa.add_argument("--max", type=int, help="prix maximum (CFA)")
    aa.add_argument("--site", help="sites, séparés par des virgules (défaut : tous sauf CoinAfrique)")
    al_list = al_sub.add_parser("list", help="alertes enregistrées")
    shown = [aa, al_list]
    for name, text in (("show", "annonces trouvées par une alerte"), ("pause", "mettre en pause"),
                       ("resume", "reprendre"), ("remove", "supprimer")):
        p = al_sub.add_parser(name, help=text)
        p.add_argument("id")
        shown.append(p)
    for p in (s, v, i, *shown):
        p.add_argument("--json", action="store_true", help="sortie JSON")
    mk.set_defaults(func=cmd_market)
    return mk


ALIASES = {old: name for name, old in ACTIONS.items()}


SITE_LIMIT = 25         # annonces par site (hors Facebook) sans --limit


def search(args, market, sites, err):
    """Facebook et les autres sites en même temps. Un site en panne est signalé sur la sortie
    d'erreur ; l'échec n'est renvoyé que si rien n'a répondu."""
    keys = sites.parse_sites(getattr(args, "site", None))
    others = [k for k in keys if k != sites.FACEBOOK]
    cards, failure = [], None
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        job = pool.submit(sites.search_all, others, args.query, args.min, args.max, args.limit or SITE_LIMIT)
        if sites.FACEBOOK in keys:
            try:
                cards = market.run(lambda fb: fb.search(args.query, args.city, args.min, args.max, args.limit))
            except market.MarketError as e:
                failure = e
        more, errors = job.result()
    if failure and len(errors) == len(others):
        raise failure
    if failure:
        err(f"Facebook : {failure}")
    for name, text in errors.items():
        err(f"{name} : {text}")
    if others and not failure and sites.FACEBOOK not in keys and len(errors) == len(others):
        raise market.MarketError("Aucun site n'a répondu.")
    return cards + more


def cmd_market(args, market=None, sites=None):
    if market is None:
        from . import market
    if sites is None:
        from . import market_sites as sites
    action = ALIASES.get(args.action, args.action)
    err = lambda text: print(text, file=sys.stderr)  # noqa: E731
    try:
        if action == "status":
            ok, text = market.status()
            print(text)
            return 0 if ok else 1
        if action == "login":
            market.login()
            return 0
        if action == "alert":
            return _alert(args)
        if action == "search":
            cards = search(args, market, sites, err)
            return _print_cards(cards, args.json, "Aucune annonce pour cette recherche.")
        if action == "seller":
            if sites.site_for(args.url):
                raise market.MarketError("Les annonces d'un vendeur ne se lisent que sur Facebook : pour ce "
                                         "site, cherche par mots (`ccs market search`).")
            res = market.run(lambda fb: fb.seller(args.url, args.limit))
            if args.json:
                print(json.dumps({**res, "items": [dataclasses.asdict(c) for c in res["items"]]},
                                 ensure_ascii=False))
                return 0
            print(f"Vendeur : {res['name'] or '?'} ({res['url']}) : {len(res['items'])} annonces")
            return _print_cards(res["items"], False, "Aucune annonce chez ce vendeur.")
        if action == "item":
            it = (sites.item(args.url) if sites.site_for(args.url)
                  else market.run(lambda fb: fb.item(args.url)))
            print(json.dumps(it, ensure_ascii=False) if args.json else market.format_item(it))
            return 0
    except market.MarketError as e:
        err(str(e))
        return 3 if isinstance(e, market.SessionError) else 1
    except KeyboardInterrupt:
        err("Interrompu.")
        return 130
    return 1


def _alert(args, watch=None):
    if watch is None:
        from . import market_watch as watch
    if args.alert == "add":
        a = watch.add(args.query, args.any, args.none, args.min, args.max, args.site)
        a = watch.first_pass(a["id"])
    elif args.alert in ("pause", "resume"):
        a = watch.public(watch.set_active(args.id, args.alert == "resume"))
    elif args.alert == "remove":
        watch.remove(args.id)
        print("Alerte supprimée.")
        return 0
    elif args.alert == "show":
        a = next((x for x in watch.overview()["alerts"] if x["id"] == args.id), None)
        if a is None:
            raise watch.WatchError("Alerte introuvable.")
    else:
        d = watch.overview()
        if args.json:
            print(json.dumps(d, ensure_ascii=False))
            return 0
        for x in d["alerts"]:
            limits = f", {watch.money(x['max'])} au plus" if x["max"] else ""
            print(f"{x['id']}  {x['query']}{limits} : {len(x['hits'])} annonces"
                  f"{'' if x['active'] else ' (en pause)'}")
        if not d["alerts"]:
            print("Aucune alerte.")
        if d["facebook_paused"]:
            print("Facebook en pause : session à rouvrir, puis `ccs market login`.")
        return 0
    if args.json:
        print(json.dumps(a, ensure_ascii=False))
        return 0
    print(f"Alerte {a['id']} : {a['query']}{'' if a['active'] else ' (en pause)'}")
    for h in a["hits"]:
        print(f"{watch.line(h)} | {h['url']}")
    for text in a["errors"].values():
        print(text, file=sys.stderr)
    if "facebook" in a["sites"] and not a["ready"].get("facebook"):
        print("Facebook sera lu au prochain passage du jour.")
    return 0


def _print_cards(cards, as_json, empty):
    from . import market
    if as_json:
        print(json.dumps([dataclasses.asdict(c) for c in cards], ensure_ascii=False))
    elif cards:
        print(market.format_by_site(cards) if len({c.site for c in cards}) > 1 else market.format_cards(cards))
    else:
        print(empty)
    return 0
