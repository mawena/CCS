using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using CcsNatif.Core;

namespace CcsNatif;

/// <summary>
/// Sessions : projets, conversations de chaque projet, puis chat basique (historique, envoi, flux de texte,
/// demandes d'autorisation). Pas de rendu markdown, pas d'images : version minimale.
/// </summary>
public sealed class SessionsVue : UserControl, IVue
{
    private readonly StackPanel _projets = new();
    private readonly StackPanel _conversations = new();
    private readonly TextBlock _titreProjet = Ui.Texte("Conversations", "Texte", 16, true);
    private readonly StackPanel _fil = new();
    private readonly ScrollViewer _defil = new() { VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
    private readonly StackPanel _demandes = new();
    private readonly TextBox _saisie = new() { AcceptsReturn = true, TextWrapping = TextWrapping.Wrap, MinHeight = 44, MaxHeight = 160, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
    private readonly Button _envoyer;
    private readonly TextBlock _etatChat = Ui.Texte("Choisissez une conversation, ou démarrez-en une nouvelle.", "Discret", 13);
    private readonly Dictionary<string, Bulle> _flux = new();
    private readonly HashSet<string> _nonces = new();

    private CcsClient? _client;
    private string _cwd = "";
    private string _chatId = "";
    private double _dernierSeq = -1;
    private bool _occupe;
    private int _generation;     // incrémenté à chaque ouverture : une réponse en retard est ignorée

    // volet « Travaux » : arbre des sous-agents de la conversation (chat.works), relu toutes les 2 s s'il est ouvert
    private readonly System.Windows.Controls.Primitives.ToggleButton _travauxBtn = new() { Content = "Travaux", IsEnabled = false };
    private readonly StackPanel _travaux = new();
    private readonly Border _voletTravaux = new() { Visibility = Visibility.Collapsed, BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(10), Padding = new Thickness(12, 10, 12, 10), Margin = new Thickness(0, 0, 0, 8), MaxHeight = 280 };
    private readonly System.Windows.Threading.DispatcherTimer _minuterie = new() { Interval = TimeSpan.FromSeconds(2) };
    private bool _lectureTravaux;

    public SessionsVue()
    {
        _envoyer = Ui.Bouton("Envoyer", (_, _) => Envoyer(), true);

        var grille = new Grid();
        grille.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(260) });
        grille.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(320) });
        grille.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

        // colonne 0 : projets
        var c0 = new DockPanel { Margin = new Thickness(16, 20, 8, 12) };
        var t0 = Ui.Texte("Projets", "Texte", 16, true);
        t0.Margin = new Thickness(8, 0, 0, 8);
        DockPanel.SetDock(t0, Dock.Top);
        c0.Children.Add(t0);
        c0.Children.Add(new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = _projets });
        grille.Children.Add(c0);

        // colonne 1 : conversations du projet
        var c1 = new DockPanel { Margin = new Thickness(8, 20, 8, 12) };
        var entete1 = new StackPanel { Margin = new Thickness(8, 0, 0, 8) };
        entete1.Children.Add(_titreProjet);
        var nouvelle = Ui.Bouton("Nouvelle conversation", (_, _) => NouvelleConversation());
        nouvelle.Margin = new Thickness(0, 8, 0, 0);
        nouvelle.HorizontalAlignment = HorizontalAlignment.Left;
        entete1.Children.Add(nouvelle);
        DockPanel.SetDock(entete1, Dock.Top);
        c1.Children.Add(entete1);
        c1.Children.Add(new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = _conversations });
        Grid.SetColumn(c1, 1);
        grille.Children.Add(c1);

        // colonne 2 : chat
        var c2 = new Grid { Margin = new Thickness(8, 20, 20, 16) };
        c2.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        c2.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        c2.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
        c2.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        c2.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        var entete2 = new DockPanel { Margin = new Thickness(0, 0, 0, 8) };
        _travauxBtn.ToolTip = "Arbre des sous-agents de la conversation : état, durée, étapes";
        _travauxBtn.Padding = new Thickness(12, 4, 12, 4);
        _travauxBtn.Checked += (_, _) => { _voletTravaux.Visibility = Visibility.Visible; LireTravaux(); _minuterie.Start(); };
        _travauxBtn.Unchecked += (_, _) => { _voletTravaux.Visibility = Visibility.Collapsed; _minuterie.Stop(); };
        DockPanel.SetDock(_travauxBtn, Dock.Right);
        entete2.Children.Add(_travauxBtn);
        _etatChat.VerticalAlignment = VerticalAlignment.Center;
        entete2.Children.Add(_etatChat);
        c2.Children.Add(entete2);
        _voletTravaux.SetResourceReference(Border.BackgroundProperty, "Surface");
        _voletTravaux.SetResourceReference(Border.BorderBrushProperty, "Ligne");
        _voletTravaux.Child = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = _travaux };
        Grid.SetRow(_voletTravaux, 1);
        c2.Children.Add(_voletTravaux);
        _minuterie.Tick += (_, _) => LireTravaux();
        Unloaded += (_, _) => _minuterie.Stop();
        _defil.Content = _fil;
        Grid.SetRow(_defil, 2);
        c2.Children.Add(_defil);
        Grid.SetRow(_demandes, 3);
        c2.Children.Add(_demandes);

        var saisie = new Grid { Margin = new Thickness(0, 8, 0, 0) };
        saisie.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        saisie.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        saisie.Children.Add(_saisie);
        _envoyer.Margin = new Thickness(8, 0, 0, 0);
        _envoyer.VerticalAlignment = VerticalAlignment.Bottom;
        Grid.SetColumn(_envoyer, 1);
        saisie.Children.Add(_envoyer);
        Grid.SetRow(saisie, 4);
        c2.Children.Add(saisie);
        Grid.SetColumn(c2, 2);
        grille.Children.Add(c2);

        _saisie.KeyDown += (_, e) =>
        {
            if (e.Key == Key.Enter && Keyboard.Modifiers.HasFlag(ModifierKeys.Control))
            {
                e.Handled = true;
                Envoyer();
            }
        };
        _saisie.ToolTip = "Ctrl+Entrée pour envoyer";
        MajEnvoi();
        Content = grille;
    }

    public void Activer(CcsClient client)
    {
        if (_client != client)
        {
            _client = client;
            client.Evenement += (nom, donnees) => Dispatcher.BeginInvoke(new Action(() => SurEvenement(client, nom, donnees)));
        }
        ChargerProjets();
    }

    // ---- projets et conversations --------------------------------------------------------------

    private async void ChargerProjets()
    {
        var client = _client;
        if (client == null) return;
        try
        {
            var r = await client.Appeler("projects.list");
            _projets.Children.Clear();
            var n = 0;
            foreach (var e in r.Liste("entries"))
            {
                var cwd = e.Texte("cwd");
                if (cwd.Length == 0) continue;      // entrée sans dossier : ignorée
                var nom = e.Texte("name");
                var p = new StackPanel { Margin = new Thickness(0, 2, 0, 2) };
                p.Children.Add(Ui.Texte(nom.Length > 0 ? nom : cwd, "Texte", 14, true, false));
                p.Children.Add(Ui.Texte(cwd, "Discret", 11, false, false));
                var dossier = cwd;
                var titre = nom.Length > 0 ? nom : cwd;
                _projets.Children.Add(Ui.Ligne(p, (_, _) => ChoisirProjet(dossier, titre)));
                n++;
            }
            if (n == 0) _projets.Children.Add(Ui.Vide("Aucun projet", "Ouvrez un projet depuis CCS sur le serveur."));
        }
        catch (Exception ex)
        {
            _projets.Children.Clear();
            _projets.Children.Add(Ui.Vide("Projets indisponibles", ex.Message, "Alerte"));
        }
    }

    private async void ChoisirProjet(string cwd, string titre)
    {
        var client = _client;
        if (client == null) return;
        _cwd = cwd;
        _titreProjet.Text = titre;
        _conversations.Children.Clear();
        _conversations.Children.Add(Ui.Texte("Chargement…", "Discret", 13));
        try
        {
            var r = await client.Appeler("projects.list", new JsonObject { ["cwd"] = cwd });
            if (cwd != _cwd) return;
            _conversations.Children.Clear();
            var liste = r.Liste("conversations");
            if (liste.Count == 0)
            {
                _conversations.Children.Add(Ui.Vide("Aucune conversation", "Démarrez-en une avec « Nouvelle conversation »."));
                return;
            }
            foreach (var c in liste)
            {
                var sid = c.Texte("session_id");
                if (sid.Length == 0) continue;
                var titreConv = c.Texte("title");
                if (titreConv.Length == 0) titreConv = c.Texte("first_prompt");
                if (titreConv.Length == 0) titreConv = "(sans titre)";
                var p = new StackPanel { Margin = new Thickness(0, 2, 0, 2) };
                var t = Ui.Texte(titreConv, "Texte", 14, false, false);
                p.Children.Add(t);
                var date = Ui.Date(c.Nombre("updated_at"));
                if (date.Length > 0) p.Children.Add(Ui.Texte(date, "Discret", 11, false, false));
                _conversations.Children.Add(Ui.Ligne(p, (_, _) => OuvrirChat(cwd, sid)));
            }
        }
        catch (Exception ex)
        {
            _conversations.Children.Clear();
            _conversations.Children.Add(Ui.Vide("Conversations indisponibles", ex.Message, "Alerte"));
        }
    }

    private void NouvelleConversation()
    {
        if (_cwd.Length == 0) { _etatChat.Text = "Choisissez d'abord un projet."; return; }
        OuvrirChat(_cwd, "");
    }

    // ---- chat ------------------------------------------------------------------------------------

    private async void OuvrirChat(string cwd, string sessionId)
    {
        var client = _client;
        if (client == null) return;
        var gen = ++_generation;
        _chatId = "";
        _dernierSeq = -1;
        _occupe = false;
        _flux.Clear();
        _nonces.Clear();
        _fil.Children.Clear();
        _demandes.Children.Clear();
        _etatChat.Text = "Ouverture…";
        _travaux.Children.Clear();
        MajEnvoi();
        try
        {
            var p = new JsonObject { ["cwd"] = cwd };
            if (sessionId.Length > 0) p["session_id"] = sessionId;
            var ouvert = await client.Appeler("chat.open", p);
            if (gen != _generation) return;
            var chatId = ouvert.Texte("chat_id");
            if (chatId.Length == 0) throw new RpcException("reponse", "Réponse inattendue du serveur.");
            var seq = ouvert.Nombre("seq");

            // historique (une conversation neuve n'en a pas encore : l'erreur « introuvable » est normale)
            var chemin = ouvert.Texte("path");
            if (chemin.Length > 0)
            {
                try
                {
                    var h = await client.Appeler("conversations.messages", new JsonObject { ["path"] = chemin, ["limit"] = 200 });
                    if (gen != _generation) return;
                    foreach (var m in h.Liste("messages")) AjouterHistorique(m);
                }
                catch (RpcException) { /* pas d'historique */ }
            }

            _chatId = chatId;
            _dernierSeq = seq;
            _etatChat.Text = cwd;
            if (_travauxBtn.IsChecked == true) LireTravaux();
            var att = await client.Appeler("chat.attach", new JsonObject { ["chat_id"] = chatId, ["since"] = seq });
            if (gen != _generation) return;
            foreach (var e in att.Liste("events")) Traiter(e);
            MajEnvoi();
            _saisie.Focus();
        }
        catch (Exception ex)
        {
            if (gen != _generation) return;
            _etatChat.Text = "Ouverture impossible : " + ex.Message;
        }
    }

    private void AjouterHistorique(JsonObject m)
    {
        var role = m.Texte("role");
        var texte = m.Texte("text");
        if (role == "tool")
        {
            var outil = m.Objet("tool");
            AjouterOutil(outil.Texte("name"), outil.Texte("target"));
        }
        else if (role == "note")
        {
            if (texte.Length > 0) AjouterNote(texte);
        }
        else if (texte.Length > 0)
        {
            AjouterBulle(role == "user", texte, m.Nombre("ts", 0));
        }
    }

    /// <summary>Bulle de l'assistant : garde le texte brut et le rend en markdown (regroupé pendant le flux).</summary>
    private sealed class Bulle
    {
        private readonly Border _cadre;
        private string _texte;
        private bool _planifie;
        public Bulle(Border cadre, string texte) { _cadre = cadre; _texte = texte; Rendre(); }
        public void Ajouter(string suite) { _texte += suite; Planifier(); }
        public void Remplacer(string texte) { _texte = texte; Planifier(); }
        private void Planifier()
        {
            if (_planifie) return;
            _planifie = true;
            _cadre.Dispatcher.BeginInvoke(new Action(() => { _planifie = false; Rendre(); }), System.Windows.Threading.DispatcherPriority.Background);
        }
        private void Rendre() => _cadre.Child = MarkdownVue.Rendre(_texte);
    }

    private Bulle AjouterBulle(bool utilisateur, string texte, double ts = 0)
    {
        var b = new Border
        {
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(10),
            Padding = new Thickness(12, 8, 12, 8),
            Margin = new Thickness(utilisateur ? 48 : 0, 4, utilisateur ? 0 : 48, 4),
        };
        b.SetResourceReference(Border.BackgroundProperty, utilisateur ? "Surface2" : "Surface");
        b.SetResourceReference(Border.BorderBrushProperty, "Ligne");
        _fil.Children.Add(b);
        // heure du message, discrète sous la bulle (date complète au survol)
        var quand = Horodatage.Instant(ts);
        var heure = Ui.Texte(Horodatage.Libelle(quand, DateTime.Now), "Discret", 11, false, false);
        heure.ToolTip = Horodatage.Complet(quand);
        heure.HorizontalAlignment = utilisateur ? HorizontalAlignment.Right : HorizontalAlignment.Left;
        heure.Margin = new Thickness(4, 0, 4, 4);
        _fil.Children.Add(heure);
        Defiler();
        if (utilisateur)
        {
            b.Child = Ui.Texte(texte, "Texte", 14);
            return new Bulle(new Border(), "");
        }
        return new Bulle(b, texte);
    }

    private void AjouterOutil(string nom, string cible)
    {
        if (nom.Length == 0) return;
        var t = Ui.Texte("» " + nom + (cible.Length > 0 ? " " + cible : ""), "Discret", 12, false, false);
        t.Margin = new Thickness(6, 2, 0, 2);
        _fil.Children.Add(t);
        Defiler();
    }

    private void AjouterNote(string texte)
    {
        var t = Ui.Texte(texte, "Alerte", 12);
        t.Margin = new Thickness(6, 4, 0, 4);
        _fil.Children.Add(t);
        Defiler();
    }

    /// <summary>Chat affiché (pour ne pas notifier ce que l'on regarde déjà).</summary>
    public string ChatAffiche => _chatId;

    /// <summary>Ouvre la conversation d'un projet (clic sur une notification).</summary>
    public void OuvrirDepuisNotification(string cwd, string sessionId)
    {
        if (_client == null) return;
        _cwd = cwd;
        OuvrirChat(cwd, sessionId);
    }

    private void Defiler() => _defil.ScrollToEnd();

    // ---- volet Travaux -----------------------------------------------------------------------

    private async void LireTravaux()
    {
        var client = _client;
        var chatId = _chatId;
        if (client == null || chatId.Length == 0 || _lectureTravaux) return;
        _lectureTravaux = true;
        try
        {
            var r = await client.Appeler("chat.works", new JsonObject { ["chat_id"] = chatId });
            if (chatId != _chatId) return;
            AfficherTravaux(r);
        }
        catch (Exception ex)
        {
            if (chatId != _chatId) return;
            _travaux.Children.Clear();
            _travaux.Children.Add(Ui.Texte("Travaux indisponibles : " + ex.Message, "Erreur", 13));
        }
        finally { _lectureTravaux = false; }
    }

    private void AfficherTravaux(System.Text.Json.Nodes.JsonNode? r)
    {
        var noeuds = Travaux.Aplatir(r);
        var enCours = noeuds.Count(n => n.Etat == "running");
        _travauxBtn.Content = noeuds.Count == 0 ? "Travaux" : enCours > 0 ? $"Travaux ({enCours} en cours)" : $"Travaux ({noeuds.Count})";
        _travaux.Children.Clear();
        var moteur = r.Texte("engine") switch { "codex" => "Codex", "direct" => "IA locale", _ => "Claude" };
        var racine = new StackPanel { Margin = new Thickness(0, 0, 0, 6) };
        racine.Children.Add(Ui.Texte((r.Texte("state") == "busy" ? "◐ " : "● ") + "Conversation · " + moteur, "Texte", 14, true));
        racine.Children.Add(Ui.Texte(Travaux.FaitsConversation(r, noeuds), "TexteDoux", 12));
        _travaux.Children.Add(racine);
        if (noeuds.Count == 0)
        {
            _travaux.Children.Add(Ui.Texte("Les sous-agents lancés par la conversation apparaîtront ici, en arbre, avec leur état, leur durée et leurs étapes.", "Discret", 12));
            return;
        }
        foreach (var n in noeuds)
        {
            var ligne = new StackPanel { Margin = new Thickness(n.Profondeur * 18, 3, 0, 3) };
            var marque = n.Etat switch { "running" => "◐", "done" => "✓", "failed" => "✕", _ => "■" };
            var couleur = n.Etat switch { "running" => "Alerte", "done" => "Succes", "failed" => "Erreur", _ => "Discret" };
            var titre = new WrapPanel();
            var m = Ui.Texte(marque + " ", couleur, 13, true, false);
            titre.Children.Add(m);
            titre.Children.Add(Ui.Texte(n.Nom, "Texte", 13, true, false));
            if (n.Type.Length > 0 && n.Type != "general-purpose") titre.Children.Add(Ui.Texte("  " + n.Type, "Discret", 12, false, false));
            ligne.Children.Add(titre);
            ligne.Children.Add(Ui.Texte(Travaux.Faits(n), "TexteDoux", 12));
            if (n.Etat == "running" && n.Derniere.Length > 0) ligne.Children.Add(Ui.Texte(n.Derniere, "Discret", 12, false, false));
            if (n.Resume.Length > 0) ligne.ToolTip = n.Resume;
            _travaux.Children.Add(ligne);
        }
    }

    // ---- événements du serveur ---------------------------------------------------------------

    private void SurEvenement(CcsClient client, string nom, JsonObject donnees)
    {
        if (client != _client || nom != "chat.event") return;
        if (_chatId.Length == 0 || donnees.Texte("chat_id") != _chatId) return;
        Traiter(donnees);
    }

    /// <summary>Un événement de chat : « {seq, event:{type, …}} ». Les déjà vus (seq) sont ignorés.</summary>
    private void Traiter(JsonObject donnees)
    {
        var seq = donnees.Nombre("seq", -1);
        if (seq >= 0)
        {
            if (seq <= _dernierSeq) return;
            _dernierSeq = seq;
        }
        var ev = donnees.Objet("event");
        if (ev == null) return;
        var ts = donnees.Nombre("ts", 0);                // heure de l'événement (rattrapage du tampon)
        switch (ev.Texte("type"))
        {
            case "TextDelta":
                {
                    var id = ev.Texte("msg_id");
                    if (!_flux.TryGetValue(id, out var t))
                    {
                        t = AjouterBulle(false, "", ts);
                        _flux[id] = t;
                    }
                    t.Ajouter(ev.Texte("text"));
                    Defiler();
                    break;
                }
            case "AssistantText":
                {
                    var id = ev.Texte("msg_id");
                    if (_flux.TryGetValue(id, out var t)) t.Remplacer(ev.Texte("text"));
                    else if (ev.Texte("text").Length > 0) _flux[id] = AjouterBulle(false, ev.Texte("text"), ts);
                    Defiler();
                    break;
                }
            case "ToolUse":
                {
                    var entree = ev.Objet("input");
                    var cible = entree.Texte("file_path");
                    if (cible.Length == 0) cible = entree.Texte("command");
                    if (cible.Length == 0) cible = entree.Texte("pattern");
                    AjouterOutil(ev.Texte("name"), cible);
                    break;
                }
            case "UserSent":
                {
                    var nonce = ev.Texte("nonce");
                    if (_nonces.Remove(nonce)) break;            // déjà affiché à l'envoi
                    var texte = ev.Texte("text");
                    if (texte.Length > 0) AjouterBulle(true, texte, ts);
                    break;
                }
            case "PermissionRequest":
                AfficherDemande(ev);
                break;
            case "TurnResult":
                _occupe = false;
                _flux.Clear();
                if (!ev.Bool("ok", true) && ev.Texte("text").Length > 0) AjouterNote(ev.Texte("text"));
                MajEnvoi();
                break;
            case "Notice":
                if (ev.Texte("text").Length > 0) AjouterNote(ev.Texte("text"));
                break;
            case "ProcessExited":
                _occupe = false;
                AjouterNote("Le processus de la conversation s'est arrêté.");
                MajEnvoi();
                break;
        }
    }

    private void AfficherDemande(JsonObject ev)
    {
        var requete = ev.Texte("request_id");
        if (requete.Length == 0) return;
        var p = new StackPanel();
        p.Children.Add(Ui.Texte("Autorisation demandée : " + ev.Texte("display_name"), "Alerte", 14, true));
        var desc = ev.Texte("description");
        if (desc.Length > 0) p.Children.Add(Ui.Texte(desc, "TexteDoux", 13));
        var boutons = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 8, 0, 0) };
        var carte = Ui.Carte(p);
        carte.Margin = new Thickness(0, 4, 0, 4);
        void Repondre(string decision)
        {
            _demandes.Children.Remove(carte);
            RepondreDemande(requete, decision);
        }
        var autoriser = Ui.Bouton("Autoriser", (_, _) => Repondre("allow"), true);
        autoriser.Margin = new Thickness(0, 0, 8, 0);
        boutons.Children.Add(autoriser);
        var toujours = Ui.Bouton("Toujours", (_, _) => Repondre("always"));
        toujours.Margin = new Thickness(0, 0, 8, 0);
        boutons.Children.Add(toujours);
        boutons.Children.Add(Ui.Bouton("Refuser", (_, _) => Repondre("deny")));
        p.Children.Add(boutons);
        _demandes.Children.Add(carte);
    }

    private async void RepondreDemande(string requete, string decision)
    {
        var client = _client;
        if (client == null) return;
        try
        {
            await client.Appeler("chat.answer", new JsonObject { ["request_id"] = requete, ["decision"] = decision, ["message"] = "" });
        }
        catch (Exception ex)
        {
            AjouterNote("Réponse non transmise : " + ex.Message);
        }
    }

    // ---- envoi -----------------------------------------------------------------------------------

    private void MajEnvoi()
    {
        var pret = _chatId.Length > 0 && !_occupe;
        _envoyer.IsEnabled = pret;
        _saisie.IsEnabled = _chatId.Length > 0;
        _travauxBtn.IsEnabled = _chatId.Length > 0;
    }

    private async void Envoyer()
    {
        var client = _client;
        var texte = _saisie.Text.Trim();
        if (client == null || _chatId.Length == 0 || _occupe || texte.Length == 0) return;
        var nonce = Guid.NewGuid().ToString("N");
        _nonces.Add(nonce);
        _saisie.Clear();
        AjouterBulle(true, texte);
        _occupe = true;
        MajEnvoi();
        try
        {
            await client.Appeler("chat.send", new JsonObject
            {
                ["chat_id"] = _chatId,
                ["text"] = texte,
                ["shown"] = texte,
                ["nonce"] = nonce,
                ["uuid"] = Guid.NewGuid().ToString(),
                ["images"] = new JsonArray(),
            }, 60000);
        }
        catch (Exception ex)
        {
            _nonces.Remove(nonce);
            _occupe = false;
            AjouterNote("Le message n'est pas parti : " + ex.Message);
            _saisie.Text = texte;
            MajEnvoi();
        }
    }
}
