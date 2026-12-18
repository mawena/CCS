using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using CcsNatif.Core;
using Microsoft.Toolkit.Uwp.Notifications;

namespace CcsNatif;

/// <summary>
/// Notifications Windows (toast) : fin de tâche, autorisations, demande de root, budget et connexions.
/// Les choix et les textes viennent de <see cref="Veilleur"/> et <see cref="AlertesRelevees"/> (Core, testés) ;
/// cette classe ne fait que brancher le client, afficher les toasts et exécuter les clics.
/// </summary>
public sealed class Alertes
{
    private readonly Window _fenetre;
    private readonly CcsClient _client;
    private readonly Func<string, bool> _estAffiche;
    private readonly Action<string, string, string> _ouvrir;   // chat_id, cwd, session_id
    private readonly Veilleur _veilleur = new();
    private readonly Dictionary<string, (string Cwd, string Session)> _chats = new();
    private readonly HashSet<string> _deja = new();
    private readonly DispatcherTimer _synchro = new() { Interval = TimeSpan.FromMinutes(1) };
    private readonly DispatcherTimer _budget = new() { Interval = TimeSpan.FromMinutes(5) };
    private readonly DispatcherTimer _connexions = new() { Interval = TimeSpan.FromMinutes(3) };
    private bool _actif;

    private static string FichierDeja => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "CCS", "alertes.json");

    public Alertes(Window fenetre, CcsClient client, Func<string, bool> estAffiche, Action<string, string, string> ouvrir)
    {
        _fenetre = fenetre;
        _client = client;
        _estAffiche = estAffiche;
        _ouvrir = ouvrir;
        _veilleur.EstAffiche = id => _estAffiche(id);
    }

    public void Demarrer()
    {
        _actif = true;
        try
        {
            if (File.Exists(FichierDeja))
                foreach (var c in JsonSerializer.Deserialize<List<string>>(File.ReadAllText(FichierDeja)) ?? new()) _deja.Add(c);
        }
        catch (Exception) { /* fichier absent ou abîmé : on repart de zéro */ }

        _client.Evenement += SurEvenement;
        _client.Reconnecte += SurReconnexion;
        ToastNotificationManagerCompat.OnActivated += SurClic;
        _synchro.Tick += async (_, _) => await Synchroniser();
        _budget.Tick += async (_, _) => await RelireBudget();
        _connexions.Tick += async (_, _) => await RelireConnexions();
        _synchro.Start(); _budget.Start(); _connexions.Start();
        _ = Synchroniser();
        _ = RelireBudget();
        _ = RelireConnexions();
    }

    public void Arreter()
    {
        _actif = false;
        _synchro.Stop(); _budget.Stop(); _connexions.Stop();
        _client.Evenement -= SurEvenement;
        _client.Reconnecte -= SurReconnexion;
        ToastNotificationManagerCompat.OnActivated -= SurClic;
        try { ToastNotificationManagerCompat.History.Clear(); } catch (Exception) { }
    }

    // ---- entrées ---------------------------------------------------------------------------------

    private void SurEvenement(string nom, JsonObject donnees)
    {
        if (nom != "chat.event" && nom != "root.ask" && nom != "root.resolved") return;
        _fenetre.Dispatcher.BeginInvoke(new Action(() =>
        {
            if (!_actif) return;
            Executer(_veilleur.Recevoir(nom, donnees));
            if (nom == "chat.event" && !_chats.ContainsKey(donnees.Texte("chat_id"))) _ = Synchroniser();
        }));
    }

    private void SurReconnexion() =>
        _fenetre.Dispatcher.BeginInvoke(new Action(() => { if (_actif) _ = Synchroniser(); }));

    /// <summary>Liste les chats ouverts et lit leur état sans rien annoncer ; les demandes en attente reviennent par le rejeu.</summary>
    private async Task Synchroniser()
    {
        try
        {
            var rep = await _client.Appeler("chat.list", null, 10000);
            var ouverts = new List<string>();
            foreach (var c in rep.Liste("chats"))
            {
                var id = c.Texte("chat_id");
                if (id.Length == 0) continue;
                ouverts.Add(id);
                var nouveau = !_chats.ContainsKey(id);
                _chats[id] = (c.Texte("cwd"), c.Texte("session_id"));
                _veilleur.Connaitre(id, c.Texte("state"));
                if (nouveau)
                {
                    try
                    {
                        var att = await _client.Appeler("chat.attach", new JsonObject { ["chat_id"] = id, ["since"] = 0 }, 10000);
                        foreach (var e in att.Liste("events")) Executer(_veilleur.Rejouer(id, e.Objet("event")));
                        _veilleur.Connaitre(id, att.Texte("state"));
                    }
                    catch (Exception) { /* chat disparu entre-temps */ }
                }
            }
            foreach (var id in _chats.Keys.Where(k => !ouverts.Contains(k)).ToList()) _chats.Remove(id);
            Executer(_veilleur.GarderSeulement(ouverts));
        }
        catch (Exception) { /* hors ligne : au prochain passage */ }
    }

    private async Task RelireBudget()
    {
        try
        {
            var u = UsageOpenAi.Lire(await _client.Appeler("openai.usage", null, 15000));
            Montrer(AlertesRelevees.Budget(u, DateTime.Now, _deja));
        }
        catch (Exception) { }
    }

    private async Task RelireConnexions()
    {
        try
        {
            var t = Connexions.Lire(await _client.Appeler("connections.board", null, 15000));
            Montrer(AlertesRelevees.Connexions(t, DateTime.Now, _deja));
        }
        catch (Exception) { }
    }

    private void Montrer(List<Notif> notifs)
    {
        if (notifs.Count == 0) return;
        foreach (var n in notifs) Toast(n);
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(FichierDeja)!);
            File.WriteAllText(FichierDeja, JsonSerializer.Serialize(_deja.TakeLast(200).ToList()));
        }
        catch (Exception) { }
    }

    // ---- toasts ----------------------------------------------------------------------------------

    private void Executer(List<ActionNotif> actions)
    {
        foreach (var a in actions)
        {
            if (a is Afficher f) Toast(f.Notif);
            else if (a is Retirer r) RetirerToast(r.Cle);
        }
    }

    private static string Etiquette(string cle) => cle.Length <= 64 ? cle : cle[..64];

    private static void Toast(Notif n)
    {
        try
        {
            var b = new ToastContentBuilder();
            foreach (var kv in n.Args) b.AddArgument(kv.Key, kv.Value);
            b.AddText(n.Titre);
            if (n.Texte.Length > 0) b.AddText(n.Texte);
            foreach (var bt in n.Boutons)
            {
                var btn = new ToastButton().SetContent(bt.Libelle).SetBackgroundActivation();
                foreach (var kv in bt.Args) btn.AddArgument(kv.Key, kv.Value);
                b.AddButton(btn);
            }
            b.Show(t => { t.Tag = Etiquette(n.Cle); t.Group = "ccs"; });
        }
        catch (Exception) { /* notifications indisponibles : l'appli reste utilisable */ }
    }

    private static void RetirerToast(string cle)
    {
        try { ToastNotificationManagerCompat.History.Remove(Etiquette(cle), "ccs"); } catch (Exception) { }
    }

    // ---- clics -----------------------------------------------------------------------------------

    private void SurClic(ToastNotificationActivatedEventArgsCompat e)
    {
        var args = ToastArguments.Parse(e.Argument);
        var dict = new Dictionary<string, string>();
        foreach (var kv in args) dict[kv.Key] = kv.Value;
        _fenetre.Dispatcher.BeginInvoke(new Action(() => Cliquer(dict)));
    }

    private void Cliquer(Dictionary<string, string> a)
    {
        string V(string k) => a.TryGetValue(k, out var v) ? v : "";
        switch (V("action"))
        {
            case ActionsNotif.Repondre:
                _ = Repondre(V("request_id"), V("decision"));
                return;
            case ActionsNotif.RootRefuser:
                _ = RepondreRoot(V("request_id"), null);
                return;
            case ActionsNotif.RootRepondre:
                PremierPlan();
                var mdp = DemanderMotDePasse();
                if (mdp != null) _ = RepondreRoot(V("request_id"), mdp);
                return;
            default:
                PremierPlan();
                var chat = V("chat_id");
                if (chat.Length > 0 && _chats.TryGetValue(chat, out var info))
                    _ouvrir(chat, info.Cwd, info.Session);
                return;
        }
    }

    private async Task Repondre(string requete, string decision)
    {
        if (requete.Length == 0) return;
        try
        {
            await _client.Appeler("chat.answer", new JsonObject { ["request_id"] = requete, ["decision"] = decision, ["message"] = "" });
        }
        catch (Exception) { }
    }

    private async Task RepondreRoot(string id, string? mdp)
    {
        if (id.Length == 0) return;
        try
        {
            var p = new JsonObject { ["id"] = id };
            if (mdp == null) p["cancel"] = true; else p["password"] = mdp;
            await _client.Appeler("root.answer", p);
        }
        catch (Exception) { }
    }

    private void PremierPlan()
    {
        if (!_fenetre.IsVisible) _fenetre.Show();
        if (_fenetre.WindowState == WindowState.Minimized) _fenetre.WindowState = WindowState.Normal;
        _fenetre.Activate();
        _fenetre.Topmost = true;      // astuce : Windows n'autorise pas toujours le premier plan
        _fenetre.Topmost = false;
        _fenetre.Focus();
    }

    /// <summary>Petite fenêtre de saisie du mot de passe root ; null si annulée.</summary>
    private string? DemanderMotDePasse()
    {
        var champ = new PasswordBox { Margin = new Thickness(0, 8, 0, 12), MinWidth = 280 };
        string? resultat = null;
        var fen = new Window
        {
            Title = "Mot de passe root",
            Owner = _fenetre,
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            SizeToContent = SizeToContent.WidthAndHeight,
            ResizeMode = ResizeMode.NoResize,
            ShowInTaskbar = false,
        };
        fen.SetResourceReference(Control.BackgroundProperty, "Fond");
        var ok = Ui.Bouton("Envoyer", (_, _) => { resultat = champ.Password; fen.Close(); }, true);
        var non = Ui.Bouton("Annuler", (_, _) => fen.Close());
        var ligne = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        non.Margin = new Thickness(0, 0, 8, 0);
        ligne.Children.Add(non);
        ligne.Children.Add(ok);
        var pile = new StackPanel { Margin = new Thickness(20) };
        pile.Children.Add(Ui.Texte("Une commande demande les droits administrateur.", "Texte", 14, true));
        pile.Children.Add(champ);
        pile.Children.Add(ligne);
        fen.Content = pile;
        fen.Loaded += (_, _) => champ.Focus();
        champ.KeyDown += (_, e) => { if (e.Key == System.Windows.Input.Key.Enter) { resultat = champ.Password; fen.Close(); } };
        fen.ShowDialog();
        return string.IsNullOrEmpty(resultat) ? null : resultat;
    }
}
