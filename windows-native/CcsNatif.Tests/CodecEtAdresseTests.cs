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
