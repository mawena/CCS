using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace CcsNatif;

/// <summary>Petits constructeurs d'interface (charte Graphite) : pas de XAML, donc moins de risque d'erreur.</summary>
public static class Ui
{
    /// <summary>Texte ; « couleur » est le nom d'un pinceau du thème (Texte, TexteDoux, Discret, Succes, Alerte, Erreur…).</summary>
    public static TextBlock Texte(string texte, string couleur = "Texte", double taille = 14, bool gras = false, bool retour = true)
    {
        var t = new TextBlock
        {
            Text = texte,
            FontSize = taille,
            TextWrapping = retour ? TextWrapping.Wrap : TextWrapping.NoWrap,
            TextTrimming = retour ? TextTrimming.None : TextTrimming.CharacterEllipsis,
        };
        if (gras) t.FontWeight = FontWeights.SemiBold;
        t.SetResourceReference(TextBlock.ForegroundProperty, couleur);
        return t;
    }

    /// <summary>Carte : surface, filet fin, rayon 12.</summary>
    public static Border Carte(UIElement contenu, double largeur = 0)
    {
        var b = new Border
        {
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(12),
            Padding = new Thickness(16),
            Margin = new Thickness(0, 0, 12, 12),
            Child = contenu,
        };
        if (largeur > 0) b.Width = largeur;
        b.SetResourceReference(Border.BackgroundProperty, "Surface");
        b.SetResourceReference(Border.BorderBrushProperty, "Ligne");
        return b;
    }

    public static Button Bouton(string texte, RoutedEventHandler clic, bool principal = false)
    {
        var b = new Button { Content = texte };
        if (principal) b.Style = (Style)Application.Current.FindResource("Principal");
        b.Click += clic;
        return b;
    }

    /// <summary>Ligne cliquable d'une liste ; le contenu est fourni par l'appelant.</summary>
    public static Button Ligne(UIElement contenu, RoutedEventHandler clic, object? donnee = null)
    {
        var b = new Button
        {
            Style = (Style)Application.Current.FindResource("Ligne"),
            Content = contenu,
            Tag = donnee,
            HorizontalContentAlignment = HorizontalAlignment.Stretch,
        };
        b.Click += clic;
        return b;
    }

    /// <summary>En-tête de page : titre à gauche, bouton « Actualiser » à droite.</summary>
    public static Grid EnTete(string titre, string sousTitre, RoutedEventHandler actualiser)
    {
        var g = new Grid { Margin = new Thickness(0, 0, 0, 16) };
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        var p = new StackPanel();
        p.Children.Add(Texte(titre, "Texte", 22, true));
        if (sousTitre.Length > 0) p.Children.Add(Texte(sousTitre, "Discret", 13));
        g.Children.Add(p);
        var b = Bouton("Actualiser", actualiser);
        Grid.SetColumn(b, 1);
        b.VerticalAlignment = VerticalAlignment.Top;
        g.Children.Add(b);
        return g;
    }

    /// <summary>État vide ou erreur : une phrase qui dit quoi faire.</summary>
    public static UIElement Vide(string titre, string detail, string couleur = "TexteDoux")
    {
        var p = new StackPanel { Margin = new Thickness(0, 8, 0, 8) };
        p.Children.Add(Texte(titre, couleur, 14, true));
        if (detail.Length > 0) p.Children.Add(Texte(detail, "Discret", 13));
        return p;
    }

    /// <summary>Barre de progression plate : couleur d'état (Texte, Alerte, Erreur) selon le niveau.</summary>
    public static UIElement Barre(double pourcent)
    {
        var p = Math.Clamp(pourcent, 0, 100);
        var g = new Grid { Height = 6, Margin = new Thickness(0, 4, 0, 2) };
        var piste = new Border { CornerRadius = new CornerRadius(3) };
        piste.SetResourceReference(Border.BackgroundProperty, "Surface2");
        g.Children.Add(piste);

        var remplissage = new Grid();
        remplissage.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(p, GridUnitType.Star) });
        remplissage.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(100 - p, GridUnitType.Star) });
        var plein = new Border { CornerRadius = new CornerRadius(3) };
        plein.SetResourceReference(Border.BackgroundProperty, p >= 95 ? "Erreur" : p >= 80 ? "Alerte" : "Accent");
        remplissage.Children.Add(plein);
        g.Children.Add(remplissage);
        return g;
    }

    /// <summary>Date locale courte d'un horodatage en secondes (epoch).</summary>
    public static string Date(double secondes)
    {
        if (secondes <= 0) return "";
        try { return DateTimeOffset.FromUnixTimeSeconds((long)secondes).ToLocalTime().ToString("dd/MM HH:mm"); }
        catch (ArgumentOutOfRangeException) { return ""; }
    }

    /// <summary>Page défilante pleine largeur, contenu aligné à gauche.</summary>
    public static ScrollViewer Page(UIElement contenu) => new()
    {
        VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
        Content = contenu,
        Padding = new Thickness(28, 24, 28, 24),
    };
}
