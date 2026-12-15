using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using CcsNatif.Core;

namespace CcsNatif;

/// <summary>Ce qu'on garde de la dernière connexion.</summary>
public sealed record SessionLocale(string Serveur, string Utilisateur, string Jeton);

/// <summary>
/// Jeton d'appareil gardé chiffré par DPAPI (ProtectedData, portée « utilisateur Windows courant »)
/// dans %APPDATA%\CCS\natif.dat : illisible par un autre compte ou une autre machine.
/// </summary>
public static class Stockage
{
    private static string Dossier =>
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "CCS");

    private static string Fichier => Path.Combine(Dossier, "natif.dat");

    // Entropie propre à l'appli : un autre programme du même compte ne déchiffre pas par hasard.
    private static readonly byte[] Entropie = Encoding.UTF8.GetBytes("ccs-natif-windows-v1");

    public static SessionLocale? Lire()
    {
        try
        {
            if (!File.Exists(Fichier)) return null;
            var clair = ProtectedData.Unprotect(File.ReadAllBytes(Fichier), Entropie, DataProtectionScope.CurrentUser);
            var o = JsonNode.Parse(Encoding.UTF8.GetString(clair)) as JsonObject;
            var jeton = o.Texte("jeton");
            var serveur = o.Texte("serveur");
            if (jeton.Length == 0 || serveur.Length == 0) return null;
            return new SessionLocale(serveur, o.Texte("utilisateur"), jeton);
        }
        catch (Exception)
        {
            // fichier abîmé ou d'un autre compte : on repart d'une connexion propre
            return null;
        }
    }

    public static void Ecrire(SessionLocale s)
    {
        Directory.CreateDirectory(Dossier);
        var o = new JsonObject
        {
            ["serveur"] = s.Serveur,
            ["utilisateur"] = s.Utilisateur,
            ["jeton"] = s.Jeton,
        };
        var chiffre = ProtectedData.Protect(Encoding.UTF8.GetBytes(o.ToJsonString()), Entropie, DataProtectionScope.CurrentUser);
        File.WriteAllBytes(Fichier, chiffre);
    }

    public static void Effacer()
    {
        try { if (File.Exists(Fichier)) File.Delete(Fichier); }
        catch (IOException) { /* en cours d'utilisation : sans conséquence */ }
    }
}
