using System.Text.Json.Nodes;

namespace CcsNatif.Core;

/// <summary>Lectures tolérantes d'un JSON : une clé absente ou d'un autre type rend la valeur par défaut.</summary>
public static class Js
{
    public static string Texte(this JsonNode? n, string cle, string defaut = "")
    {
        if (n is JsonObject o && o.TryGetPropertyValue(cle, out var v) && v is JsonValue jv)
        {
            if (jv.TryGetValue<string>(out var s)) return s ?? defaut;
            return jv.ToString();
        }
        return defaut;
    }

    public static double Nombre(this JsonNode? n, string cle, double defaut = 0)
    {
        if (n is JsonObject o && o.TryGetPropertyValue(cle, out var v) && v is JsonValue jv
            && jv.TryGetValue<double>(out var d)) return d;
        return defaut;
    }

    public static bool Bool(this JsonNode? n, string cle, bool defaut = false)
    {
        if (n is JsonObject o && o.TryGetPropertyValue(cle, out var v) && v is JsonValue jv
            && jv.TryGetValue<bool>(out var b)) return b;
        return defaut;
    }

    public static JsonObject? Objet(this JsonNode? n, string cle) =>
        n is JsonObject o && o.TryGetPropertyValue(cle, out var v) ? v as JsonObject : null;

    /// <summary>Éléments objets d'un tableau (les autres sont ignorés) ; liste vide si absent.</summary>
    public static List<JsonObject> Liste(this JsonNode? n, string cle)
    {
        var res = new List<JsonObject>();
        if (n is JsonObject o && o.TryGetPropertyValue(cle, out var v) && v is JsonArray a)
            foreach (var e in a)
                if (e is JsonObject eo) res.Add(eo);
        return res;
    }

    public static List<string> Textes(this JsonNode? n, string cle)
    {
        var res = new List<string>();
        if (n is JsonObject o && o.TryGetPropertyValue(cle, out var v) && v is JsonArray a)
            foreach (var e in a)
                if (e is JsonValue jv && jv.TryGetValue<string>(out var s) && s != null) res.Add(s);
        return res;
    }
}
