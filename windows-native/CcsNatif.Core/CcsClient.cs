using System.Collections.Concurrent;
using System.Net.WebSockets;
using System.Text;
using System.Text.Json.Nodes;

namespace CcsNatif.Core;

public enum EtatConnexion
{
    Arrete,
    Connexion,
    Connecte,
    HorsLigne,
    /// <summary>Le serveur refuse le jeton (révoqué) : il faut se reconnecter.</summary>
    Refuse,
}

/// <summary>
/// Client du WebSocket /api/ws?protocol=1 : appels RPC attendus (corrélés par id, avec délai),
/// événements poussés, reconnexion automatique (1 s, 2 s, 4 s… jusqu'à 30 s). Authentification par
/// le jeton d'appareil en « Authorization: Bearer », comme l'appli Android.
/// </summary>
public sealed class CcsClient : IDisposable
{
    private readonly string _base;
    private readonly string _jeton;
    private readonly string _machine;
    private readonly ConcurrentDictionary<long, TaskCompletionSource<JsonNode>> _attentes = new();
    private readonly SemaphoreSlim _envoi = new(1, 1);
    private readonly object _verrou = new();
    private CancellationTokenSource? _cts;
    private ClientWebSocket? _ws;
    private long _suivant;
    private TaskCompletionSource<bool> _pret = NouveauPret();

    /// <summary>État de la connexion et raison éventuelle (appelé depuis un fil de travail).</summary>
    public event Action<EtatConnexion, string>? EtatChange;

    /// <summary>Événement poussé par le pont : nom (« chat.event »…) et données.</summary>
    public event Action<string, JsonObject>? Evenement;

    /// <summary>Chaque reconnexion après la première.</summary>
    public event Action? Reconnecte;

    public EtatConnexion Etat { get; private set; } = EtatConnexion.Arrete;

    public CcsClient(string baseUrl, string jeton, string machine = "")
    {
        _base = baseUrl;
        _jeton = jeton;
        _machine = machine;
    }

    private static TaskCompletionSource<bool> NouveauPret() =>
        new(TaskCreationOptions.RunContinuationsAsynchronously);

    private void Changer(EtatConnexion etat, string raison = "")
    {
        Etat = etat;
        EtatChange?.Invoke(etat, raison);
    }

    /// <summary>Lance la connexion en arrière-plan (sans effet si déjà lancée).</summary>
    public void Demarrer()
    {
        lock (_verrou)
        {
            if (_cts != null) return;
            _cts = new CancellationTokenSource();
            var jeton = _cts.Token;
            _ = Task.Run(() => Boucle(jeton));
        }
    }

    public void Arreter()
    {
        CancellationTokenSource? cts;
        lock (_verrou)
        {
            cts = _cts;
            _cts = null;
        }
        if (cts == null) return;
        cts.Cancel();
        try { _ws?.Abort(); } catch (Exception) { /* déjà fermé */ }
        EchouerTout("hors_ligne", "Déconnecté.");
        Changer(EtatConnexion.Arrete);
    }

    public void Dispose() => Arreter();

    private async Task Boucle(CancellationToken ct)
    {
        var attente = 1000;
        var dejaOuvert = false;
        var tentative = 0;
        while (!ct.IsCancellationRequested)
        {
            tentative++;
            Changer(EtatConnexion.Connexion, "Tentative " + tentative);
            var ws = new ClientWebSocket();
            try
            {
                ws.Options.SetRequestHeader("Authorization", "Bearer " + _jeton);
                ws.Options.KeepAliveInterval = TimeSpan.FromSeconds(20);
                await ws.ConnectAsync(Adresse.Ws(_base, _machine), ct).ConfigureAwait(false);
                _ws = ws;
                attente = 1000;
                _pret.TrySetResult(true);
                Changer(EtatConnexion.Connecte);
                if (dejaOuvert) Reconnecte?.Invoke();
                dejaOuvert = true;
                await Lire(ws, ct).ConfigureAwait(false);
                Changer(EtatConnexion.HorsLigne, "Connexion coupée.");
            }
            catch (OperationCanceledException)
            {
                break;
            }
            catch (WebSocketException e)
            {
                if (e.Message.Contains("401") || e.Message.Contains("403"))
                {
                    Changer(EtatConnexion.Refuse, "Le serveur refuse cet appareil : reconnectez-vous.");
                    ws.Dispose();
                    return;
                }
                Changer(EtatConnexion.HorsLigne, "Serveur injoignable.");
            }
            catch (Exception e)
            {
                Changer(EtatConnexion.HorsLigne, e.Message);
            }
            finally
            {
                _ws = null;
                ws.Dispose();
            }
            EchouerTout("hors_ligne", "Connexion coupée.");
            if (_pret.Task.IsCompleted) _pret = NouveauPret();
            try { await Task.Delay(attente, ct).ConfigureAwait(false); }
            catch (OperationCanceledException) { break; }
            attente = Math.Min(attente * 2, 30000);
        }
    }

    private async Task Lire(ClientWebSocket ws, CancellationToken ct)
    {
        var tampon = new byte[16 * 1024];
        using var morceaux = new MemoryStream();
        while (ws.State == WebSocketState.Open && !ct.IsCancellationRequested)
        {
            morceaux.SetLength(0);
            WebSocketReceiveResult r;
            do
            {
                r = await ws.ReceiveAsync(new ArraySegment<byte>(tampon), ct).ConfigureAwait(false);
                if (r.MessageType == WebSocketMessageType.Close) return;
                morceaux.Write(tampon, 0, r.Count);
            } while (!r.EndOfMessage);
            if (r.MessageType != WebSocketMessageType.Text) continue;
            Traiter(Encoding.UTF8.GetString(morceaux.GetBuffer(), 0, (int)morceaux.Length));
        }
    }

    private void Traiter(string texte)
    {
        var m = CodecRpc.Decoder(texte);
        switch (m)
        {
            case RpcResultat r:
                if (_attentes.TryRemove(r.Id, out var ok)) ok.TrySetResult(r.Valeur);
                break;
            case RpcEchec e:
                if (e.Id is long id && _attentes.TryRemove(id, out var ko))
                    ko.TrySetException(new RpcException(e.Code, e.Message));
                break;
            case RpcEvenement ev:
                try { Evenement?.Invoke(ev.Nom, ev.Donnees); }
                catch (Exception) { /* un abonné fautif ne coupe pas la lecture */ }
                break;
        }
    }

    private void EchouerTout(string code, string message)
    {
        foreach (var cle in _attentes.Keys)
            if (_attentes.TryRemove(cle, out var a))
                a.TrySetException(new RpcException(code, message));
    }

    /// <summary>
    /// Appel RPC. Attend la connexion (au plus « delaiMs ») puis la réponse ; lève RpcException
    /// (« hors_ligne », « delai », ou le code du serveur).
    /// </summary>
    public async Task<JsonNode> Appeler(string methode, JsonObject? parametres = null, int delaiMs = 30000)
    {
        var debut = Task.Delay(delaiMs);
        var pret = _pret.Task;
        if (await Task.WhenAny(pret, debut).ConfigureAwait(false) != pret)
            throw new RpcException("hors_ligne", "Pas de connexion au serveur.");

        var ws = _ws;
        if (ws == null || ws.State != WebSocketState.Open)
            throw new RpcException("hors_ligne", "Pas de connexion au serveur.");

        var id = Interlocked.Increment(ref _suivant);
        var attente = new TaskCompletionSource<JsonNode>(TaskCreationOptions.RunContinuationsAsynchronously);
        _attentes[id] = attente;
        var octets = Encoding.UTF8.GetBytes(CodecRpc.Requete(id, methode, parametres));
        await _envoi.WaitAsync().ConfigureAwait(false);
        try
        {
            await ws.SendAsync(new ArraySegment<byte>(octets), WebSocketMessageType.Text, true, CancellationToken.None)
                .ConfigureAwait(false);
        }
        catch (Exception)
        {
            _attentes.TryRemove(id, out _);
            throw new RpcException("hors_ligne", "Envoi impossible : connexion coupée.");
        }
        finally
        {
            _envoi.Release();
        }

        var fin = Task.Delay(delaiMs);
        if (await Task.WhenAny(attente.Task, fin).ConfigureAwait(false) != attente.Task)
        {
            _attentes.TryRemove(id, out _);
            throw new RpcException("delai", "Le serveur n'a pas répondu à temps.");
        }
        return await attente.Task.ConfigureAwait(false);
    }
}
