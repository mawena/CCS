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
