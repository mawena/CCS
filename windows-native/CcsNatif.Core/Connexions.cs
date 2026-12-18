using System.Text.Json.Nodes;

namespace CcsNatif.Core;

/// <summary>Une cellule du tableau : état (ok, dead, absent, unreachable) et détail (compte, expiration…).</summary>
public sealed record CelluleConnexion(string Etat, string Detail);

/// <summary>Une machine du tableau : Claude, Codex, puis une cellule par clé de fournisseur (dans l'ordre des colonnes).</summary>
public sealed record LigneConnexion(string Machine, CelluleConnexion Claude, CelluleConnexion Codex,
    List<CelluleConnexion> Cles);

public sealed record AlerteConnexion(string Niveau, string Texte);

public sealed record MachineInjoignable(string Id, string Raison);

/// <summary>Le tableau des connexions (réponse de <c>connections.board</c>, phase 104).</summary>
public sealed record TableauConnexions(double Releve, List<string> Fournisseurs, List<LigneConnexion> Lignes,
    List<MachineInjoignable> Injoignables, List<AlerteConnexion> Alertes);

/// <summary>Lecture de <c>connections.board</c> et libellés (état, expiration, ancienneté).</summary>
public static class Connexions
{
    public const string Vide = "Pas encore de relevé : il arrive avec la prochaine synchronisation des machines (3 min au plus).";
    public const string EnOrdre = "Toutes les connexions sont en ordre.";

    /// <summary>Tableau lu dans la réponse ; null si « board » est absent ou null (pas encore de relevé).</summary>
    public static TableauConnexions? Lire(JsonNode? reponse)
    {
        var b = reponse.Objet("board");
        if (b == null) return null;
        var fournisseurs = b.Textes("providers");
        var lignes = new List<LigneConnexion>();
        foreach (var m in b.Liste("machines"))
        {
            var claude = m.Objet("claude");
            var codex = m.Objet("codex");
            var cles = m.Objet("keys");
            var celCles = fournisseurs
                .Select(f => new CelluleConnexion(cles.Bool(f) ? "ok" : "absent", ""))
                .ToList();
            lignes.Add(new LigneConnexion(m.Texte("id"),
                new CelluleConnexion(claude.Texte("state", "absent"), DetailClaude(claude, Maintenant())),
                new CelluleConnexion(codex.Texte("state", "absent"), DetailCodex(codex, Maintenant())),
                celCles));
        }
        var injoignables = b.Liste("unreachable").Select(u => new MachineInjoignable(u.Texte("id"), u.Texte("why"))).ToList();
        var alertes = b.Liste("alerts").Select(a => new AlerteConnexion(a.Texte("level", "info"), a.Texte("text"))).ToList();
        return new TableauConnexions(b.Nombre("at"), fournisseurs, lignes, injoignables, alertes);
    }

    public static double Maintenant() => DateTimeOffset.UtcNow.ToUnixTimeSeconds();

    public static readonly IReadOnlyDictionary<string, string> Etats = new Dictionary<string, string>
    {
        ["ok"] = "connecté", ["dead"] = "morte", ["absent"] = "absent", ["unreachable"] = "injoignable",
    };

    public static string Etat(string etat) => Etats.TryGetValue(etat, out var e) ? e : (etat.Length > 0 ? etat : "?");

    /// <summary>Nom du pinceau du thème pour un état : couleur réservée aux états, gris sinon.</summary>
    public static string Pinceau(string etat) => etat switch { "ok" => "Succes", "dead" => "Erreur", _ => "Discret" };

    /// <summary>Pinceau d'une alerte : error rouge, warn orange, info gris.</summary>
    public static string PinceauAlerte(string niveau) => niveau switch { "error" => "Erreur", "warn" => "Alerte", _ => "Discret" };

    /// <summary>« expire dans N j », « expire aujourd'hui » ou « expirée » ; vide si la date est inconnue.</summary>
    public static string Expiration(double secondes, double maintenant)
    {
        if (secondes <= 0 || double.IsNaN(secondes)) return "";
        var j = (int)Math.Round((secondes - maintenant) / 86400);
        return j < 0 ? "expirée" : j == 0 ? "expire aujourd'hui" : $"expire dans {j} j";
    }

    /// <summary>« à l'instant », « il y a 5 min », « il y a 3 h », « il y a 2 j » ; vide si la date est inconnue.</summary>
    public static string Anciennete(double secondes, double maintenant)
    {
        if (secondes <= 0 || double.IsNaN(secondes)) return "";
        var s = Math.Max(0, maintenant - secondes);
        if (s < 90) return "à l'instant";
        if (s < 5400) return $"il y a {Math.Round(s / 60)} min";
        if (s < 129600) return $"il y a {Math.Round(s / 3600)} h";
        return $"il y a {Math.Round(s / 86400)} j";
    }

    public static string DetailClaude(JsonObject? claude, double maintenant)
    {
        var morceaux = new List<string> { claude.Texte("account"), Expiration(claude.Nombre("expires"), maintenant) };
        return string.Join(" · ", morceaux.Where(x => x.Length > 0));
    }

    public static string DetailCodex(JsonObject? codex, double maintenant)
    {
        if (codex.Texte("state") != "ok") return "";
        var a = Anciennete(codex.Nombre("refreshed"), maintenant);
        return a.Length > 0 ? "renouvelée " + a : "";
    }
}
