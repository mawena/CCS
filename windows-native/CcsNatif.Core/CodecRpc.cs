using System.Text.Json;
using System.Text.Json.Nodes;

namespace CcsNatif.Core;

/// <summary>
/// Messages du WebSocket /api/ws (ccs_app/server/web.py), une trame texte JSON chacun :
/// appel {"id":7,"method":"…","params":{…}}, réponse {"id":7,"result":…} ou {"id":7,"error":{"code","message"}},
/// événement {"event":"chat.event","data":{…}} (poussé par le pont, sans id).
/// </summary>
public abstract record MessageRpc;
public sealed record RpcResultat(long Id, JsonNode Valeur) : MessageRpc;
public sealed record RpcEchec(long? Id, string Code, string Message) : MessageRpc;
public sealed record RpcEvenement(string Nom, JsonObject Donnees) : MessageRpc;

public sealed class RpcException : Exception
{
    public string Code { get; }
    public RpcException(string code, string message) : base(message) => Code = code;
}

public static class CodecRpc
{
    /// <summary>Trame d'appel. Les paramètres ne doivent pas déjà appartenir à un autre objet JSON.</summary>
    public static string Requete(long id, string methode, JsonObject? parametres = null)
    {
        var o = new JsonObject
        {
            ["id"] = id,
            ["method"] = methode,
            ["params"] = parametres ?? new JsonObject(),
        };
        return o.ToJsonString();
    }

    /// <summary>Trame reçue vers un message ; null si elle n'est pas comprise (ignorée, comme le web).</summary>
    public static MessageRpc? Decoder(string texte)
    {
        JsonObject? obj;
        try { obj = JsonNode.Parse(texte) as JsonObject; }
        catch (JsonException) { return null; }
        if (obj == null) return null;

        if (obj.TryGetPropertyValue("event", out var ev) && ev is JsonValue evv && evv.TryGetValue<string>(out var nom) && nom != null)
        {
            var donnees = obj["data"] as JsonObject ?? new JsonObject();
            return new RpcEvenement(nom, donnees);
        }

        long? id = null;
        if (obj["id"] is JsonValue idv && idv.TryGetValue<long>(out var idl)) id = idl;

        var erreur = obj["error"];
        if (erreur != null)
        {
            var code = erreur.Texte("code", "erreur");
            var message = erreur.Texte("message", "Erreur du serveur.");
            return new RpcEchec(id, code, message);
        }
        if (id == null) return null;
        return new RpcResultat(id.Value, obj["result"] ?? new JsonObject());
    }
}
