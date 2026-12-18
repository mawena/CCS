using CcsNatif.Core;
using Xunit;

namespace CcsNatif.Tests;

public class MarkdownTests
{
    [Fact]
    public void Titre_et_paragraphe()
    {
        var b = Markdown.Analyser("## Bilan\n\nTout va bien.");
        var t = Assert.IsType<BlocTitre>(b[0]);
        Assert.Equal(2, t.Niveau);
        Assert.Equal("Bilan", t.Segments[0].Texte);
        Assert.IsType<BlocParagraphe>(b[1]);
    }

    [Fact]
    public void Gras_italique_et_code_en_ligne()
    {
        var s = Markdown.Segments("un **gras**, un *italique* et `code` ici");
        Assert.Contains(s, x => x.Texte == "gras" && x.Gras && !x.Italique);
        Assert.Contains(s, x => x.Texte == "italique" && x.Italique && !x.Gras);
        Assert.Contains(s, x => x.Texte == "code" && x.Code);
    }

    [Fact]
    public void Gras_et_italique_imbriques()
    {
        var s = Markdown.Segments("**gras et *penche* ensemble**");
        Assert.Contains(s, x => x.Texte == "penche" && x.Gras && x.Italique);
        Assert.Contains(s, x => x.Texte == "gras et " && x.Gras && !x.Italique);
    }

    [Fact]
    public void Code_en_ligne_garde_les_etoiles()
    {
        var s = Markdown.Segments("`a * b * c`");
        var seul = Assert.Single(s);
        Assert.True(seul.Code);
        Assert.Equal("a * b * c", seul.Texte);
    }

    [Fact]
    public void Snake_case_et_multiplication_ne_sont_pas_de_l_italique()
    {
        Assert.All(Markdown.Segments("le_nom_de_fichier et 2 * 3 * 4"), x => Assert.False(x.Italique));
    }

    [Fact]
    public void Lien_markdown_et_adresse_nue()
    {
        var s = Markdown.Segments("voir [la doc](https://ex.fr/a) ou https://ex.fr/b.");
        Assert.Contains(s, x => x.Texte == "la doc" && x.Url == "https://ex.fr/a");
        Assert.Contains(s, x => x.Url == "https://ex.fr/b");
        Assert.EndsWith(".", s[^1].Texte);
    }

    [Fact]
    public void Bloc_de_code_avec_langue()
    {
        var b = Markdown.Analyser("avant\n```python\nprint(1)\n\nprint(2)\n```\naprès");
        var c = Assert.IsType<BlocCode>(b[1]);
        Assert.Equal("python", c.Langue);
        Assert.Equal("print(1)\n\nprint(2)", c.Texte);
        Assert.Equal(3, b.Count);
    }

    [Fact]
    public void Bloc_de_code_non_ferme_pendant_le_flux()
    {
        var b = Markdown.Analyser("```\nligne 1\nligne 2");
        var c = Assert.IsType<BlocCode>(Assert.Single(b));
        Assert.Equal("ligne 1\nligne 2", c.Texte);
    }

    [Fact]
    public void Listes_a_puces_numerotees_et_imbriquees()
    {
        var b = Markdown.Analyser("- un\n- deux\n  - sous\n- trois");
        var l = Assert.IsType<BlocListe>(Assert.Single(b));
        Assert.Equal(new[] { 0, 0, 1, 0 }, l.Elements.Select(e => e.Niveau));
        Assert.All(l.Elements, e => Assert.Equal("•", e.Marqueur));

        var n = Assert.IsType<BlocListe>(Assert.Single(Markdown.Analyser("1. a\n2. b")));
        Assert.Equal(new[] { "1.", "2." }, n.Elements.Select(e => e.Marqueur));
    }

    [Fact]
    public void Citation_et_filet()
    {
        var b = Markdown.Analyser("> sage parole\n> suite\n\n---\n");
        var c = Assert.IsType<BlocCitation>(b[0]);
        Assert.Equal("sage parole\nsuite", string.Concat(c.Segments.Select(s => s.Texte)));
        Assert.IsType<BlocRegle>(b[1]);
    }

    [Fact]
    public void Tableau_montre_comme_du_code()
    {
        var b = Markdown.Analyser("| a | b |\n|---|---|\n| 1 | 2 |");
        Assert.IsType<BlocCode>(Assert.Single(b));
    }

    [Fact]
    public void Texte_vide_ou_bizarre_ne_leve_pas()
    {
        Assert.Empty(Markdown.Analyser(null));
        Assert.Empty(Markdown.Analyser(""));
        foreach (var t in new[] { "**", "*", "`", "[a](", "[a]", "_", "\\", "> ", "- ", "#", "```", "**a*", "a\r\nb" })
            Assert.NotNull(Markdown.Analyser(t));
    }

    [Theory]
    [InlineData("https://a.fr", true)]
    [InlineData("mailto:a@b.fr", true)]
    [InlineData("javascript:alert(1)", false)]
    [InlineData("file:///c:/x", false)]
    [InlineData("pas un lien", false)]
    public void Lien_sur(string url, bool attendu) => Assert.Equal(attendu, Markdown.LienSur(url, out _));
}
