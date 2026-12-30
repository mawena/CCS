"""Fournisseurs de modèles : faire tourner Claude Code sur un autre service que Claude.

Claude Code sait parler à tout serveur qui imite l'API Anthropic (OpenRouter, Ollama,
LiteLLM…). Un fournisseur se résume donc à des arguments de `claude` :

  --settings '<json>'   réglages de la session : adresse du service (ANTHROPIC_BASE_URL),
                        modèle derrière chaque alias (opus, sonnet, haiku, sous-agents) et
                        `apiKeyHelper`, la commande qui lit la clé dans son fichier ;
  --model <modèle>      modèle choisi chez le fournisseur.

La clé n'est jamais dans la ligne de commande ni dans l'environnement de CCS : claude la lit
lui-même dans le fichier (droits 600). Ces arguments passent partout où passent déjà les
autres (`extra_args` des onglets, relance, sauvegarde des onglets, tâches, chats).

Fournisseurs connus : `PRESETS` (OpenRouter, DeepSeek), complétés ou remplacés par
`~/.config/ccs/providers.json` :

  {"ollama": {"label": "Ollama", "base_url": "http://100.64.0.5:11434", "key_file": null,
              "models": [["Qwen3 Coder 30B", "qwen3-coder:30b"]]}}

`key_file` null : service sans clé (Ollama local).

`"api": "openai"` : service qui ne parle que l'API OpenAI (Venice…). `base_url` est alors
l'adresse OpenAI (…/v1) ; claude passe par le proxy local de CCS (openai_proxy.py), lancé à la
demande et arrêté avec la dernière session. `extra_body` : champs ajoutés à chaque requête.
"""

import json
import os
import re
import shlex
import stat
import sys
import time
from dataclasses import dataclass, field

from . import core

# Le nom « claude » (et ses synonymes) veut dire : pas de fournisseur, Claude comme d'habitude.
CLAUDE_WORDS = {"claude", "anthropic", "default", "défaut", "par défaut", "aucun", "none"}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
MARK = "CCS_PROVIDER"   # variable posée dans les réglages : retrouve le fournisseur d'un onglet

# Préréglages vérifiés le 24/11/2026 (catalogue OpenRouter, docs DeepSeek) : modèles avec appel
# d'outils, indispensable à Claude Code. Prix indicatifs en $ par million de jetons (entrée/sortie).
PRESETS = {
    "openrouter": {
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api",
        "key_file": "~/.config/openrouter/cle",
        "models_url": "https://openrouter.ai/api/v1/models",
        "default_model": "deepseek/deepseek-v4.1-flash-1017:floor",
        "models": [
            # « :floor » : OpenRouter choisit l'hébergeur le moins cher (~0,03-0,05/0,10-0,50 $, cache)
            ["DeepSeek V4.1 Flash (défaut, le moins cher)", "deepseek/deepseek-v4.1-flash-1017:floor"],
            ["GLM 5.3 (peu filtré)", "z-ai/glm-5.3"],
            ["Grok 4.7 (le plus puissant, 2/6 $)", "x-ai/grok-4.7"],
            ["DeepSeek V4.1 Flash 1017", "deepseek/deepseek-v4.1-flash-1017"],
            ["DeepSeek V4.1 Flash", "deepseek/deepseek-v4.1-flash"],
            ["DeepSeek V4 Pro", "deepseek/deepseek-v4-pro-0813"],
            ["Kimi K3.1 Pro", "moonshotai/kimi-k3.1-pro"],
            ["Qwen3 Coder Next", "qwen/qwen3-coder-next"],
            ["GLM 5.3 Flash", "z-ai/glm-5.3-flash"],
            ["GLM 4.6", "z-ai/glm-4.6"],
            ["Qwen3 Coder", "qwen/qwen3-coder"],
            ["Nemotron 3 Ultra (gratuit)", "nvidia/nemotron-3-ultra-550b-a55b:free"],
        ],
    },
    # API directe, compatible Anthropic : la moins chère pour DeepSeek (heures creuses -50 %).
    # `claude-opus*` part sur V4 Pro, le reste sur Flash ; ici le modèle est donné explicitement.
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/anthropic",
        "key_file": "~/.config/deepseek/cle",
        "default_model": "deepseek-flash",
        "models": [
            ["DeepSeek V4.1 Flash (0,30/1,20 $)", "deepseek-flash"],
            ["DeepSeek V4 Pro (1,32/3,96 $)", "deepseek-v4-pro"],
        ],
    },
    # API seulement compatible OpenAI : par le proxy local (openai_proxy.py). Modèles peu filtrés
    # avec appel d'outils ; sans l'invite système de Venice, qui gênerait celle de Claude Code.
    "venice": {
        "label": "Venice",
        "api": "openai",
        "base_url": "https://api.venice.ai/api/v1",
        "key_file": "~/.config/venice/cle",
        "default_model": "deepseek-v4-1-flash-1017-uncensored",
        # sans raisonnement (disable_thinking) : c'est lui qui rallongeait chaque étape (300 à 500
        # jetons de « réflexion » avant la réponse) ; on retrouve la vitesse du site de Venice
        "extra_body": {"venice_parameters": {"include_venice_system_prompt": False,
                                             "disable_thinking": True}},
        # petits appels de claude (titres, résumés) : le modèle le moins cher qui suffit
        "small_model": "deepseek-v4-flash-0731",
        "daily_budget": 3,   # $ par jour ; « ccs provider budget venice 0 » pour l'enlever
        "session_budget": 1,  # $ par session ; « ccs provider budget-session venice 0 »
        "models": [
            ["DeepSeek V4.1 Flash 1017 Uncensored (défaut)", "deepseek-v4-1-flash-1017-uncensored"],
            ["DeepSeek V4 Flash 0731 (sortie la moins chère)", "deepseek-v4-flash-0731"],
            ["Qwen 3.6 Plus Uncensored", "qwen-3-6-plus"],
            ["GLM 5.3 Flash Uncensored", "glm-5-3-flash-uncensored"],
            ["Venice Uncensored 1.2", "venice-uncensored-1-2"],
            # le moins cher des non censurés (0,07/0,40 $) : GLM 4.7 Flash « heretic » (abliteré)
            ["GLM 4.7 Flash Heretic (non censuré, presque gratuit)", "olafangensan-glm-4.7-flash-heretic"],
        ],
    },
}
# IA gratuites (`free`), essayées avant l'API payante quand l'abonnement est plein (réglage
# `limit_resume.fallback_chain`). Quotas journaliers : quand l'un est épuisé, CCS passe au
# maillon suivant (free_quota.py).
# OpenRouter, modèles « :free » seulement : même adresse et même clé qu'« openrouter ».
# 20 requêtes/min, 50/jour (1000/jour après un achat unique de 10 $).
PRESETS["openrouter-free"] = {
    "label": "OpenRouter gratuit",
    "base_url": "https://openrouter.ai/api",
    "key_file": "~/.config/openrouter/cle",
    "models_url": "https://openrouter.ai/api/v1/models",
    "free": True,
    "rank": 40,
    "key_url": "https://openrouter.ai/settings/keys",
    "default_model": "meta/muse-ember-1.1:free",
    # petits appels (titres, résumés) : gratuits aussi, sinon ils seraient facturés
    "small_model": "google/gemma-4-31b-it:free",
    "models": [
        ["Muse Ember 1.1 (défaut)", "meta/muse-ember-1.1:free"],
        ["Nemotron 3 Ultra", "nvidia/nemotron-3-ultra-550b-a55b:free"],
        ["Nemotron 3.5 Super VL", "nvidia/nemotron-3.5-super-vl:free"],
        ["Flint 1.1", "recursive/flint-v1.1:free"],
        ["Gemma 4 31B", "google/gemma-4-31b-it:free"],
    ],
}
# Groq, API OpenAI (par le proxy local) : 30 requêtes/min, 1000/jour ; pas d'entraînement.
PRESETS["groq"] = {
    "label": "Groq (gratuit)",
    "api": "openai",
    "base_url": "https://api.groq.com/openai/v1",
    "key_file": "~/.config/groq/cle",
    "free": True,
    "rank": 140,   # appels d'outils peu fiables : avant-dernier recours
    "key_url": "https://console.groq.com/keys",
    "default_model": "openai/gpt-oss-120b",
    "models": [["GPT-OSS 120B (défaut)", "openai/gpt-oss-120b"]],
}
# Gemini, API OpenAI (par le proxy local) : une vingtaine de requêtes/jour. Attention : Google
# se sert des données de l'offre gratuite pour entraîner ses modèles.
PRESETS["gemini"] = {
    "label": "Gemini (gratuit, données utilisées pour l'entraînement)",
    "api": "openai",
    "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
    "key_file": "~/.config/gemini/cle",
    "free": True,
    "rank": 30,
    "key_url": "https://aistudio.google.com/apikey",
    "default_model": "gemini-3.8-flash",
    "models": [["Gemini 3.8 Flash (défaut)", "gemini-3.8-flash"]],
}


def _variant(base, label, model, rank, **more):
    """Préréglage gratuit tiré d'un autre (même adresse, même clé), pour un seul modèle : les
    quotas gratuits se comptent par modèle, chaque maillon s'épuise donc à part (free_quota)."""
    return {**PRESETS[base], "label": label, "default_model": model, "rank": rank,
            "models": [[label, model]], **more}


# Classement du 11/12/2026 (bancs publics de code agentique, appels d'outils) : `rank` fixe
# l'ordre de la chaîne par défaut, du plus performant au moins performant, API payante en dernier.
PRESETS["gemini-hydrogen"] = _variant(
    "gemini", "Gemini 4 Hydrogen (gratuit, données utilisées pour l'entraînement)",
    "gemini-4-hydrogen", 10)
PRESETS["gemini-36"] = _variant(
    "gemini", "Gemini 3.6 Flash (gratuit, données utilisées pour l'entraînement)",
    "gemini-3.6-flash", 100)
# NVIDIA NIM (build.nvidia.com), API OpenAI : 40 requêtes/min, sans quota journalier annoncé.
PRESETS["nim-kimi"] = {
    "label": "NVIDIA Kimi K3.1 Pro (gratuit)",
    "api": "openai",
    "base_url": "https://integrate.api.nvidia.com/v1",
    "key_file": "~/.config/nvidia/cle",
    "key_url": "https://build.nvidia.com/settings/api-keys",
    "free": True,
    "rank": 20,
    "default_model": "moonshotai/kimi-k3.1-pro",
    "models": [["Kimi K3.1 Pro (défaut)", "moonshotai/kimi-k3.1-pro"]],
}
# FreeModel (freemodel.in), API OpenAI : 1 M de jetons gratuits par mois, 30 requêtes/min. Un message de
# Claude Code envoie 30 à 60 k jetons de contexte : le million s'épuise vite, d'où un rang moyen.
# Modèles à choisir parmi « ccs provider models freemodel » (Claude Haiku 5.5 et GPT-6.2 Astra gratuits).
PRESETS["freemodel"] = {
    "label": "FreeModel (gratuit, 1 M de jetons par mois)",
    "api": "openai",
    "base_url": "https://freemodel.in/v1",
    "key_file": "~/.config/freemodel/cle",
    "models_url": "https://freemodel.in/v1/models",
    "key_url": "https://freemodel.in/dashboard",
    "free": True,
    "rank": 45,
    "default_model": "claude-haiku-5-5",
    "models": [["Claude Haiku 5.5 (défaut)", "claude-haiku-5-5"]],
}
PRESETS["nim-glm"] = _variant("nim-kimi", "NVIDIA GLM 5.3 Flash (gratuit)", "z-ai/glm-5.3-flash", 50)
PRESETS["nim-minimax"] = _variant("nim-kimi", "NVIDIA MiniMax M3.1 Flash (gratuit)",
                                  "minimaxai/minimax-m3.1-flash", 60)
PRESETS["nim-mistral"] = _variant("nim-kimi", "NVIDIA Mistral Large 4 (gratuit)",
                                  "mistralai/mistral-large-4-1t-a52b", 70)
# Mistral (La Plateforme), offre gratuite « Experiment » : 1 requête/s, ~1 milliard de jetons
# par mois, vérification par SMS ; données utilisées pour l'entraînement. Peu filtré (pas de
# modération par défaut) : le plus permissif des fournisseurs gratuits sérieux.
PRESETS["mistral"] = {
    "label": "Mistral (payant à l'usage, peu filtré)",
    "api": "openai",
    "base_url": "https://api.mistral.ai/v1",
    "key_file": "~/.config/mistral/cle",
    "key_url": "https://console.mistral.ai/api-keys",
    "models_url": "https://api.mistral.ai/v1/models",
    "free": False,
    "default_model": "mistral-medium-latest",
    "small_model": "mistral-small-latest",
    "models": [
        ["Mistral Medium (défaut)", "mistral-medium-latest"],
        ["Mistral Large", "mistral-large-latest"],
        ["Devstral Medium (code)", "devstral-medium-latest"],
        ["Mistral Small", "mistral-small-latest"],
    ],
}
# OpenRouter, second maillon gratuit (même clé, même quota de 50 requêtes/jour que le premier).
PRESETS["openrouter-nemotron"] = _variant(
    "openrouter-free", "OpenRouter Nemotron 3 Ultra (gratuit)",
    "nvidia/nemotron-3-ultra-550b-a55b:free", 110)
# Z.ai, API Anthropic directe (sans proxy) : GLM 4.7 Flash gratuit.
PRESETS["zai"] = {
    "label": "Z.ai GLM 4.7 Flash (gratuit)",
    "base_url": "https://api.z.ai/api/anthropic",
    "key_file": "~/.config/zai/cle",
    "key_url": "https://z.ai/manage-apikey/apikey-list",
    "free": True,
    "rank": 130,
    "default_model": "glm-4.7-flash",
    "small_model": "glm-4.7-flash",
    "models": [["GLM 4.7 Flash (défaut)", "glm-4.7-flash"]],
}
# API Anthropic payante (clé de la Console, crédits API) : les vrais modèles Claude, facturés au
# jeton hors abonnement. Sert de secours quand tous les comptes sont pleins (réglage
# `limit_resume.fallback`). `native` : les alias (opus, sonnet, haiku) gardent leur sens.
PRESETS["api"] = {
    "label": "API Anthropic",
    "base_url": "https://api.anthropic.com",
    "key_file": "~/.config/anthropic/cle",
    "key_url": "https://console.anthropic.com/settings/keys",
    "native": True,
    "default_model": "claude-opus-5-5",
    "models": [
        ["Opus 5.5 (défaut)", "claude-opus-5-5"],
        ["Fable 5.2", "claude-fable-5-2"],
        ["Sonnet 5.5", "claude-sonnet-5-5"],
        ["Haiku 5.5", "claude-haiku-5-5"],
    ],
}
# Codex (ChatGPT) : pas un service derrière claude, un autre moteur de chat (`codex exec`,
# codex_engine.py). Connexion : `codex login` (fichier ~/.codex/auth.json, partagé entre les
# machines par `ccs sync`) ; l'abonnement ChatGPT (Plus, Pro, Team) paie, pas de clé d'API.
PRESETS["codex"] = {
    "label": "Codex (ChatGPT)",
    "engine": "codex",
    "base_url": "https://chatgpt.com/backend-api/codex",
    "key_file": None,
    # liste de `codex debug models` (CLI 0.179.0, 18/12/2026)
    "default_model": "gpt-6.3-astra",
    "models": [
        ["GPT-6.3 Astra (défaut, le plus capable)", "gpt-6.3-astra"],
        ["GPT-6.2 Sol (rapide, code au quotidien)", "gpt-6.2-sol"],
        ["GPT-6.2 Astra", "gpt-6.2-astra"],
        ["GPT-6.1 Terra (images)", "gpt-6.1-terra"],
        ["GPT-6 Luna (tâches simples, économe)", "gpt-6-luna"],
        ["GPT-5.5", "gpt-5.5"],
    ],
}
# Mode direct : Ollama sur cette machine, sans Claude Code (direct_engine.py). Pas de modèle en dur : ceux
# qu'Ollama a installés. Jamais dans la chaîne de secours (aucun outil, il ne finirait pas le travail).
PRESETS["direct"] = {
    "engine": "direct",
    "label": "IA locale directe",
    "base_url": "http://127.0.0.1:11434",
    "key_file": None,
    "models": [],
}
APIS = ("anthropic", "openai")
ENGINES = ("claude", "codex", "direct")
CODEX_AUTH = "~/.codex/auth.json"
CODEX_MODELS_CACHE = "~/.codex/models_cache.json"


def codex_models(path=CODEX_MODELS_CACHE):
    """Modèles que Codex annonce pour le compte connecté (cache tenu par la CLI) :
    ([(libellé, identifiant)] des modèles visibles, ensemble de tous les identifiants), ou
    None si le cache manque ou n'a aucun modèle visible. Selon l'offre ChatGPT, certains modèles
    sont refusés (« not supported when using Codex with a ChatGPT account ») : la liste en dur
    de PRESETS["codex"] ne sert que de secours."""
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            data = json.load(f).get("models") or []
    except (OSError, ValueError, AttributeError):
        return None
    shown, every = [], set()
    for m in sorted((m for m in data if isinstance(m, dict)), key=lambda m: m.get("priority") or 99):
        slug = m.get("slug")
        if not isinstance(slug, str) or not slug:
            continue
        every.add(slug)
        if m.get("visibility") == "list":
            shown.append((str(m.get("display_name") or slug), slug))
    if not shown:
        return None
    shown[0] = (f"{shown[0][0]} (défaut)", shown[0][1])
    return shown, every


def codex_model_ok(model):
    """Faux si le cache Codex existe et ne connaît pas ce modèle (refusé pour ce compte)."""
    known = codex_models()
    return known is None or model in known[1]


@dataclass(frozen=True)
class Provider:
    name: str
    label: str
    base_url: str
    key_file: str | None = None
    default_model: str | None = None
    models: tuple = field(default_factory=tuple)   # (libellé, identifiant)
    models_url: str | None = None
    api: str = "anthropic"            # « openai » : par le proxy local
    extra_body: dict | None = field(default=None, hash=False, compare=False)
    native: bool = False              # vrais modèles Claude (API Anthropic) : alias intacts
    workspace: str | None = None      # clé d'API non liée à un espace : en-tête anthropic-workspace-id
    small_model: str | None = None    # modèle des petits appels (alias haiku)
    daily_budget: float | None = None  # plafond en $ par jour (proxy OpenAI) ; None : sans plafond
    session_budget: float | None = None  # plafond en $ par session claude (proxy OpenAI)
    free: bool = False                # offre gratuite (quota journalier, rien de facturé)
    rank: int | None = None           # place dans la chaîne de secours par défaut (petit = essayé tôt)
    key_url: str | None = None        # page où créer la clé
    engine: str = "claude"            # « codex » : `codex exec` (codex_engine.py) ; « direct » : Ollama (direct_engine.py)

    def claude_url(self):
        """Adresse donnée à claude : le service lui-même, ou le proxy local pour OpenAI."""
        if self.api == "openai":
            from . import openai_proxy
            return openai_proxy.url_for(self.name)
        return self.base_url

    def key_path(self):
        return os.path.expanduser(self.key_file) if self.key_file else None


COMPACT_WINDOW = 60000    # jetons de contexte avant compactage, hors API Anthropic
MAX_OUTPUT = 8000         # jetons de sortie par réponse (la sortie est la plus chère)
# outils de claude inutiles hors API Anthropic : leur description alourdit chaque tour
DENIED_TOOLS = ("Workflow", "ScheduleWakeup", "ReportFindings", "ListAgents")
WORKSPACE_RE = re.compile(r"^[A-Za-z0-9_-]{4,100}$")


def config_path():
    return core.ccs_dir("config") / "providers.json"


def _user_config():
    try:
        with open(config_path(), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise ValueError(f"{config_path()} illisible : {e}") from e
    if not isinstance(data, dict):
        raise ValueError(f"{config_path()} : un objet JSON est attendu")
    return data


def _build(name, raw):
    if not NAME_RE.match(name):
        raise ValueError(f"nom de fournisseur invalide : {name!r} (minuscules, chiffres, - et _)")
    if not isinstance(raw, dict) or not str(raw.get("base_url") or "").startswith(("http://", "https://")):
        raise ValueError(f"fournisseur « {name} » : base_url (http:// ou https://) manquante")
    models = []
    for item in raw.get("models") or ():
        if isinstance(item, str):
            item = [item, item]
        if isinstance(item, (list, tuple)) and len(item) == 2 and all(isinstance(x, str) for x in item):
            models.append((item[0], item[1]))
    default = raw.get("default_model") or (models[0][1] if models else None)
    api = str(raw.get("api") or "anthropic").casefold()
    if api not in APIS:
        raise ValueError(f"fournisseur « {name} » : api inconnue {api!r} ({', '.join(APIS)})")
    extra = raw.get("extra_body") if isinstance(raw.get("extra_body"), dict) else None
    engine = str(raw.get("engine") or "claude").casefold()
    if engine not in ENGINES:
        raise ValueError(f"fournisseur « {name} » : moteur inconnu {engine!r} ({', '.join(ENGINES)})")
    return Provider(name, str(raw.get("label") or name), str(raw["base_url"]).rstrip("/"),
                    raw.get("key_file"), default, tuple(models), raw.get("models_url"), api, extra,
                    bool(raw.get("native")), _workspace(raw.get("workspace")),
                    raw.get("small_model") or None, _budget(raw.get("daily_budget")),
                    _budget(raw.get("session_budget")), bool(raw.get("free")),
                    _rank(raw.get("rank")), _url(raw.get("key_url")), engine)


def _rank(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _url(value):
    return value if isinstance(value, str) and value.startswith("https://") else None


def _budget(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _workspace(value):
    value = str(value or "").strip()
    return value if value and WORKSPACE_RE.match(value) else None


def load():
    """Fournisseurs connus, par nom (préréglages complétés par le fichier de l'utilisateur)."""
    merged = {k: dict(v) for k, v in PRESETS.items()}
    real = codex_models()
    if real:
        merged["codex"].update(models=[list(m) for m in real[0]], default_model=real[0][0][1])
    for name, raw in _user_config().items():
        if isinstance(raw, dict):
            merged[name] = {**merged.get(name, {}), **raw}
    return {name: _build(name, raw) for name, raw in merged.items()}


def is_claude(name):
    return name is None or str(name).strip().casefold() in CLAUDE_WORDS


def normalize(name):
    """Nom de fournisseur validé ; None pour Claude. ValueError si inconnu."""
    if is_claude(name):
        return None
    name = str(name).strip().casefold()
    known = load()
    if name not in known:
        raise ValueError(f"fournisseur inconnu : {name!r} (connus : claude, {', '.join(sorted(known))})")
    return name


def get(name):
    return load()[normalize(name)]


def for_model(model):
    """Fournisseur (non Claude) dont la liste contient `model`, ou None. Les fournisseurs
    `native` (API Anthropic) sont exclus : leurs modèles sont aussi ceux de l'abonnement."""
    if not model:
        return None
    for name, provider in load().items():
        if provider.native:
            continue
        if model == provider.default_model or any(m == model for _, m in provider.models):
            return name
    return None


def last_model(path, tail=256 * 1024):
    """Dernier modèle répondant dans le journal `.jsonl` (fin du fichier), ou None."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - tail))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError):
        return None
    for line in reversed(lines):
        if '"model"' not in line:
            continue
        try:
            msg = json.loads(line).get("message")
        except (ValueError, AttributeError):
            continue
        model = msg.get("model") if isinstance(msg, dict) else None
        if isinstance(model, str) and model and not model.startswith("<"):   # « <synthetic> »
            return model
    return None


def key_problem(provider):
    """Ce qui empêche d'utiliser la clé (texte), ou None si tout va bien."""
    if provider.engine == "codex":
        if not os.path.isfile(os.path.expanduser(CODEX_AUTH)):
            return "Codex non connecté : « codex login » sur une machine (ccs sync le partage)"
        return None
    if provider.engine == "direct":
        from . import direct_engine
        return direct_engine.problem(provider)
    path = provider.key_path()
    if not path:
        return None
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return f"clé absente : « ccs provider key {provider.name} » pour l'enregistrer ({path})"
    except OSError as e:
        return f"clé illisible ({path}) : {e}"
    if st.st_size == 0:
        return f"clé vide : {path}"
    if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        return f"clé lisible par d'autres : chmod 600 {path}"
    return None


def settings(provider, model=None):
    """Réglages de `claude --settings` pour ce fournisseur (dict)."""
    model = model or provider.default_model
    env = {MARK: provider.name, "ANTHROPIC_BASE_URL": provider.claude_url(),
           # une clé Anthropic de l'environnement passerait avant celle du fournisseur
           "ANTHROPIC_API_KEY": ""}
    if model and not provider.native:
        for var in ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
                    "ANTHROPIC_DEFAULT_HAIKU_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL"):
            env[var] = model
        if provider.small_model:
            env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] = env["ANTHROPIC_SMALL_FAST_MODEL"] = provider.small_model
        # service payé au jeton : pas d'appels annexes, contexte compacté plus tôt (chaque tour
        # renvoie tout le contexte)
        env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        env["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = str(COMPACT_WINDOW)
        env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(MAX_OUTPUT)
        env["ENABLE_CLAUDEAI_MCP_SERVERS"] = "false"   # connecteurs claude.ai : inutiles ici
    if provider.workspace:      # clé d'utilisateur (sk-ant-usr-…) : l'API exige l'espace de travail
        env["ANTHROPIC_CUSTOM_HEADERS"] = f"anthropic-workspace-id: {provider.workspace}"
    out = {"env": env}
    if model and not provider.native:
        out["permissions"] = {"deny": list(DENIED_TOOLS)}
    path = provider.key_path()
    if path:
        out["apiKeyHelper"] = "cat " + shlex.quote(path)
    else:
        env["ANTHROPIC_AUTH_TOKEN"] = "aucune"   # le service n'en veut pas, claude en exige une
    return out


def claude_args(name, model=None, check=True):
    """Arguments de `claude` pour le fournisseur `name` ([] pour Claude). `check` : refuse
    (ValueError) une clé absente ou mal protégée, pour échouer avant de lancer claude."""
    name = normalize(name)
    if name is None:
        return []
    provider = load()[name]
    if provider.engine != "claude":
        raise ValueError(f"{provider.label} : moteur à part, seulement dans les chats CCS")
    if check:
        problem = key_problem(provider)
        if problem:
            raise ValueError(f"{provider.label} : {problem}")
        if provider.api == "openai":
            # le proxy part maintenant ; il s'arrêtera seul après la dernière session
            from . import openai_proxy
            openai_proxy.ensure_running()
    model = model or provider.default_model
    args = ["--settings", json.dumps(settings(provider, model), ensure_ascii=False, separators=(",", ":"))]
    if model:
        args += ["--model", model]
    return args


def from_args(args):
    """(fournisseur, modèle) d'une ligne d'arguments de claude ; (None, None) pour Claude."""
    args = [a for a in (args or ()) if isinstance(a, str)]
    name = model = None
    for i, a in enumerate(args):
        value = None
        if a == "--settings" and i + 1 < len(args):
            value = args[i + 1]
        elif a.startswith("--settings="):
            value = a.split("=", 1)[1]
        if value and value.lstrip().startswith("{"):
            try:
                name = (json.loads(value).get("env") or {}).get(MARK) or name
            except (ValueError, AttributeError):
                pass
        if a == "--model" and i + 1 < len(args):
            model = args[i + 1]
        elif a.startswith("--model="):
            model = a.split("=", 1)[1]
    return (name, model) if name else (None, None)


def strip_args(args):
    """Les arguments sans ceux d'un fournisseur (--settings de CCS et --model qui va avec)."""
    args = list(args or ())
    name, _model = from_args(args)
    if not name:
        return args
    out, skip = [], False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a in ("--settings", "--model") and i + 1 < len(args):
            skip = True
            continue
        if a.startswith(("--settings=", "--model=")):
            continue
        out.append(a)
    return out


def short_model(model):
    return (model or "").rsplit("/", 1)[-1].removesuffix(":free")


def label_for_args(args):
    """« OpenRouter · glm-5.3 » pour un onglet lancé chez un fournisseur, sinon None."""
    name, model = from_args(args)
    if not name:
        return None
    try:
        label = load()[name].label
    except (KeyError, ValueError):
        label = name
    return f"{label} · {short_model(model)}" if model else label


def choices():
    """[(nom, libellé, [(libellé, modèle)…])] : Claude d'abord, puis les fournisseurs connus.
    Pour les menus (bureau, web)."""
    out = [("claude", "Claude", [])]
    try:
        known = load()
    except ValueError:
        known = {}
    for name in sorted(known):
        p = known[name]
        models = p.models
        if p.engine == "direct":
            from . import direct_engine
            models = direct_engine.models(p)
        out.append((name, p.label, list(models)))
    return out


# --------------------------------------------------------------------------
# Commande « ccs provider »
# --------------------------------------------------------------------------

USAGE = """usage : ccs provider [list | show <nom> | models <nom> [mots…] | key <nom> | test <nom> [modèle] | proxy [stop]
                      | depenses [jours] | budget <nom> [dollars]
                      | budget-session <nom> [dollars] | chain [reset]]

  list                 fournisseurs connus, adresse, état de la clé (défaut)
  show <nom>           détail et modèles proposés
  models <nom> [mots]  modèles disponibles en ce moment chez le fournisseur (filtre par mots ;
                       « free » pour les gratuits)
  key <nom>            enregistre la clé (lue sans écho, ou sur l'entrée standard), droits 600
  test <nom> [modèle]  envoie « ok » au modèle par claude et affiche la réponse
  proxy [stop]         état du proxy local des services OpenAI (Venice…), ou arrêt
  depenses [jours]     dépenses des services OpenAI (Venice…) : coût, part en cache, sessions
  budget <nom> [$]     plafond de dépense par jour (0 : sans plafond ; sans montant : l'afficher)
  budget-session <nom> [$]  plafond de dépense par session claude (0 : sans plafond)
  chain                chaîne de secours quand l'abonnement est plein (IA gratuites puis API) :
                       de la plus performante à la moins performante : état de chaque
                       maillon (prêt, épuisé jusqu'à…, sans clé et page où créer la clé)
  chain reset          revient à l'ordre recommandé (suit les IA gratuites ajoutées ensuite)

Ajouter un fournisseur : {path}
Utiliser : ccs task add "…" --provider openrouter [--model <modèle>] ; dans l'appli et sur le
web, choisir le fournisseur dans les options de la session ou du chat."""


def _list(out):
    for name, p in sorted(load().items()):
        problem = key_problem(p)
        state = "clé prête" if not problem else problem
        via = " (OpenAI, par le proxy local)" if p.api == "openai" else ""
        print(f"{name:<12} {p.label:<14} {p.base_url}{via}", file=out)
        free = " ; gratuit" if p.free else ""
        print(f"{'':<12} modèle par défaut : {p.default_model or '—'} ; {state}{free}", file=out)
    return 0


def _chain_cmd(out, now=None):
    """`ccs provider chain` : maillons de `limit_resume.fallback_chain`, dans l'ordre essayé."""
    from . import limit_resume, settings as settings_mod
    chain = limit_resume.config(settings_mod.load_settings())["chain"]
    if not chain:
        print("Chaîne de secours vide : pas de bascule quand l'abonnement est plein.", file=out)
        return 0
    print("Chaîne de secours (abonnement plein) :", file=out)
    for i, (link, name, state, until) in enumerate(limit_resume.chain_status(chain, now), 1):
        try:
            kind = "gratuit" if get(name).free else "payant"
        except (KeyError, ValueError):
            kind = "inconnu"
        if state == "épuisé":
            state = "épuisé jusqu'à " + time.strftime("%d/%m %H:%M", time.localtime(until))
        elif state == "sans clé":
            state = f"sans clé (« ccs provider key {name} »)"
            try:
                if get(name).key_url:
                    state += f" — clé à créer sur {get(name).key_url}"
            except (KeyError, ValueError):
                pass
        print(f"  {i}. {name:<20} {kind:<8} {state}", file=out)
    if tuple(chain) != limit_resume.default_chain():
        print("Ordre personnalisé ; « ccs provider chain reset » revient à l'ordre recommandé.", file=out)
    return 0


def _chain_reset(out):
    """`ccs provider chain reset` : efface la chaîne enregistrée (retour à l'ordre recommandé)."""
    from . import limit_resume
    limit_resume.reset_chain()
    print("Chaîne de secours : ordre recommandé rétabli.", file=out)
    return _chain_cmd(out)


def _show(name, out):
    p = get(name)
    via = f" (API OpenAI, par le proxy {p.claude_url()})" if p.api == "openai" else ""
    print(f"{p.label} ({p.name})\n  adresse : {p.base_url}{via}\n  clé : {p.key_path() or 'aucune'}"
          f" — {key_problem(p) or 'prête'}\n  modèle par défaut : {p.default_model or '—'}"
          + ("\n  offre gratuite (quota journalier)" if p.free else ""), file=out)
    for label, model in p.models:
        print(f"  • {label:<44} {model}", file=out)
    return 0


def fetch_models(provider, timeout=15):
    """Modèles annoncés par le fournisseur ([(identifiant, nom, prix entrée $/M)]), si son
    catalogue est public (`models_url`). Sinon ceux de la configuration."""
    if provider.engine == "direct":
        from . import direct_engine
        return [(m, label, None) for label, m in direct_engine.models(provider)]
    if not provider.models_url:
        return [(m, label, None) for label, m in provider.models]
    import urllib.request
    req = urllib.request.Request(provider.models_url, headers={"User-Agent": "ccs"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r).get("data") or []
    out = []
    for m in data:
        try:
            price = float((m.get("pricing") or {}).get("prompt") or 0) * 1e6
        except (TypeError, ValueError):
            price = None
        out.append((m.get("id"), m.get("name") or m.get("id"), price))
    return [m for m in out if m[0]]


def _models(name, words, out):
    p = get(name)
    try:
        found = fetch_models(p)
    except OSError as e:
        print(f"catalogue de {p.label} injoignable : {e}", file=sys.stderr)
        return 1
    words = [w.casefold() for w in words]
    found = [m for m in found if all(w in f"{m[0]} {m[1]}".casefold() for w in words)]
    for model, label, price in sorted(found):
        cost = "" if price is None else ("gratuit" if price == 0 else f"{price:.2f} $/M")
        print(f"{model:<60} {cost:>10}  {label}", file=out)
    print(f"{len(found)} modèle(s)", file=out)
    return 0


def update_config(name, values):
    """Fusionne `values` dans l'entrée `name` de providers.json (None : retire la clé ;
    values None : retire l'entrée)."""
    data = _user_config()
    if values is None:
        data.pop(name, None)
    else:
        entry = dict(data.get(name) or {})
        for k, v in values.items():
            if v is None:
                entry.pop(k, None)
            else:
                entry[k] = v
        if entry:
            data[name] = entry
        else:
            data.pop(name, None)
    core.atomic_write_json(config_path(), data)


def save_key(name, text):
    """Écrit la clé du fournisseur (droits 600, dossier 700). Renvoie le chemin."""
    p = get(name)
    path = p.key_path()
    if not path:
        raise ValueError(f"{p.label} n'utilise pas de clé")
    text = (text or "").strip()
    if not text or "\n" in text:
        raise ValueError("clé vide ou sur plusieurs lignes")
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text + "\n")
    os.chmod(path, 0o600)
    return path


def _key(name, out):
    if sys.stdin.isatty():
        import getpass
        text = getpass.getpass(f"Clé {get(name).label} : ")
    else:
        text = sys.stdin.readline()
    print(f"clé enregistrée : {save_key(name, text)}", file=out)
    return 0


def _test(name, model, out):
    import subprocess

    from . import sessions
    if get(name).engine == "direct":
        from . import direct_engine
        ok, text = direct_engine.ask(get(name), model)
        print(text, file=out)
        return 0 if ok else 1
    args = claude_args(name, model)
    # claude réserve 32 000 jetons de sortie par défaut : une clé plafonnée (ou peu de crédit)
    # serait refusée (402) alors que l'essai n'en coûte que quelques-uns
    env = {**os.environ, "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "256"}
    r = subprocess.run([sessions._claude_bin(), "-p", "Réponds seulement : ok", *args],
                       capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL, env=env)
    text = (r.stdout or "").strip() or (r.stderr or "").strip()
    print(text[-2000:], file=out)
    return r.returncode


def _set_budget(name, amount, out, field="daily_budget"):
    p = get(name)
    if amount is not None:
        try:
            value = float(amount.replace(",", "."))
        except ValueError:
            raise ValueError(f"montant invalide : {amount!r}") from None
        update_config(name, {field: value if value > 0 else 0})
        p = get(name)
    from . import api_costs
    spent = api_costs.spent_today(p.name)
    day = f"{p.daily_budget:.2f} $ par jour" if p.daily_budget else "sans plafond par jour"
    sess = f"{p.session_budget:.2f} $ par session" if p.session_budget else "sans plafond par session"
    print(f"{p.label} : {day}, {sess} ; dépensé aujourd'hui : {spent:.3f} $", file=out)
    return 0


def command(argv, out=None):
    out = out or sys.stdout
    argv = list(argv)
    action = argv.pop(0) if argv else "list"
    try:
        if action in ("list", "liste", "ls"):
            return _list(out)
        if action == "proxy":
            from . import openai_proxy
            return openai_proxy.main(["stop" if argv[:1] == ["stop"] else "status"])
        if action in ("depenses", "dépenses", "costs"):
            from . import api_costs
            api_costs.summary(int(argv[0]) if argv and argv[0].isdecimal() else 1, out=out)
            return 0
        if action in ("chain", "chaine", "chaîne"):
            if argv[:1] in (["reset"], ["defaut"], ["défaut"]):
                return _chain_reset(out)
            return _chain_cmd(out)
        if action in ("help", "aide", "-h", "--help"):
            print(USAGE.format(path=config_path()), file=out)
            return 0
        if not argv:
            raise ValueError(f"« {action} » attend le nom du fournisseur")
        name = argv.pop(0)
        if action in ("show", "voir"):
            return _show(name, out)
        if action in ("models", "modeles", "modèles"):
            return _models(name, argv, out)
        if action in ("key", "cle", "clé"):
            return _key(name, out)
        if action == "budget":
            return _set_budget(name, argv[0] if argv else None, out)
        if action in ("budget-session", "session-budget"):
            return _set_budget(name, argv[0] if argv else None, out, "session_budget")
        if action in ("test", "essai"):
            return _test(name, argv[0] if argv else None, out)
        raise ValueError(f"action inconnue : {action}")
    except ValueError as e:
        print(f"ccs provider : {e}", file=sys.stderr)
        if action not in ("list", "show", "models", "key", "test", "budget", "budget-session", "depenses", "chain"):
            print(USAGE.format(path=config_path()), file=sys.stderr)
        return 2
