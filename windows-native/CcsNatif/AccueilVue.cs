using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using CcsNatif.Core;

namespace CcsNatif;

/// <summary>Accueil : une carte par compte Claude (jauges d'usage), d'après « accounts.cards ».</summary>
public sealed class AccueilVue : UserControl, IVue
{
    private readonly StackPanel _racine = new();
    private readonly WrapPanel _cartes = new();
    private readonly StackPanel _connexions = new() { Visibility = Visibility.Collapsed };
    private readonly OpenAiVue _openai = new();
    private readonly TextBlock _info = Ui.Texte("", "Discret", 13);
    private CcsClient? _client;

    public AccueilVue()
    {
        _racine.Children.Add(Ui.EnTete("Accueil", "Comptes et limites d'usage", (_, _) => Charger()));
        _racine.Children.Add(_info);
        _racine.Children.Add(_cartes);
        _racine.Children.Add(_connexions);
        _racine.Children.Add(_openai.Racine);
        Content = Ui.Page(_racine);
    }

    public void Activer(CcsClient client)
    {
        if (_client != client)
        {
            _client = client;
            client.Reconnecte += () => Dispatcher.BeginInvoke(new Action(Charger));
        }
        Charger();
    }

    private async void Charger()
    {
        var client = _client;
        if (client == null) return;
        _info.Text = "Chargement…";
        try
        {
            var r = await client.Appeler("accounts.cards");
            Afficher(r);
            await ChargerConnexions(client);
            await _openai.Charger(client);     // OpenAI et Codex (phase 105) : cachée si refusé
        }
        catch (Exception ex)
        {
            _cartes.Children.Clear();
            _info.Text = "Impossible de charger les comptes : " + ex.Message;
        }
    }

    /// <summary>Tableau des connexions (phase 104) : réservé au super-administrateur, section cachée si refusé.</summary>
    private async Task ChargerConnexions(CcsClient client)
    {
        try
        {
            var r = await client.Appeler("connections.board");
            _connexions.Children.Clear();
            _connexions.Children.Add(ConnexionsVue.Construire(Connexions.Lire(r)));
            _connexions.Visibility = Visibility.Visible;
        }
        catch (Exception)
        {
            _connexions.Visibility = Visibility.Collapsed;
        }
    }

    private void Afficher(JsonNode r)
    {
        _cartes.Children.Clear();
        var cartes = r.Liste("cards");
        var chats = (int)r.Nombre("running_chats");
        _info.Text = chats > 0 ? chats + " conversation(s) en cours" : "";
        if (cartes.Count == 0)
        {
            _cartes.Children.Add(Ui.Vide("Aucun compte", "Ajoutez un compte Claude depuis l'application CCS sur le serveur."));
            return;
        }
        foreach (var c in cartes) _cartes.Children.Add(Ui.Carte(Contenu(c), 340));
    }

    private static UIElement Contenu(JsonObject c)
    {
        var p = new StackPanel();
        var nom = c.Texte("name");
        p.Children.Add(Ui.Texte(nom.Length > 0 ? nom : "Compte", "Texte", 16, true));
        var plan = c.Texte("plan");
        var email = c.Texte("email");
        if (plan.Length > 0) p.Children.Add(Ui.Texte(plan, "TexteDoux", 13));
        if (email.Length > 0) p.Children.Add(Ui.Texte(email, "Discret", 12, false, false));
        if (c.Bool("active")) p.Children.Add(Ui.Texte("Compte actif", "Succes", 12, true));

        var jauges = c.Liste("main");
        foreach (var j in jauges)
        {
            var pc = j.Nombre("percent");
            var ligne = new Grid { Margin = new Thickness(0, 10, 0, 0) };
            ligne.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            ligne.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            ligne.Children.Add(Ui.Texte(j.Texte("label"), "TexteDoux", 13));
            var val = Ui.Texte(Math.Round(pc) + " %", "Texte", 13, true);
            Grid.SetColumn(val, 1);
            ligne.Children.Add(val);
            p.Children.Add(ligne);
            p.Children.Add(Ui.Barre(pc));
            var reset = j.Texte("reset");
            if (reset.Length > 0) p.Children.Add(Ui.Texte("Renouvellement : " + reset, "Discret", 12));
        }

        var st = c.Objet("status");
        var texte = st.Texte("text");
        if (texte.Length > 0)
        {
            var kind = st.Texte("kind");
            var couleur = kind == "error" ? "Erreur" : kind == "warn" || kind == "warning" ? "Alerte" : "TexteDoux";
            var t = Ui.Texte(texte, couleur, 12);
            t.Margin = new Thickness(0, 10, 0, 0);
            p.Children.Add(t);
        }
        var err = c.Texte("error_raw");
        if (err.Length > 0)
        {
            var t = Ui.Texte(err, "Erreur", 12);
            t.Margin = new Thickness(0, 6, 0, 0);
            p.Children.Add(t);
        }
        return p;
    }
}
