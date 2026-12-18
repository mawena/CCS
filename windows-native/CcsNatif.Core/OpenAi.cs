using System.Globalization;
using System.Text.Json.Nodes;

namespace CcsNatif.Core;

/// <summary>Une limite de l'abonnement Codex (fenêtre de 5 h, semaine…).</summary>
public sealed record LimiteCodex(string Nom, double? Pourcent, double Remise);

/// <summary>Réponse de <c>openai.usage</c> (phase 105) : Codex, dépenses de l'API OpenAI et budget mensuel.</summary>
public sealed record UsageOpenAi(
    double JetonsJour, double JetonsMois, int Sessions, List<LimiteCodex> Limites,
    bool Cle, double? DepensesMois, double? DepensesJour, string Erreur, double Releve,
    double? Budget, double? BudgetPourcent);

/// <summary>Lecture et libellés de la carte « OpenAI et Codex » (sans interface, donc testables).</summary>
public static class OpenAi
{
    public const string TitreCodex = "Codex (abonnement)";
    public const string TitreApi = "API OpenAI (à l'usage)";
    public const string SansLimites = "Limites de l'abonnement inconnues : elles apparaissent après une première session Codex.";
    public const string SansCle = "Aucune clé : crée une clé d'administration sur platform.openai.com (Organisation → Admin keys) et colle-la ici. Elle reste sur le serveur.";
    public const string NoteAlertes = "Alerte à 80 % et 100 % du budget, et quand une limite Codex dépasse 90 %.";

    private static double? Optionnel(JsonObject? o, string cle) =>
        o != null && o.TryGetPropertyValue(cle, out var v) && v is JsonValue jv && jv.TryGetValue<double>(out var d) ? d : null;

    /// <summary>Usage lu dans la réponse ; null si elle n'a pas la forme attendue (serveur ancien).</summary>
    public static UsageOpenAi? Lire(JsonNode? reponse)
    {
        var codex = reponse.Objet("codex");
        var api = reponse.Objet("api");
        if (codex == null || api == null) return null;
        var budget = reponse.Objet("budget");
        var limites = codex.Liste("limits")
            .Select(l => new LimiteCodex(l.Texte("name"), Optionnel(l, "used_pct"), l.Nombre("resets_at")))
            .ToList();
        return new UsageOpenAi(
            codex.Objet("today").Nombre("total"), codex.Objet("month").Nombre("total"), (int)codex.Nombre("sessions"), limites,
            api.Bool("key"), Optionnel(api, "month"), Optionnel(api, "today"), api.Texte("error"), api.Nombre("at"),
            Optionnel(budget, "monthly"), Optionnel(budget, "pct"));
    }

    /// <summary>183.0 k, 4.20 M ou le nombre brut (point décimal, comme la carte web).</summary>
    public static string Jetons(double n)
    {
        var c = CultureInfo.InvariantCulture;
        return n >= 1e6 ? (n / 1e6).ToString("0.00", c) + " M"
            : n >= 1e3 ? (n / 1e3).ToString("0.0", c) + " k"
            : Math.Round(n).ToString("0", c);
    }

    /// <summary>« 12.50 $ » ou « — » si inconnu.</summary>
    public static string Dollars(double? v) => v == null ? "—" : v.Value.ToString("0.00", CultureInfo.InvariantCulture) + " $";

    public static string Sessions(int n) => n > 1 ? $"{n} sessions" : $"{n} session";

    public static string Pourcent(double? p) => p == null ? "—" : Math.Round(p.Value, MidpointRounding.AwayFromZero).ToString("0", CultureInfo.InvariantCulture) + " %";

    /// <summary>Niveau d'une jauge : « erreur » à 100 % et plus, « alerte » à 80 % et plus, sinon vide (gris).</summary>
    public static string Niveau(double? p) => (p ?? 0) >= 100 ? "erreur" : (p ?? 0) >= 80 ? "alerte" : "";

    /// <summary>Nom du pinceau du thème pour un niveau de jauge.</summary>
    public static string Pinceau(string niveau) => niveau switch { "erreur" => "Erreur", "alerte" => "Alerte", _ => "Texte" };

    /// <summary>Remplissage de la jauge, borné de 0 à 100.</summary>
    public static double Remplissage(double? p) => Math.Clamp(p ?? 0, 0, 100);

    /// <summary>« remise à zéro 17/12 14:05 » ; vide si l'heure est inconnue.</summary>
    public static string Remise(double secondes)
    {
        var d = DateLocale(secondes);
        return d.Length > 0 ? "remise à zéro " + d : "";
    }

    private static string DateLocale(double secondes)
    {
        if (secondes <= 0 || double.IsNaN(secondes)) return "";
        try { return DateTimeOffset.FromUnixTimeSeconds((long)secondes).ToLocalTime().ToString("dd/MM HH:mm", CultureInfo.InvariantCulture); }
        catch (ArgumentOutOfRangeException) { return ""; }
    }

    /// <summary>« Relevé il y a 5 min (toutes les heures). » ; vide si inconnu.</summary>
    public static string ReleveTexte(double secondes, double maintenant)
    {
        var a = Connexions.Anciennete(secondes, maintenant);
        return a.Length > 0 ? $"Relevé {a} (toutes les heures)." : "";
    }

    /// <summary>Budget saisi : champ vide = retirer (montant null). Faux si illisible ou négatif.</summary>
    public static bool LireBudget(string? texte, out double? montant, out string message)
    {
        montant = null;
        var t = (texte ?? "").Trim().Replace(',', '.');
        if (t.Length == 0) { message = "Budget retiré."; return true; }
        if (!double.TryParse(t, NumberStyles.Float, CultureInfo.InvariantCulture, out var v)
            || double.IsNaN(v) || double.IsInfinity(v) || v < 0)
        {
            message = "Montant invalide.";
            return false;
        }
        if (v == 0) { message = "Budget retiré."; return true; }
        montant = v;
        message = "Budget enregistré.";
        return true;
    }
}
