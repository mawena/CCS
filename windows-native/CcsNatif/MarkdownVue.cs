using System.Diagnostics;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Media;
using CcsNatif.Core;

namespace CcsNatif;

/// <summary>
/// Rendu des blocs de <see cref="Markdown"/> (charte Graphite) : texte en TextBlock avec Run, Bold, Italic
/// et Hyperlink ; code en police monospace sur fond distinct ; liens en encre soulignée (pas de bleu).
/// </summary>
public static class MarkdownVue
{
    private static readonly FontFamily Mono = new("Cascadia Mono, Consolas, Courier New");

    public static StackPanel Rendre(string? texte)
    {
        var pile = new StackPanel();
        foreach (var b in Markdown.Analyser(texte))
        {
            var e = Bloc(b);
            if (e != null) pile.Children.Add(e);
        }
        return pile;
    }

    private static UIElement? Bloc(BlocMarkdown b)
    {
        switch (b)
        {
            case BlocTitre t:
                {
                    var taille = t.Niveau switch { 1 => 20.0, 2 => 17.0, 3 => 15.5, _ => 14.0 };
                    var tb = Texte("Texte", taille, new Thickness(0, t.Niveau <= 2 ? 10 : 6, 0, 4));
                    Remplir(tb, t.Segments);
                    tb.FontWeight = FontWeights.SemiBold;
                    return tb;
                }
            case BlocParagraphe p:
                {
                    var tb = Texte("Texte", 14, new Thickness(0, 3, 0, 3));
                    Remplir(tb, p.Segments);
                    return tb;
                }
            case BlocCode c:
                return Code(c);
            case BlocListe l:
                {
                    var pile = new StackPanel { Margin = new Thickness(0, 3, 0, 3) };
                    foreach (var el in l.Elements)
                    {
                        var g = new Grid { Margin = new Thickness(el.Niveau * 20, 1, 0, 1) };
                        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(22) });
                        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
                        var m = Texte("Discret", 14, new Thickness(0));
                        m.Text = el.Marqueur;
                        g.Children.Add(m);
                        var tb = Texte("Texte", 14, new Thickness(0));
                        Remplir(tb, el.Segments);
                        Grid.SetColumn(tb, 1);
                        g.Children.Add(tb);
                        pile.Children.Add(g);
                    }
                    return pile;
                }
            case BlocCitation q:
                {
                    var tb = Texte("TexteDoux", 14, new Thickness(0));
                    Remplir(tb, q.Segments);
                    var bord = new Border
                    {
                        BorderThickness = new Thickness(3, 0, 0, 0),
                        Padding = new Thickness(10, 2, 0, 2),
                        Margin = new Thickness(0, 4, 0, 4),
                        Child = tb,
                    };
                    bord.SetResourceReference(Border.BorderBrushProperty, "LigneForte");
                    return bord;
                }
            case BlocRegle:
                {
                    var r = new Border { Height = 1, Margin = new Thickness(0, 8, 0, 8) };
                    r.SetResourceReference(Border.BackgroundProperty, "Ligne");
                    return r;
                }
        }
        return null;
    }

    private static TextBlock Texte(string couleur, double taille, Thickness marge)
    {
        var tb = new TextBlock { FontSize = taille, TextWrapping = TextWrapping.Wrap, Margin = marge };
        tb.SetResourceReference(TextBlock.ForegroundProperty, couleur);
        return tb;
    }

    /// <summary>Bloc de code : fond distinct, monospace, en-tête avec la langue et « Copier ».</summary>
    private static UIElement Code(BlocCode c)
    {
        var corps = new TextBlock
        {
            Text = c.Texte,
            FontFamily = Mono,
            FontSize = 12.5,
            TextWrapping = TextWrapping.Wrap,
            Padding = new Thickness(12, 8, 12, 10),
        };
        corps.SetResourceReference(TextBlock.ForegroundProperty, "Texte");

        var entete = new DockPanel { Margin = new Thickness(12, 4, 6, 0) };
        var copier = new Button
        {
            Content = "Copier",
            FontSize = 11,
            Padding = new Thickness(8, 1, 8, 1),
            Margin = new Thickness(0),
        };
        copier.Click += (_, _) =>
        {
            try { Clipboard.SetText(c.Texte); copier.Content = "Copié"; }
            catch (Exception) { copier.Content = "Échec"; }
        };
        DockPanel.SetDock(copier, Dock.Right);
        entete.Children.Add(copier);
        var langue = Ui.Texte(c.Langue.Length > 0 ? c.Langue : "code", "Discret", 11, false, false);
        langue.VerticalAlignment = VerticalAlignment.Center;
        entete.Children.Add(langue);

        var pile = new StackPanel();
        pile.Children.Add(entete);
        pile.Children.Add(corps);
        var bord = new Border
        {
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(8),
            Margin = new Thickness(0, 6, 0, 6),
            Child = pile,
        };
        bord.SetResourceReference(Border.BackgroundProperty, "Surface2");
        bord.SetResourceReference(Border.BorderBrushProperty, "Ligne");
        return bord;
    }

    /// <summary>Remplit les segments en ligne d'un TextBlock ; les retours à la ligne deviennent des LineBreak.</summary>
    private static void Remplir(TextBlock tb, IEnumerable<Segment> segments)
    {
        foreach (var s in segments)
        {
            Inline contenu;
            if (s.Url != null)
            {
                var h = new Hyperlink(new Run(s.Texte)) { ToolTip = s.Url, Cursor = System.Windows.Input.Cursors.Hand };
                h.SetResourceReference(TextElement.ForegroundProperty, "Texte");
                var url = s.Url;
                h.Click += (_, _) => Ouvrir(url);
                contenu = h;
            }
            else if (s.Code)
            {
                var r = new Run(s.Texte) { FontFamily = Mono, FontSize = tb.FontSize - 1 };
                r.SetResourceReference(TextElement.BackgroundProperty, "AccentDoux");
                contenu = r;
            }
            else
            {
                var morceaux = s.Texte.Split('\n');
                var span = new Span();
                for (var i = 0; i < morceaux.Length; i++)
                {
                    if (i > 0) span.Inlines.Add(new LineBreak());
                    if (morceaux[i].Length > 0) span.Inlines.Add(new Run(morceaux[i]));
                }
                contenu = span;
            }
            if (s.Gras) contenu = new Bold(contenu);
            if (s.Italique) contenu = new Italic(contenu);
            tb.Inlines.Add(contenu);
        }
    }

    private static void Ouvrir(string url)
    {
        if (!Markdown.LienSur(url, out var uri) || uri == null) return;
        try { Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute = true }); }
        catch (Exception) { /* pas de navigateur : rien à faire */ }
    }
}
