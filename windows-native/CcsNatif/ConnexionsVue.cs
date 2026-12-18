using System.Windows;
using System.Windows.Controls;
using CcsNatif.Core;

namespace CcsNatif;

/// <summary>Section « Connexions » (phase 104) : alertes puis tableau machines × (Claude, Codex, clés).</summary>
public static class ConnexionsVue
{
    public static UIElement Construire(TableauConnexions? t)
    {
        var p = new StackPanel();
        var entete = new StackPanel { Orientation = Orientation.Horizontal };
        entete.Children.Add(Ui.Texte("Connexions", "Texte", 18, true));
        p.Children.Add(entete);
        if (t == null)
        {
            p.Children.Add(Ui.Texte(Connexions.Vide, "Discret", 13));
            return Ui.Carte(p);
        }
        var age = Connexions.Anciennete(t.Releve, Connexions.Maintenant());
        if (age.Length > 0)
        {
            var a = Ui.Texte("relevé " + age, "Discret", 12);
            a.Margin = new Thickness(10, 6, 0, 0);
            entete.Children.Add(a);
        }

        if (t.Alertes.Count == 0)
        {
            var ok = Ui.Texte(Connexions.EnOrdre, "Succes", 13, true);
            ok.Margin = new Thickness(0, 8, 0, 0);
            p.Children.Add(ok);
        }
        foreach (var al in t.Alertes)
        {
            var l = Ui.Texte((al.Niveau == "info" ? "○ " : "● ") + al.Texte, Connexions.PinceauAlerte(al.Niveau), 13);
            l.Margin = new Thickness(0, 6, 0, 0);
            p.Children.Add(l);
        }

        var grille = new Grid { Margin = new Thickness(0, 14, 0, 0) };
        var colonnes = 3 + t.Fournisseurs.Count;
        for (var c = 0; c < colonnes; c++)
            grille.ColumnDefinitions.Add(new ColumnDefinition
            {
                Width = c == 0 ? GridLength.Auto : new GridLength(1, GridUnitType.Star),
                MinWidth = c == 0 ? 90 : 150,
            });
        var titres = new List<string> { "Machine", "Claude", "Codex" };
        titres.AddRange(t.Fournisseurs.Select(f => "Clé " + f));
        grille.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        for (var c = 0; c < titres.Count; c++) Poser(grille, Ui.Texte(titres[c], "Discret", 12, true), 0, c);

        var r = 1;
        foreach (var l in t.Lignes)
        {
            grille.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            Poser(grille, Ui.Texte(l.Machine, "Texte", 13, true), r, 0);
            Poser(grille, Cellule(l.Claude), r, 1);
            Poser(grille, Cellule(l.Codex), r, 2);
            for (var k = 0; k < l.Cles.Count; k++) Poser(grille, Cellule(l.Cles[k]), r, 3 + k);
            r++;
        }
        foreach (var u in t.Injoignables)
        {
            grille.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            Poser(grille, Ui.Texte(u.Id, "Discret", 13, true), r, 0);
            var cel = Cellule(new CelluleConnexion("unreachable", u.Raison));
            Grid.SetColumnSpan(cel, Math.Max(1, colonnes - 1));
            Poser(grille, cel, r, 1);
            r++;
        }
        p.Children.Add(new ScrollViewer
        {
            HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
            VerticalScrollBarVisibility = ScrollBarVisibility.Disabled,
            Content = grille,
        });
        return Ui.Carte(p);
    }

    private static void Poser(Grid g, UIElement e, int ligne, int colonne)
    {
        if (e is FrameworkElement fe) fe.Margin = new Thickness(0, 0, 16, 10);
        Grid.SetRow(e, ligne);
        Grid.SetColumn(e, colonne);
        g.Children.Add(e);
    }

    /// <summary>Point coloré + libellé de l'état (le texte porte l'information, pas seulement la couleur), puis le détail.</summary>
    private static FrameworkElement Cellule(CelluleConnexion c)
    {
        var pinceau = Connexions.Pinceau(c.Etat);
        var ligne = new StackPanel { Orientation = Orientation.Horizontal };
        ligne.Children.Add(Ui.Texte("● ", pinceau, 13, false, false));
        ligne.Children.Add(Ui.Texte(Connexions.Etat(c.Etat), pinceau, 13, true, false));
        var p = new StackPanel();
        p.Children.Add(ligne);
        if (c.Detail.Length > 0) p.Children.Add(Ui.Texte(c.Detail, "Discret", 12));
        return p;
    }
}
