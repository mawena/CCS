using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using CcsNatif.Core;

namespace CcsNatif;

/// <summary>Carte « OpenAI et Codex » (phase 105) : jetons et limites Codex, dépenses de l'API, clé d'administration, budget.
/// Réservée au super-administrateur : cachée si le serveur refuse ou ne connaît pas la méthode.</summary>
public sealed class OpenAiVue
{
    private readonly StackPanel _racine = new() { Visibility = Visibility.Collapsed };
    private readonly TextBlock _retour = Ui.Texte("", "Discret", 12);
    private CcsClient? _client;
    private bool _occupe;

    public UIElement Racine => _racine;

    /// <summary>Charge l'usage (lecture seule) ; la carte reste cachée en cas d'échec.</summary>
    public async Task Charger(CcsClient client)
    {
        _client = client;
        try
        {
            var u = OpenAi.Lire(await client.Appeler("openai.usage"));
            if (u == null) { _racine.Visibility = Visibility.Collapsed; return; }
            Afficher(u, "");
        }
        catch (Exception)
        {
            _racine.Visibility = Visibility.Collapsed;
        }
    }

    /// <summary>Appelle une méthode puis redessine avec le nouvel état ; « videz » est le champ de clé à vider après succès.</summary>
    private async Task Agir(string methode, JsonObject parametres, string succes, PasswordBox? videz = null)
    {
        if (_occupe || _client == null) return;
        _occupe = true;
        Retour("En cours…", "Discret");
        try
        {
            var r = await _client.Appeler(methode, parametres);
            var u = OpenAi.Lire(r);
            if (u == null) { Retour("Réponse inattendue du serveur.", "Erreur"); return; }
            videz?.Clear();
            Afficher(u, succes);
        }
        catch (RpcException ex)
        {
            Retour(ex.Message, "Erreur");
        }
        catch (Exception)
        {
            Retour("L'opération a échoué, réessaie.", "Erreur");
        }
        finally
        {
            _occupe = false;
        }
    }

    private void Retour(string texte, string pinceau)
    {
        _retour.Text = texte;
        _retour.SetResourceReference(TextBlock.ForegroundProperty, pinceau);
    }

    private void Afficher(UsageOpenAi u, string message)
    {
        var p = new StackPanel();
        var entete = new Grid();
        entete.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        entete.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        entete.Children.Add(Ui.Texte("OpenAI et Codex", "Texte", 18, true));
        var actualiser = Ui.Bouton("Actualiser", async (_, _) =>
            await Agir("openai.usage", new JsonObject { ["refresh"] = true }, "Relevé actualisé."));
        Grid.SetColumn(actualiser, 1);
        entete.Children.Add(actualiser);
        p.Children.Add(entete);

        var colonnes = new Grid { Margin = new Thickness(0, 12, 0, 0) };
        colonnes.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star), MinWidth = 260 });
        colonnes.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star), MinWidth = 260 });
        var gauche = ColonneCodex(u);
        var droite = ColonneApi(u);
        gauche.Margin = new Thickness(0, 0, 24, 0);
        Grid.SetColumn(droite, 1);
        colonnes.Children.Add(gauche);
        colonnes.Children.Add(droite);
        p.Children.Add(new ScrollViewer
        {
            HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
            VerticalScrollBarVisibility = ScrollBarVisibility.Disabled,
            Content = colonnes,
        });

        _retour.Margin = new Thickness(0, 10, 0, 0);
        if (_retour.Parent is Panel ancien) ancien.Children.Remove(_retour);   // un élément n'a qu'un parent
        Retour(message, message.Length > 0 ? "Succes" : "Discret");
        p.Children.Add(_retour);

        _racine.Children.Clear();
        _racine.Children.Add(Ui.Carte(p));
        _racine.Visibility = Visibility.Visible;
    }

    private static StackPanel ColonneCodex(UsageOpenAi u)
    {
        var c = new StackPanel();
        c.Children.Add(Ui.Texte(OpenAi.TitreCodex, "Texte", 14, true));
        var stats = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 6, 0, 8) };
        stats.Children.Add(Stat("Aujourd'hui", OpenAi.Jetons(u.JetonsJour), "jetons"));
        stats.Children.Add(Stat("Ce mois", OpenAi.Jetons(u.JetonsMois), OpenAi.Sessions(u.Sessions)));
        c.Children.Add(stats);
        foreach (var l in u.Limites)
            c.Children.Add(Jauge("Limite " + l.Nom, l.Pourcent, OpenAi.Remise(l.Remise)));
        if (u.Limites.Count == 0) c.Children.Add(Ui.Texte(OpenAi.SansLimites, "Discret", 12));
        return c;
    }

    private StackPanel ColonneApi(UsageOpenAi u)
    {
        var c = new StackPanel();
        c.Children.Add(Ui.Texte(OpenAi.TitreApi, "Texte", 14, true));
        if (u.Cle)
        {
            var stats = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 6, 0, 8) };
            stats.Children.Add(Stat("Ce mois", OpenAi.Dollars(u.DepensesMois), ""));
            stats.Children.Add(Stat("Aujourd'hui", OpenAi.Dollars(u.DepensesJour), ""));
            c.Children.Add(stats);
            if (u.Budget is > 0)
                c.Children.Add(Jauge("Budget du mois", u.BudgetPourcent,
                    $"{OpenAi.Dollars(u.DepensesMois)} sur {OpenAi.Dollars(u.Budget)}"));
            if (u.Erreur.Length > 0) c.Children.Add(Ui.Texte(u.Erreur, "Erreur", 12));
            var age = OpenAi.ReleveTexte(u.Releve, Connexions.Maintenant());
            if (age.Length > 0) c.Children.Add(Ui.Texte(age, "Discret", 12));
        }
        else
        {
            var t = Ui.Texte(OpenAi.SansCle, "Discret", 12);
            t.Margin = new Thickness(0, 6, 0, 8);
            c.Children.Add(t);
        }

        var cle = new PasswordBox { MinWidth = 200, ToolTip = "Clé d'administration OpenAI (sk-admin-…)" };
        var enregistrer = Ui.Bouton(u.Cle ? "Remplacer" : "Enregistrer", async (_, _) =>
        {
            if (cle.Password.Trim().Length == 0) { Retour("Colle d'abord la clé.", "Erreur"); return; }
            await Agir("openai.key", new JsonObject { ["key"] = cle.Password }, "Clé enregistrée.", cle);
        });
        var ligneCle = new DockPanel { Margin = new Thickness(0, 8, 0, 0) };
        DockPanel.SetDock(enregistrer, Dock.Right);
        enregistrer.Margin = new Thickness(6, 0, 0, 0);
        if (u.Cle)
        {
            var effacer = Ui.Bouton("Effacer", async (_, _) =>
                await Agir("openai.key", new JsonObject { ["key"] = "" }, "Clé effacée."));
            effacer.Margin = new Thickness(6, 0, 0, 0);
            DockPanel.SetDock(effacer, Dock.Right);
            ligneCle.Children.Add(effacer);
        }
        ligneCle.Children.Add(enregistrer);
        ligneCle.Children.Add(cle);
        c.Children.Add(ligneCle);

        var legende = Ui.Texte("Budget mensuel (dollars, vide pour aucun)", "Discret", 12);
        legende.Margin = new Thickness(0, 12, 0, 0);
        c.Children.Add(legende);
        var budget = new TextBox { MinWidth = 120, Text = u.Budget is > 0 ? u.Budget.Value.ToString("0.##", System.Globalization.CultureInfo.InvariantCulture) : "", ToolTip = "Budget mensuel en dollars" };
        var fixer = Ui.Bouton("Fixer", async (_, _) =>
        {
            if (!OpenAi.LireBudget(budget.Text, out var montant, out var msg)) { Retour(msg, "Erreur"); return; }
            await Agir("openai.budget", new JsonObject { ["amount"] = montant }, msg);
        });
        fixer.Margin = new Thickness(6, 0, 0, 0);
        var ligneBudget = new DockPanel { Margin = new Thickness(0, 4, 0, 0) };
        DockPanel.SetDock(fixer, Dock.Right);
        ligneBudget.Children.Add(fixer);
        ligneBudget.Children.Add(budget);
        c.Children.Add(ligneBudget);

        var note = Ui.Texte(OpenAi.NoteAlertes, "Discret", 12);
        note.Margin = new Thickness(0, 10, 0, 0);
        c.Children.Add(note);
        return c;
    }

    private static FrameworkElement Stat(string libelle, string valeur, string sous)
    {
        var s = new StackPanel { Margin = new Thickness(0, 0, 28, 0) };
        s.Children.Add(Ui.Texte(libelle, "Discret", 12));
        s.Children.Add(Ui.Texte(valeur, "Texte", 20, true));
        if (sous.Length > 0) s.Children.Add(Ui.Texte(sous, "Discret", 12));
        return s;
    }

    /// <summary>Libellé et pourcentage (couleur d'état dès 80 %), barre, détail.</summary>
    private static FrameworkElement Jauge(string libelle, double? pct, string detail)
    {
        var niveau = OpenAi.Niveau(pct);
        var g = new StackPanel { Margin = new Thickness(0, 4, 0, 8) };
        var tete = new DockPanel();
        var val = Ui.Texte(OpenAi.Pourcent(pct), OpenAi.Pinceau(niveau), 13, true, false);
        DockPanel.SetDock(val, Dock.Right);
        tete.Children.Add(val);
        tete.Children.Add(Ui.Texte(libelle, "Texte", 13));
        g.Children.Add(tete);
        g.Children.Add(Ui.Barre(OpenAi.Remplissage(pct)));
        if (detail.Length > 0) g.Children.Add(Ui.Texte(detail, "Discret", 12));
        return g;
    }
}
