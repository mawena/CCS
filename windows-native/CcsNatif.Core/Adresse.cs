namespace CcsNatif.Core;

/// <summary>Adresse du serveur CCS : https://ccs.mawena.cloud par défaut (voir donnees/Adresse.kt).</summary>
public static class Adresse
{
    public const string ParDefaut = "https://ccs.mawena.cloud";

    /// <summary>Version du protocole du pont (docs/interfaces.md, § 2).</summary>
    public const int Protocole = 1;

    /// <summary>
    /// « ccs.exemple.fr » devient « https://ccs.exemple.fr ». Rend null si l'adresse est inutilisable
    /// (autre schéma que http/https, pas d'hôte, identifiants dans l'adresse). Requête, fragment et
    /// barre finale sont retirés.
    /// </summary>
    public static string? Normaliser(string? texte)
    {
        var t = (texte ?? "").Trim();
        if (t.Length == 0 || t.Any(char.IsWhiteSpace)) return null;
        if (!t.Contains("://")) t = "https://" + t;
        if (!Uri.TryCreate(t, UriKind.Absolute, out var uri)) return null;
        if (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps) return null;
        if (uri.Host.Length == 0 || uri.UserInfo.Length != 0) return null;
        var chemin = uri.AbsolutePath.TrimEnd('/');
        return uri.GetLeftPart(UriPartial.Authority) + chemin;
    }

    /// <summary>Base + chemin de l'API (« api/pair »…), en gardant un éventuel préfixe.</summary>
    public static Uri Api(string baseUrl, string chemin)
    {
        var b = Normaliser(baseUrl) ?? throw new ArgumentException("adresse invalide : " + baseUrl);
        return new Uri(b + "/" + chemin.TrimStart('/'));
    }

    /// <summary>
    /// WebSocket « api/ws?protocol=1 » (schéma ws ou wss), relayé vers une autre machine avec
    /// « &amp;machine=id » (vide : ce serveur).
    /// </summary>
    public static Uri Ws(string baseUrl, string machine = "")
    {
        var texte = Api(baseUrl, "api/ws").ToString() + "?protocol=" + Protocole;
        if (machine.Length > 0) texte += "&machine=" + Uri.EscapeDataString(machine);
        if (texte.StartsWith("https://", StringComparison.Ordinal)) texte = "wss://" + texte["https://".Length..];
        else if (texte.StartsWith("http://", StringComparison.Ordinal)) texte = "ws://" + texte["http://".Length..];
        return new Uri(texte);
    }
}
