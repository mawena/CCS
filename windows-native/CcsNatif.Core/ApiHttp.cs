using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace CcsNatif.Core;

/// <summary>
/// Réponse de /api/pair et /api/enroll. Statut : ok (avec jeton), code (code à 6 chiffres demandé),
/// enroll (première connexion : secret à ajouter dans l'appli d'authentification), blocked, refused, error.
/// </summary>
public sealed record ReponseConnexion(
    string Status,
    string? Utilisateur = null,
    string? Jeton = null,
    string? EnAttente = null,
    string? Secret = null,
    double? RetourApres = null,
    string? Message = null);

/// <summary>Routes HTTP d'appairage de ccs-web (hors WebSocket), comme ApiHttp.kt.</summary>
public sealed class ApiHttp
{
    private readonly HttpClient _http;

    public ApiHttp(HttpClient? http = null)
    {
        _http = http ?? new HttpClient { Timeout = TimeSpan.FromSeconds(30) };
    }

    /// <summary>Appairage : identifiant, mot de passe Ubuntu et code, qui donne un jeton d'appareil.</summary>
    public Task<ReponseConnexion> Appairer(string baseUrl, string utilisateur, string motDePasse, string code, string nom) =>
        Poster(baseUrl, "api/pair", new JsonObject
        {
            ["user"] = utilisateur,
            ["password"] = motDePasse,
            ["code"] = code,
            ["name"] = nom,
        });

    /// <summary>Première connexion : premier code du secret reçu, qui donne un jeton d'appareil.</summary>
    public Task<ReponseConnexion> Inscrire(string baseUrl, string enAttente, string code) =>
        Poster(baseUrl, "api/enroll", new JsonObject
        {
            ["pending"] = enAttente,
            ["code"] = code,
        });

    private async Task<ReponseConnexion> Poster(string baseUrl, string chemin, JsonObject corps)
    {
        try
        {
            var contenu = new StringContent(corps.ToJsonString(), Encoding.UTF8, "application/json");
            using var r = await _http.PostAsync(Adresse.Api(baseUrl, chemin), contenu).ConfigureAwait(false);
            var texte = await r.Content.ReadAsStringAsync().ConfigureAwait(false);
            return LireReponse((int)r.StatusCode, texte);
        }
        catch (ArgumentException)
        {
            return new ReponseConnexion("error", Message: "Adresse du serveur invalide.");
        }
        catch (HttpRequestException)
        {
            return new ReponseConnexion("error", Message: "Serveur injoignable.");
        }
        catch (TaskCanceledException)
        {
            return new ReponseConnexion("error", Message: "Le serveur ne répond pas.");
        }
    }

    private static string? Vide(string s) => s.Length > 0 ? s : null;

    /// <summary>Réponse de /api/pair ou /api/enroll d'après le code HTTP et le corps.</summary>
    public static ReponseConnexion LireReponse(int code, string corps)
    {
        if (code >= 200 && code <= 299)
        {
            try
            {
                var o = JsonNode.Parse(corps) as JsonObject;
                if (o == null) return new ReponseConnexion("error", Message: "Réponse illisible du serveur.");
                return new ReponseConnexion(
                    o.Texte("status", "error"),
                    Vide(o.Texte("user")),
                    Vide(o.Texte("token")),
                    Vide(o.Texte("pending")),
                    Vide(o.Texte("secret")),
                    o["retry_after"] != null ? o.Nombre("retry_after") : null,
                    Vide(o.Texte("message")));
            }
            catch (JsonException)
            {
                return new ReponseConnexion("error", Message: "Réponse illisible du serveur.");
            }
        }
        return code switch
        {
            401 => new ReponseConnexion("refused", Message: string.IsNullOrWhiteSpace(corps) ? "Connexion refusée." : corps),
            503 => new ReponseConnexion("error", Message: "Service de connexion indisponible."),
            _ => new ReponseConnexion("error", Message: "Erreur " + code),
        };
    }
}
