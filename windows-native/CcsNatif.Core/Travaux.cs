using System.Text.Json.Nodes;

namespace CcsNatif.Core;

/// <summary>Un sous-agent de l'arbre « Travaux » (réponse de <c>chat.works</c>), avec sa profondeur.</summary>
public sealed record NoeudTravail(string Id, string Nom, string Type, string Etat, double Duree, int Etapes,
    string Derniere, string Resume, bool DeFond, int Profondeur);

/// <summary>Lecture de la réponse <c>chat.works</c> : arbre aplati, compteurs, libellés.</summary>
public static class Travaux
{
    public static readonly IReadOnlyDictionary<string, string> Etats = new Dictionary<string, string>
    {
        ["running"] = "en cours", ["done"] = "terminé", ["failed"] = "échoué", ["stopped"] = "arrêté",
    };

    public static readonly IReadOnlyDictionary<string, string> EtatsChat = new Dictionary<string, string>
    {
        ["busy"] = "travaille", ["idle"] = "au repos", ["starting"] = "démarre", ["stopped"] = "arrêtée",
        ["suspended"] = "en veille", ["permission"] = "attend ton accord",
    };

    /// <summary>Durée lisible : « 42 s », « 3 min 05 », « 1 h 07 » ; vide si inconnue.</summary>
    public static string Duree(double s)
    {
        if (double.IsNaN(s) || double.IsInfinity(s) || s < 0) return "";
        if (s < 60) return $"{Math.Round(s)} s";
        var m = (int)Math.Floor(s / 60);
        if (m < 60) return $"{m} min {(int)Math.Round(s % 60):00}";
        return $"{m / 60} h {m % 60:00}";
    }

    /// <summary>Arbre aplati en ordre préfixe (parent puis enfants), profondeur 1 pour les racines.</summary>
    public static List<NoeudTravail> Aplatir(JsonNode? reponse)
    {
        var res = new List<NoeudTravail>();
        void Parcourir(List<JsonObject> noeuds, int profondeur)
        {
            if (profondeur > 32) return;
            foreach (var n in noeuds)
            {
                res.Add(new NoeudTravail(n.Texte("id"), n.Texte("name", "Sous-agent"), n.Texte("type"),
                    n.Texte("state"), n.Nombre("duration", double.NaN), (int)n.Nombre("steps"), n.Texte("last"),
                    n.Texte("summary"), n.Bool("background"), profondeur));
                Parcourir(n.Liste("children"), profondeur + 1);
            }
        }
        Parcourir(reponse.Liste("agents"), 1);
        return res;
    }

    /// <summary>Faits d'un nœud : état, durée, étapes, « de fond ».</summary>
    public static string Faits(NoeudTravail n)
    {
        var f = new List<string> { Etats.TryGetValue(n.Etat, out var e) ? e : n.Etat, Duree(n.Duree) };
        if (n.Etapes > 0) f.Add(n.Etapes > 1 ? $"{n.Etapes} étapes" : "1 étape");
        if (n.DeFond) f.Add("de fond");
        return string.Join(" · ", f.Where(x => x.Length > 0));
    }

    /// <summary>Ligne de la conversation : état, modèle, coût, nombre de sous-agents.</summary>
    public static string FaitsConversation(JsonNode? reponse, List<NoeudTravail> noeuds)
    {
        var etat = reponse.Texte("state");
        var moteur = reponse.Texte("engine") switch { "codex" => "Codex", "direct" => "IA locale", _ => "Claude" };
        var modele = reponse.Texte("model");
        var f = new List<string> { EtatsChat.TryGetValue(etat, out var e) ? e : etat, modele.Length > 0 ? modele : moteur };
        var cout = reponse.Nombre("cost_usd");
        if (cout > 0) f.Add(string.Create(System.Globalization.CultureInfo.InvariantCulture, $"{cout:0.00} $ depuis l'ouverture"));
        var enCours = noeuds.Count(n => n.Etat == "running");
        f.Add(noeuds.Count == 0 ? "aucun sous-agent"
            : $"{noeuds.Count} sous-agent{(noeuds.Count > 1 ? "s" : "")}{(enCours > 0 ? $", {enCours} en cours" : "")}");
        return string.Join(" · ", f.Where(x => x.Length > 0));
    }
}
