using System.Text.Json.Nodes;
using CcsNatif.Core;
using Xunit;

namespace CcsNatif.Tests;

public class AdresseTests
{
    [Theory]
    [InlineData("ccs.exemple.fr", "https://ccs.exemple.fr")]
    [InlineData("  https://ccs.exemple.fr/ ", "https://ccs.exemple.fr")]
    [InlineData("http://10.0.0.2:8080/ccs/", "http://10.0.0.2:8080/ccs")]
    [InlineData("https://hote/ccs?x=1#f", "https://hote/ccs")]
    public void Normaliser_accepte(string entree, string attendu) =>
        Assert.Equal(attendu, Adresse.Normaliser(entree));

    [Theory]
    [InlineData("")]
    [InlineData("   ")]
    [InlineData("ftp://hote")]
    [InlineData("https://u:p@hote")]
    [InlineData("deux mots")]
    public void Normaliser_refuse(string entree) => Assert.Null(Adresse.Normaliser(entree));

    [Fact]
    public void Api_garde_le_prefixe() =>
        Assert.Equal("https://hote/ccs/api/pair", Adresse.Api("hote/ccs/", "api/pair").ToString());

    [Fact]
    public void Ws_passe_en_wss_avec_protocole() =>
        Assert.Equal("wss://ccs.mawena.cloud/api/ws?protocol=1", Adresse.Ws(Adresse.ParDefaut).ToString());

    [Fact]
    public void Ws_http_donne_ws_et_machine()
    {
        var u = Adresse.Ws("http://localhost:8080", "pc bureau");
        Assert.Equal("ws", u.Scheme);
        Assert.Contains("protocol=1", u.Query);
        Assert.Contains("machine=pc%20bureau", u.Query);
    }
}

public class CodecRpcTests
{
    [Fact]
    public void Requete_contient_id_methode_params()
    {
        var o = JsonNode.Parse(CodecRpc.Requete(7, "accounts.cards"))!;
        Assert.Equal(7, (long)o["id"]!);
        Assert.Equal("accounts.cards", (string)o["method"]!);
        Assert.NotNull(o["params"] as JsonObject);
    }

    [Fact]
    public void Requete_garde_les_parametres()
    {
        var o = JsonNode.Parse(CodecRpc.Requete(1, "files.list", new JsonObject { ["root"] = "/home" }))!;
        Assert.Equal("/home", o["params"].Texte("root"));
    }

    [Fact]
    public void Decoder_resultat()
    {
        var m = Assert.IsType<RpcResultat>(CodecRpc.Decoder("{\"id\":3,\"result\":{\"ok\":true}}"));
        Assert.Equal(3, m.Id);
        Assert.True(m.Valeur.Bool("ok"));
    }

    [Fact]
    public void Decoder_resultat_nul_donne_objet_vide()
    {
        var m = Assert.IsType<RpcResultat>(CodecRpc.Decoder("{\"id\":4,\"result\":null}"));
        Assert.IsType<JsonObject>(m.Valeur);
    }

    [Fact]
    public void Decoder_erreur()
    {
        var m = Assert.IsType<RpcEchec>(CodecRpc.Decoder("{\"id\":5,\"error\":{\"code\":\"introuvable\",\"message\":\"Absent.\"}}"));
        Assert.Equal(5, m.Id);
        Assert.Equal("introuvable", m.Code);
        Assert.Equal("Absent.", m.Message);
    }

    [Fact]
    public void Decoder_evenement()
    {
        var m = Assert.IsType<RpcEvenement>(CodecRpc.Decoder("{\"event\":\"chat.event\",\"data\":{\"chat_id\":\"c1\"}}"));
        Assert.Equal("chat.event", m.Nom);
        Assert.Equal("c1", m.Donnees.Texte("chat_id"));
    }

    [Theory]
    [InlineData("pas du json")]
    [InlineData("[1,2]")]
    [InlineData("{\"result\":1}")]
    public void Decoder_ignore_ce_qui_n_est_pas_compris(string trame) => Assert.Null(CodecRpc.Decoder(trame));
}

public class ReponseConnexionTests
{
    [Fact]
    public void Ok_avec_jeton()
    {
        var r = ApiHttp.LireReponse(200, "{\"status\":\"ok\",\"user\":\"charles\",\"token\":\"abc\"}");
        Assert.Equal("ok", r.Status);
        Assert.Equal("abc", r.Jeton);
        Assert.Equal("charles", r.Utilisateur);
    }

    [Fact]
    public void Enrolement()
    {
        var r = ApiHttp.LireReponse(200, "{\"status\":\"enroll\",\"pending\":\"p1\",\"secret\":\"JBSWY3DP\"}");
        Assert.Equal("enroll", r.Status);
        Assert.Equal("p1", r.EnAttente);
        Assert.Equal("JBSWY3DP", r.Secret);
    }

    [Fact]
    public void Bloque_donne_le_delai()
    {
        var r = ApiHttp.LireReponse(200, "{\"status\":\"blocked\",\"retry_after\":42.5}");
        Assert.Equal(42.5, r.RetourApres);
    }

    [Fact]
    public void Codes_http()
    {
        Assert.Equal("refused", ApiHttp.LireReponse(401, "").Status);
        Assert.Equal("error", ApiHttp.LireReponse(503, "").Status);
        Assert.Equal("error", ApiHttp.LireReponse(200, "pas json").Status);
    }
}

public class TravauxTests
{
    private static JsonObject Reponse() => (JsonObject)JsonNode.Parse("""
        {"state":"busy","engine":"claude","model":"opus","cost_usd":0.5,"agents":[
          {"id":"a","name":"Fouiller","type":"Explore","state":"done","duration":75,"steps":3,"children":[
            {"id":"b","name":"Lire","state":"running","duration":5,"steps":1,"last":"Read · x.py","children":[]}]},
          {"id":"c","name":"Tests","state":"failed","duration":3700,"background":true}]}
        """)!;

    [Fact]
    public void Aplatir_en_ordre_prefixe_avec_profondeur()
    {
        var n = Travaux.Aplatir(Reponse());
        Assert.Equal(new[] { "a", "b", "c" }, n.Select(x => x.Id));
        Assert.Equal(new[] { 1, 2, 1 }, n.Select(x => x.Profondeur));
        Assert.Equal("Read · x.py", n[1].Derniere);
        Assert.True(n[2].DeFond);
    }

    [Theory]
    [InlineData(42, "42 s")]
    [InlineData(185, "3 min 05")]
    [InlineData(3720, "1 h 02")]
    [InlineData(-1, "")]
    public void Duree_lisible(double s, string attendu) => Assert.Equal(attendu, Travaux.Duree(s));

    [Fact]
    public void Faits_et_conversation()
    {
        var r = Reponse();
        var n = Travaux.Aplatir(r);
        Assert.Equal("terminé · 1 min 15 · 3 étapes", Travaux.Faits(n[0]));
        Assert.Equal("échoué · 1 h 01 · de fond", Travaux.Faits(n[2]));
        Assert.Equal("travaille · opus · 0.50 $ depuis l'ouverture · 3 sous-agents, 1 en cours", Travaux.FaitsConversation(r, n));
        Assert.Equal("aucun sous-agent", Travaux.FaitsConversation(new JsonObject(), new()).Split(" · ").Last());
    }
}

public class ConnexionsTests
{
    private const string Exemple = """
    {"board":{"at":1000,"providers":["OpenAI"],"alerts":[{"level":"warn","machine":"pc","kind":"claude-exp","text":"pc : expire"}],
     "machines":[{"id":"vps","claude":{"state":"ok","account":"a@b.c","expires":null},"codex":{"state":"ok","refreshed":null},
                  "keys":{"OpenAI":true},"profiles":2},
                 {"id":"pc","claude":{"state":"dead","account":"","expires":null},"codex":{"state":"absent","refreshed":null},
                  "keys":{"OpenAI":false},"profiles":0}],
     "unreachable":[{"id":"portable","why":"machine injoignable"}]}}
    """;

    [Fact]
    public void Lire_rend_null_sans_releve() => Assert.Null(Connexions.Lire(JsonNode.Parse("""{"board":null}""")));

    [Fact]
    public void Lire_decode_le_tableau()
    {
        var t = Connexions.Lire(JsonNode.Parse(Exemple));
        Assert.NotNull(t);
        Assert.Equal("OpenAI", Assert.Single(t!.Fournisseurs));
        Assert.Equal(2, t.Lignes.Count);
        Assert.Equal("ok", t.Lignes[0].Claude.Etat);
        Assert.Equal("a@b.c", t.Lignes[0].Claude.Detail);
        Assert.Equal("ok", t.Lignes[0].Cles[0].Etat);
        Assert.Equal("dead", t.Lignes[1].Claude.Etat);
        Assert.Equal("absent", t.Lignes[1].Cles[0].Etat);
        Assert.Single(t.Injoignables);
        Assert.Equal("warn", t.Alertes[0].Niveau);
    }

    [Fact]
    public void Libelles()
    {
        Assert.Equal("connecté", Connexions.Etat("ok"));
        Assert.Equal("morte", Connexions.Etat("dead"));
        Assert.Equal("expire dans 5 j", Connexions.Expiration(5 * 86400, 0));
        Assert.Equal("expirée", Connexions.Expiration(1, 3 * 86400));
        Assert.Equal("", Connexions.Expiration(0, 100));
        Assert.Equal("il y a 5 min", Connexions.Anciennete(1000, 1300));
        Assert.Equal("il y a 2 h", Connexions.Anciennete(1000, 1000 + 7200));
    }
}

public class OpenAiTests
{
    private const string Exemple = """
    {"month":"2026-12",
     "codex":{"today":{"input":1,"cached":0,"output":2,"total":183000},"month":{"total":4200000},"sessions":3,
              "limits":[{"name":"5 h","used_pct":63.0,"resets_at":null,"window_min":300},
                        {"name":"semaine","used_pct":85.5,"resets_at":1800000000,"window_min":10080}],"plan":null,"at":null},
     "api":{"key":true,"month":12.5,"today":null,"days":[],"error":"refusée","at":1000},
     "budget":{"monthly":50.0,"pct":25.0,"alert_pcts":[80,100]}}
    """;

    [Fact]
    public void Lire_decode_l_usage()
    {
        var u = OpenAi.Lire(JsonNode.Parse(Exemple));
        Assert.NotNull(u);
        Assert.Equal(183000, u!.JetonsJour);
        Assert.Equal(3, u.Sessions);
        Assert.Equal(2, u.Limites.Count);
        Assert.Equal("5 h", u.Limites[0].Nom);
        Assert.Equal(63.0, u.Limites[0].Pourcent);
        Assert.Equal(0, u.Limites[0].Remise);
        Assert.True(u.Cle);
        Assert.Equal(12.5, u.DepensesMois);
        Assert.Null(u.DepensesJour);
        Assert.Equal("refusée", u.Erreur);
        Assert.Equal(50.0, u.Budget);
        Assert.Equal(25.0, u.BudgetPourcent);
    }

    [Fact]
    public void Lire_rend_null_sans_les_blocs() => Assert.Null(OpenAi.Lire(JsonNode.Parse("""{"month":"2026-12"}""")));

    [Fact]
    public void Lire_sans_budget_ni_cle()
    {
        var u = OpenAi.Lire(JsonNode.Parse("""
            {"codex":{"today":{"total":0},"month":{"total":0},"sessions":0,"limits":[]},
             "api":{"key":false,"month":null,"today":null,"error":null,"at":null},
             "budget":{"monthly":null,"pct":null}}
            """));
        Assert.NotNull(u);
        Assert.False(u!.Cle);
        Assert.Null(u.Budget);
        Assert.Null(u.DepensesMois);
        Assert.Equal("", u.Erreur);
        Assert.Empty(u.Limites);
    }

    [Fact]
    public void Formats()
    {
        Assert.Equal("183.0 k", OpenAi.Jetons(183000));
        Assert.Equal("4.20 M", OpenAi.Jetons(4_200_000));
        Assert.Equal("0", OpenAi.Jetons(0));
        Assert.Equal("999", OpenAi.Jetons(999));
        Assert.Equal("12.50 $", OpenAi.Dollars(12.5));
        Assert.Equal("—", OpenAi.Dollars(null));
        Assert.Equal("1 session", OpenAi.Sessions(1));
        Assert.Equal("3 sessions", OpenAi.Sessions(3));
        Assert.Equal("63 %", OpenAi.Pourcent(62.6));
        Assert.Equal("—", OpenAi.Pourcent(null));
        Assert.Equal("", OpenAi.Remise(0));
        Assert.StartsWith("remise à zéro ", OpenAi.Remise(1800000000));
        Assert.Equal("Relevé il y a 5 min (toutes les heures).", OpenAi.ReleveTexte(1000, 1300));
        Assert.Equal("", OpenAi.ReleveTexte(0, 1300));
    }

    [Fact]
    public void Niveaux_de_jauge()
    {
        Assert.Equal("", OpenAi.Niveau(79.9));
        Assert.Equal("alerte", OpenAi.Niveau(80));
        Assert.Equal("erreur", OpenAi.Niveau(100));
        Assert.Equal("", OpenAi.Niveau(null));
        Assert.Equal("Erreur", OpenAi.Pinceau("erreur"));
        Assert.Equal("Alerte", OpenAi.Pinceau("alerte"));
        Assert.Equal("Texte", OpenAi.Pinceau(""));
        Assert.Equal(100, OpenAi.Remplissage(150));
        Assert.Equal(0, OpenAi.Remplissage(null));
    }

    [Fact]
    public void Budget_saisi()
    {
        Assert.True(OpenAi.LireBudget("50", out var m, out var msg));
        Assert.Equal(50.0, m);
        Assert.Equal("Budget enregistré.", msg);
        Assert.True(OpenAi.LireBudget("12,5", out m, out _));
        Assert.Equal(12.5, m);
        Assert.True(OpenAi.LireBudget("  ", out m, out msg));
        Assert.Null(m);
        Assert.Equal("Budget retiré.", msg);
        Assert.True(OpenAi.LireBudget("0", out m, out _));
        Assert.Null(m);
        Assert.False(OpenAi.LireBudget("abc", out _, out msg));
        Assert.Equal("Montant invalide.", msg);
        Assert.False(OpenAi.LireBudget("-3", out _, out _));
        Assert.False(OpenAi.LireBudget("NaN", out _, out _));
    }
}
