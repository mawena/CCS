using System.Globalization;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace CcsNatif.Core;

/// <summary>Un bouton de notification : libellé et arguments renvoyés à l'application au clic.</summary>
public sealed record BoutonNotif(string Libelle, IReadOnlyDictionary<string, string> Args);

/// <summary>
/// Une notification à montrer. « Cle » l'identifie (une notification de même clé remplace la précédente,
/// et « Retirer » la supprime). « Args » est renvoyé quand on clique sur la notification elle-même ;
/// la clé « action » dit quoi faire (voir <see cref="Veilleur"/>).
/// </summary>
public sealed record Notif(string Cle, string Type, string Titre, string Texte,
    IReadOnlyDictionary<string, string> Args, IReadOnlyList<BoutonNotif> Boutons);

public abstract record ActionNotif;
public sealed record Afficher(Notif Notif) : ActionNotif;
public sealed record Retirer(string Cle) : ActionNotif;

/// <summary>Valeurs de « action » dans les arguments des notifications.</summary>
public static class ActionsNotif
{
    public const string Ouvrir = "ouvrir";               // ramène la fenêtre, ouvre le chat « chat_id » s'il y en a un
    public const string Repondre = "repondre";           // chat.answer : « chat_id », « request_id », « decision »
    public const string RootRepondre = "root.repondre";  // demande le mot de passe root dans l'application
    public const string RootRefuser = "root.refuser";    // root.answer avec cancel
}

/// <summary>
/// Décide des notifications à partir des événements du serveur, comme le « Veilleur » de l'appli Android :
/// fin de tour d'un chat, autorisation ou question en attente, demande de mot de passe root. Sans interface.
/// Les chats affichés à l'écran (fenêtre au premier plan) ne notifient pas.
/// </summary>
public sealed class Veilleur
{
    private static readonly HashSet<string> Travail = new() { "busy", "permission" };

    private sealed class Suivi
    {
        public string Etat = "idle";
        public bool Interrompu;
        public string DernierTexte = "";
        public readonly HashSet<string> Attentes = new();
    }

    private readonly Dictionary<string, Suivi> _chats = new();

    /// <summary>Vrai si le chat est celui que l'utilisateur regarde (fenêtre active) : pas de notification.</summary>
    public Func<string, bool> EstAffiche { get; set; } = _ => false;

    public static string CleFin(string chat) => "fin:" + chat;
    public static string CleAttente(string chat, string requete) => "perm:" + chat + ":" + requete;
    public static string CleRoot(string id) => "root:" + id;

    /// <summary>État lu dans « chat.list » ou « chat.attach » : fait foi, sans notification.</summary>
    public void Connaitre(string chatId, string etat)
    {
        if (chatId.Length == 0) return;
        De(chatId).Etat = etat.Length > 0 ? etat : "idle";
    }

    /// <summary>Chats fermés dans le pont : leurs notifications partent.</summary>
    public List<ActionNotif> GarderSeulement(IReadOnlyCollection<string> ouverts)
    {
        var res = new List<ActionNotif>();
        foreach (var id in _chats.Keys.Where(k => !ouverts.Contains(k)).ToList())
        {
            res.Add(new Retirer(CleFin(id)));
            res.AddRange(_chats[id].Attentes.Select(r => (ActionNotif)new Retirer(CleAttente(id, r))));
            _chats.Remove(id);
        }
        return res;
    }

    /// <summary>Le chat vient d'être affiché : ses notifications n'ont plus d'objet.</summary>
    public List<ActionNotif> Affiche(string chatId)
    {
        var res = new List<ActionNotif>();
        if (chatId.Length == 0 || !_chats.TryGetValue(chatId, out var s)) return res;
        res.Add(new Retirer(CleFin(chatId)));
        return res;
    }

    private Suivi De(string chatId)
    {
        if (!_chats.TryGetValue(chatId, out var s)) _chats[chatId] = s = new Suivi();
        return s;
    }

    /// <summary>Un événement poussé par le serveur (« chat.event », « root.ask »…). Rend ce qu'il faut faire.</summary>
    public List<ActionNotif> Recevoir(string nom, JsonObject donnees)
    {
        return nom switch
        {
            "chat.event" => Chat(donnees.Texte("chat_id"), donnees.Objet("event"), false),
            "root.ask" => RootDemande(donnees),
            "root.resolved" => Un(new Retirer(CleRoot(donnees.Texte("id")))),
            _ => new List<ActionNotif>(),
        };
    }

    /// <summary>Événement rejoué à un rattachement : renseigne l'état sans rien annoncer.</summary>
    public List<ActionNotif> Rejouer(string chatId, JsonObject? ev) => Chat(chatId, ev, true);

    private static List<ActionNotif> Un(ActionNotif a) => new() { a };

    private List<ActionNotif> RootDemande(JsonObject d)
    {
        var id = d.Texte("id");
        if (id.Length == 0) return new List<ActionNotif>();
        var machine = d.Texte("machine", "Une machine");
        if (machine.Length == 0) machine = "Une machine";
        var cmd = d.Texte("command");
        var erreur = d.Texte("error");
        var texte = machine + (cmd.Length > 0 ? " veut lancer : " + Court(cmd, 160) : " demande les droits administrateur.");
        if (erreur.Length > 0) texte = erreur + " " + texte;
        var args = Args(ActionsNotif.Ouvrir);
        return Un(new Afficher(new Notif(CleRoot(id), "root", "Mot de passe root demandé", texte, args, new[]
        {
            new BoutonNotif("Répondre", Args(ActionsNotif.RootRepondre, ("request_id", id))),
            new BoutonNotif("Refuser", Args(ActionsNotif.RootRefuser, ("request_id", id))),
        })));
    }

    private List<ActionNotif> Chat(string chatId, JsonObject? ev, bool silencieux)
    {
        var res = new List<ActionNotif>();
        if (chatId.Length == 0 || ev == null) return res;
        var s = De(chatId);
        var vu = silencieux || EstAffiche(chatId);
        switch (ev.Texte("type"))
        {
            case "StateChanged":
                {
                    var avant = s.Etat;
                    var etat = ev.Texte("state");
                    s.Etat = etat;
                    if (etat == "idle" && Travail.Contains(avant))
                    {
                        if (!s.Interrompu && !vu)
                            res.Add(new Afficher(new Notif(CleFin(chatId), "fin", "Tâche terminée", Resumer(s.DernierTexte),
                                Args(ActionsNotif.Ouvrir, ("chat_id", chatId)), Array.Empty<BoutonNotif>())));
                        s.Interrompu = false;
                        res.AddRange(RetirerAttentes(chatId, s));
                    }
                    else if (etat == "busy" && !Travail.Contains(avant))
                    {
                        s.Interrompu = false;
                        s.DernierTexte = "";
                        res.Add(new Retirer(CleFin(chatId)));
                    }
                    else if (etat is "stopped" or "suspended")
                    {
                        res.AddRange(RetirerAttentes(chatId, s));
                    }
                    break;
                }
            case "AssistantText":
                if (ev.Texte("parent_id").Length == 0 && ev.Texte("text").Trim().Length > 0) s.DernierTexte = ev.Texte("text");
                break;
            case "TurnResult":
                if (ev.Bool("interrupted")) s.Interrompu = true;
                if (ev.Texte("text").Trim().Length > 0) s.DernierTexte = ev.Texte("text");
                break;
            case "PermissionRequest":
                {
                    var req = ev.Texte("request_id");
                    if (req.Length == 0) break;
                    s.Attentes.Add(req);
                    if (vu) break;
                    var question = ev.Texte("tool_name") == "AskUserQuestion";
                    var quoi = ev.Texte("display_name");
                    if (quoi.Length == 0) quoi = ev.Texte("tool_name", "Un outil");
                    var desc = ev.Texte("description");
                    var texte = question ? "Claude te pose une question." : desc.Length > 0 ? quoi + " : " + Court(desc, 200) : quoi;
                    var boutons = question
                        ? Array.Empty<BoutonNotif>()
                        : new[]
                        {
                            new BoutonNotif("Autoriser", Args(ActionsNotif.Repondre, ("chat_id", chatId), ("request_id", req), ("decision", "allow"))),
                            new BoutonNotif("Refuser", Args(ActionsNotif.Repondre, ("chat_id", chatId), ("request_id", req), ("decision", "deny"))),
                        };
                    res.Add(new Afficher(new Notif(CleAttente(chatId, req), "autorisation",
                        question ? "Question de Claude" : "Autorisation demandée", texte,
                        Args(ActionsNotif.Ouvrir, ("chat_id", chatId)), boutons)));
                    break;
                }
            case "PermissionSettled":
                {
                    var req = ev.Texte("request_id");
                    if (s.Attentes.Remove(req) || !silencieux) res.Add(new Retirer(CleAttente(chatId, req)));
                    break;
                }
            case "ProcessExited":
                s.Etat = "stopped";
                res.AddRange(RetirerAttentes(chatId, s));
                break;
        }
        return res;
    }

    private static List<ActionNotif> RetirerAttentes(string chatId, Suivi s)
    {
        var res = s.Attentes.Select(r => (ActionNotif)new Retirer(CleAttente(chatId, r))).ToList();
        s.Attentes.Clear();
        return res;
    }

    // ---- textes -------------------------------------------------------------------------------------

    /// <summary>Fin de la réponse de Claude sur une ligne, sans marques markdown, pour le corps de la notification.</summary>
    public static string Resumer(string texte)
    {
        var t = Regex.Replace(texte ?? "", "[`*_#>]+", "");
        t = Regex.Replace(t, @"\s+", " ").Trim();
        return t.Length == 0 ? "Prêt pour la suite." : Court(t, 300);
    }

    public static string Court(string t, int max) => t.Length <= max ? t : t[..(max - 1)].TrimEnd() + "…";

    private static IReadOnlyDictionary<string, string> Args(string action, params (string, string)[] autres)
    {
        var d = new Dictionary<string, string> { ["action"] = action };
        foreach (var (k, v) in autres) d[k] = v;
        return d;
    }
}

/// <summary>Alertes que le serveur ne pousse pas en direct : budget OpenAI, limites Codex, connexions. Elles sont relevées
/// à intervalle régulier ; chaque alerte n'est annoncée qu'une fois (« deja » garde les clés vues).</summary>
public static class AlertesRelevees
{
    public static readonly double[] SeuilsBudget = { 80, 100 };
    public const double SeuilCodex = 90;

    /// <summary>Budget mensuel franchi (80 % puis 100 %) et limite Codex au-dessus de 90 %.</summary>
    public static List<Notif> Budget(UsageOpenAi? u, DateTime maintenant, ISet<string> deja)
    {
        var res = new List<Notif>();
        if (u == null) return res;
        var mois = maintenant.ToString("yyyy-MM", CultureInfo.InvariantCulture);
        var args = new Dictionary<string, string> { ["action"] = ActionsNotif.Ouvrir };
        if (u.BudgetPourcent is double pct && u.Budget is double budget && budget > 0)
        {
            foreach (var seuil in SeuilsBudget.Where(s => pct >= s))
            {
                var cle = $"budget:{mois}:{seuil:0}";
                if (!deja.Add(cle)) continue;
                var depense = u.DepensesMois ?? 0;
                res.Add(new Notif(cle, "budget", seuil >= 100 ? "Budget OpenAI dépassé" : "Budget OpenAI : " + seuil.ToString("0") + " %",
                    string.Create(CultureInfo.InvariantCulture, $"{depense:0.00} $ dépensés ce mois sur {budget:0.00} $ ({pct:0} %)."),
                    args, Array.Empty<BoutonNotif>()));
            }
        }
        foreach (var l in u.Limites)
        {
            if (l.Pourcent is not double p || p < SeuilCodex || l.Remise <= 0) continue;
            var cle = $"codex:{l.Nom}:{(long)l.Remise}";
            if (!deja.Add(cle)) continue;
            var quand = DateTimeOffset.FromUnixTimeSeconds((long)l.Remise).ToLocalTime().ToString("dd/MM HH:mm", CultureInfo.InvariantCulture);
            res.Add(new Notif(cle, "budget", "Limite Codex presque atteinte",
                $"Limite « {l.Nom} » utilisée à {Math.Round(p):0} %, remise à zéro le {quand}.", args, Array.Empty<BoutonNotif>()));
        }
        return res;
    }

    /// <summary>Alertes du tableau des connexions (niveau « warn » ou « error »), une fois par jour et par texte.</summary>
    public static List<Notif> Connexions(TableauConnexions? t, DateTime maintenant, ISet<string> deja)
    {
        var res = new List<Notif>();
        if (t == null) return res;
        var jour = maintenant.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
        var args = new Dictionary<string, string> { ["action"] = ActionsNotif.Ouvrir };
        foreach (var a in t.Alertes)
        {
            if (a.Niveau is not ("warn" or "error") || a.Texte.Length == 0) continue;
            var cle = $"connexion:{jour}:{a.Texte}";
            if (!deja.Add(cle)) continue;
            res.Add(new Notif(cle, "connexion", a.Niveau == "error" ? "Connexion en échec" : "Connexion à surveiller",
                Veilleur.Court(a.Texte, 300), args, Array.Empty<BoutonNotif>()));
        }
        return res;
    }
}
