using System.Text.Json.Nodes;
using CcsNatif.Core;
using Xunit;

namespace CcsNatif.Tests;

public class NotificationsTests
{
    private static JsonObject Ev(string chat, string type, params (string, object)[] champs)
    {
        var e = new JsonObject { ["type"] = type };
        foreach (var (k, v) in champs) e[k] = System.Text.Json.JsonSerializer.SerializeToNode(v);
        return new JsonObject { ["chat_id"] = chat, ["seq"] = 1, ["event"] = e };
    }

    private static List<Notif> Affichees(IEnumerable<ActionNotif> a) => a.OfType<Afficher>().Select(x => x.Notif).ToList();

    [Fact]
    public void Fin_de_tache_apres_un_travail()
    {
        var v = new Veilleur();
        v.Recevoir("chat.event", Ev("c1", "StateChanged", ("state", "busy")));
        v.Recevoir("chat.event", Ev("c1", "AssistantText", ("msg_id", "m"), ("text", "J'ai **corrigé** le bug.")));
        var n = Assert.Single(Affichees(v.Recevoir("chat.event", Ev("c1", "StateChanged", ("state", "idle")))));
        Assert.Equal("fin", n.Type);
        Assert.Equal("J'ai corrigé le bug.", n.Texte);
        Assert.Equal("c1", n.Args["chat_id"]);
        Assert.Equal(ActionsNotif.Ouvrir, n.Args["action"]);
    }

    [Fact]
    public void Pas_de_notification_si_chat_affiche_ou_interrompu()
    {
        var v = new Veilleur { EstAffiche = id => id == "c1" };
        v.Recevoir("chat.event", Ev("c1", "StateChanged", ("state", "busy")));
        Assert.Empty(Affichees(v.Recevoir("chat.event", Ev("c1", "StateChanged", ("state", "idle")))));

        v.Recevoir("chat.event", Ev("c2", "StateChanged", ("state", "busy")));
        v.Recevoir("chat.event", Ev("c2", "TurnResult", ("ok", false), ("interrupted", true), ("text", "")));
        Assert.Empty(Affichees(v.Recevoir("chat.event", Ev("c2", "StateChanged", ("state", "idle")))));
    }

    [Fact]
    public void Une_reponse_de_sous_agent_ne_devient_pas_le_resume()
    {
        var v = new Veilleur();
        v.Recevoir("chat.event", Ev("c", "StateChanged", ("state", "busy")));
        v.Recevoir("chat.event", Ev("c", "AssistantText", ("text", "Résultat final.")));
        v.Recevoir("chat.event", Ev("c", "AssistantText", ("text", "bruit"), ("parent_id", "t1")));
        var n = Assert.Single(Affichees(v.Recevoir("chat.event", Ev("c", "StateChanged", ("state", "idle")))));
        Assert.Equal("Résultat final.", n.Texte);
    }

    [Fact]
    public void Etat_connu_par_la_liste_sans_alerte()
    {
        var v = new Veilleur();
        v.Connaitre("c", "idle");
        Assert.Empty(v.Recevoir("chat.event", Ev("c", "StateChanged", ("state", "idle"))));
    }

    [Fact]
    public void Autorisation_avec_boutons_puis_retrait()
    {
        var v = new Veilleur();
        var n = Assert.Single(Affichees(v.Recevoir("chat.event", Ev("c", "PermissionRequest",
            ("request_id", "r1"), ("tool_name", "Bash"), ("display_name", "Commande"), ("description", "ls -la")))));
        Assert.Equal("autorisation", n.Type);
        Assert.Equal("Commande : ls -la", n.Texte);
        Assert.Equal(2, n.Boutons.Count);
        Assert.Equal("allow", n.Boutons[0].Args["decision"]);
        Assert.Equal("r1", n.Boutons[0].Args["request_id"]);
        Assert.Equal("deny", n.Boutons[1].Args["decision"]);

        var r = Assert.Single(v.Recevoir("chat.event", Ev("c", "PermissionSettled", ("request_id", "r1"), ("decision", "allow"))).OfType<Retirer>());
        Assert.Equal(n.Cle, r.Cle);
    }

    [Fact]
    public void Question_sans_boutons_d_autorisation()
    {
        var v = new Veilleur();
        var n = Assert.Single(Affichees(v.Recevoir("chat.event", Ev("c", "PermissionRequest",
            ("request_id", "r"), ("tool_name", "AskUserQuestion")))));
        Assert.Empty(n.Boutons);
        Assert.Equal("Question de Claude", n.Titre);
    }

    [Fact]
    public void Fin_du_travail_retire_les_attentes()
    {
        var v = new Veilleur();
        v.Recevoir("chat.event", Ev("c", "StateChanged", ("state", "busy")));
        v.Recevoir("chat.event", Ev("c", "PermissionRequest", ("request_id", "r"), ("tool_name", "Bash")));
        var a = v.Recevoir("chat.event", Ev("c", "StateChanged", ("state", "idle")));
        Assert.Contains(a.OfType<Retirer>(), x => x.Cle == Veilleur.CleAttente("c", "r"));
    }

    [Fact]
    public void Rejeu_silencieux()
    {
        var v = new Veilleur();
        var e = Ev("c", "PermissionRequest", ("request_id", "r"), ("tool_name", "Bash")).Objet("event");
        Assert.Empty(Affichees(v.Rejouer("c", e)));
    }

    [Fact]
    public void Demande_root_avec_boutons()
    {
        var v = new Veilleur();
        var d = new JsonObject { ["id"] = "x1", ["machine"] = "vps", ["command"] = "apt update" };
        var n = Assert.Single(Affichees(v.Recevoir("root.ask", d)));
        Assert.Equal("root", n.Type);
        Assert.Contains("vps", n.Texte);
        Assert.Contains("apt update", n.Texte);
        Assert.Equal(ActionsNotif.RootRepondre, n.Boutons[0].Args["action"]);
        Assert.Equal("x1", n.Boutons[0].Args["request_id"]);
        Assert.Equal(ActionsNotif.RootRefuser, n.Boutons[1].Args["action"]);

        var r = Assert.Single(v.Recevoir("root.resolved", new JsonObject { ["id"] = "x1", ["ok"] = true }).OfType<Retirer>());
        Assert.Equal(n.Cle, r.Cle);
        Assert.Empty(v.Recevoir("root.ask", new JsonObject()));
    }

    [Fact]
    public void Evenements_inconnus_ignores()
    {
        Assert.Empty(new Veilleur().Recevoir("audio", new JsonObject()));
        Assert.Empty(new Veilleur().Recevoir("chat.event", new JsonObject()));
    }

    [Fact]
    public void Garder_seulement_retire_les_chats_fermes()
    {
        var v = new Veilleur();
        v.Connaitre("a", "idle");
        v.Connaitre("b", "idle");
        var a = v.GarderSeulement(new[] { "a" });
        Assert.Contains(a.OfType<Retirer>(), x => x.Cle == Veilleur.CleFin("b"));
    }

    [Fact]
    public void Resumer_nettoie_et_coupe()
    {
        Assert.Equal("Prêt pour la suite.", Veilleur.Resumer("   "));
        Assert.Equal("a b", Veilleur.Resumer("`a`\n\n**b**"));
        var long_ = Veilleur.Resumer(new string('x', 500));
        Assert.Equal(300, long_.Length);
        Assert.EndsWith("…", long_);
    }

    private static UsageOpenAi Usage(double? pct, double budget = 100, double depense = 0, params LimiteCodex[] limites) =>
        new(0, 0, 0, limites.ToList(), true, depense, null, "", 0, budget, pct);

    [Fact]
    public void Budget_alerte_a_80_puis_100_une_seule_fois()
    {
        var deja = new HashSet<string>();
        var maintenant = new DateTime(2026, 12, 18);
        Assert.Empty(AlertesRelevees.Budget(Usage(50), maintenant, deja));
        var a = Assert.Single(AlertesRelevees.Budget(Usage(85, 100, 85), maintenant, deja));
        Assert.Contains("80", a.Titre);
        Assert.Empty(AlertesRelevees.Budget(Usage(85, 100, 85), maintenant, deja));
        var b = Assert.Single(AlertesRelevees.Budget(Usage(120, 100, 120), maintenant, deja));
        Assert.Equal("Budget OpenAI dépassé", b.Titre);
        // nouveau mois : de nouveau annoncé
        Assert.Equal(2, AlertesRelevees.Budget(Usage(120, 100, 120), new DateTime(2027, 1, 2), deja).Count);
    }

    [Fact]
    public void Limite_codex_au_dessus_de_90()
    {
        var deja = new HashSet<string>();
        var u = Usage(null, 0, 0, new LimiteCodex("5 h", 95, 1800000000), new LimiteCodex("semaine", 40, 1800000000));
        var a = Assert.Single(AlertesRelevees.Budget(u, DateTime.Now, deja));
        Assert.Equal("Limite Codex presque atteinte", a.Titre);
        Assert.Empty(AlertesRelevees.Budget(u, DateTime.Now, deja));
        Assert.Empty(AlertesRelevees.Budget(null, DateTime.Now, deja));
    }

    [Fact]
    public void Alertes_de_connexion_warn_et_error_une_fois_par_jour()
    {
        var t = new TableauConnexions(0, new List<string>(), new List<LigneConnexion>(), new List<MachineInjoignable>(),
            new List<AlerteConnexion> { new("error", "vps : Claude morte"), new("info", "rien"), new("warn", "pc : expire dans 2 j") });
        var deja = new HashSet<string>();
        var jour = new DateTime(2026, 12, 18);
        var a = AlertesRelevees.Connexions(t, jour, deja);
        Assert.Equal(2, a.Count);
        Assert.Equal("Connexion en échec", a[0].Titre);
        Assert.Empty(AlertesRelevees.Connexions(t, jour, deja));
        Assert.Equal(2, AlertesRelevees.Connexions(t, jour.AddDays(1), deja).Count);
    }
}
