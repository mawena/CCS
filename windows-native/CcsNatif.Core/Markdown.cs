using System.Text;
using System.Text.RegularExpressions;

namespace CcsNatif.Core;

/// <summary>Un morceau de texte en ligne : styles cumulables, ou lien (Url non nulle).</summary>
public sealed record Segment(string Texte, bool Gras = false, bool Italique = false, bool Code = false, string? Url = null);

/// <summary>Un élément de liste : niveau d'imbrication (0, 1, 2…), marqueur (« • » ou « 1. ») et texte.</summary>
public sealed record ElementListe(int Niveau, string Marqueur, List<Segment> Segments);

public abstract record BlocMarkdown;
public sealed record BlocTitre(int Niveau, List<Segment> Segments) : BlocMarkdown;
public sealed record BlocParagraphe(List<Segment> Segments) : BlocMarkdown;
public sealed record BlocCode(string Langue, string Texte) : BlocMarkdown;
public sealed record BlocListe(List<ElementListe> Elements) : BlocMarkdown;
public sealed record BlocCitation(List<Segment> Segments) : BlocMarkdown;
public sealed record BlocRegle : BlocMarkdown;

/// <summary>
/// Analyseur markdown minimal pour le chat : titres, paragraphes, blocs de code (clôturés, ou ouverts
/// pendant le flux), listes (puces, numérotées, imbriquées), citations, filets, tableaux (montrés
/// comme du code), puis en ligne : gras, italique, code, liens et adresses nues. Tolère un texte
/// inachevé : il ne lève jamais d'exception.
/// </summary>
public static class Markdown
{
    private static readonly Regex Titre = new(@"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$", RegexOptions.Compiled);
    private static readonly Regex Regle = new(@"^ {0,3}([-*_])(\s*\1){2,}\s*$", RegexOptions.Compiled);
    private static readonly Regex Puce = new(@"^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$", RegexOptions.Compiled);
    private static readonly Regex Cloture = new(@"^ {0,3}(```+|~~~+)\s*([^\s`]*)", RegexOptions.Compiled);
    private static readonly Regex AdresseNue = new(@"https?://[^\s<>()\[\]""]+", RegexOptions.Compiled);

    public static List<BlocMarkdown> Analyser(string? texte)
    {
        var blocs = new List<BlocMarkdown>();
        if (string.IsNullOrEmpty(texte)) return blocs;
        var lignes = texte.Replace("\r\n", "\n").Replace('\r', '\n').Split('\n');
        var i = 0;
        while (i < lignes.Length)
        {
            var l = lignes[i];
            if (l.Trim().Length == 0) { i++; continue; }

            var f = Cloture.Match(l);
            if (f.Success)
            {
                var marque = f.Groups[1].Value;
                var code = new List<string>();
                i++;
                while (i < lignes.Length && !EstCloture(lignes[i], marque)) code.Add(lignes[i++]);
                if (i < lignes.Length) i++;      // clôture fermante (absente : bloc encore ouvert)
                blocs.Add(new BlocCode(f.Groups[2].Value, string.Join("\n", code)));
                continue;
            }

            var t = Titre.Match(l);
            if (t.Success)
            {
                blocs.Add(new BlocTitre(t.Groups[1].Length, Segments(t.Groups[2].Value)));
                i++;
                continue;
            }

            if (Regle.IsMatch(l)) { blocs.Add(new BlocRegle()); i++; continue; }

            if (l.TrimStart().StartsWith('|'))
            {
                var tab = new List<string>();
                while (i < lignes.Length && lignes[i].TrimStart().StartsWith('|')) tab.Add(lignes[i++]);
                blocs.Add(new BlocCode("", string.Join("\n", tab)));
                continue;
            }

            if (l.TrimStart().StartsWith('>'))
            {
                var cit = new List<string>();
                while (i < lignes.Length && lignes[i].TrimStart().StartsWith('>'))
                    cit.Add(Regex.Replace(lignes[i++].TrimStart(), @"^>\s?", ""));
                blocs.Add(new BlocCitation(Segments(string.Join("\n", cit))));
                continue;
            }

            if (Puce.IsMatch(l))
            {
                var elements = new List<ElementListe>();
                var niveaux = new List<int>();         // retraits rencontrés, pour déduire l'imbrication
                var segs = new List<string>();
                while (i < lignes.Length)
                {
                    var m = Puce.Match(lignes[i]);
                    if (m.Success && !Regle.IsMatch(lignes[i]))
                    {
                        var retrait = m.Groups[1].Value.Replace("\t", "    ").Length;
                        while (niveaux.Count > 0 && niveaux[^1] > retrait) niveaux.RemoveAt(niveaux.Count - 1);
                        if (niveaux.Count == 0 || niveaux[^1] < retrait) niveaux.Add(retrait);
                        var marque = m.Groups[2].Value;
                        var m2 = char.IsDigit(marque[0]) ? marque : "•";
                        elements.Add(new ElementListe(niveaux.Count - 1, m2, Segments(m.Groups[3].Value)));
                        i++;
                    }
                    else if (lignes[i].Trim().Length > 0 && lignes[i].StartsWith("  ") && elements.Count > 0
                             && !Cloture.IsMatch(lignes[i]))
                    {
                        // suite de l'élément précédent (ligne indentée)
                        var dernier = elements[^1];
                        elements[^1] = dernier with { Segments = Segments(Texte(dernier.Segments) + "\n" + lignes[i].Trim()) };
                        i++;
                    }
                    else break;
                }
                blocs.Add(new BlocListe(elements));
                continue;
            }

            var para = new List<string>();
            while (i < lignes.Length && lignes[i].Trim().Length > 0 && (para.Count == 0 || !DebutBloc(lignes[i])))
                para.Add(lignes[i++].Trim());
            blocs.Add(new BlocParagraphe(Segments(string.Join("\n", para))));
        }
        return blocs;
    }

    private static string Texte(List<Segment> s) => string.Concat(s.Select(x => x.Texte));

    private static bool EstCloture(string l, string marque) =>
        Regex.IsMatch(l, @"^ {0,3}" + Regex.Escape(marque[0].ToString()) + "{" + marque.Length + @",}\s*$");

    private static bool DebutBloc(string l) =>
        Cloture.IsMatch(l) || Titre.IsMatch(l) || Regle.IsMatch(l) || Puce.IsMatch(l)
        || l.TrimStart().StartsWith('>') || l.TrimStart().StartsWith('|');

    // ---- en ligne ----------------------------------------------------------------------------

    /// <summary>Segments d'un texte en ligne (les retours à la ligne sont conservés dans le texte).</summary>
    public static List<Segment> Segments(string texte)
    {
        var res = new List<Segment>();
        Lire(texte, false, false, res);
        // fusionne les morceaux voisins de même style
        var fusion = new List<Segment>();
        foreach (var s in res)
        {
            if (s.Texte.Length == 0) continue;
            if (fusion.Count > 0 && fusion[^1] is { Url: null, Code: false } p && s is { Url: null, Code: false }
                && p.Gras == s.Gras && p.Italique == s.Italique)
                fusion[^1] = p with { Texte = p.Texte + s.Texte };
            else fusion.Add(s);
        }
        return fusion;
    }

    private static bool Mot(char c) => char.IsLetterOrDigit(c);

    private static void Lire(string s, bool gras, bool ital, List<Segment> sortie)
    {
        var tampon = new StringBuilder();
        void Vider()
        {
            if (tampon.Length > 0) { Texte(tampon.ToString(), gras, ital, sortie); tampon.Clear(); }
        }
        var i = 0;
        while (i < s.Length)
        {
            var c = s[i];
            if (c == '\\' && i + 1 < s.Length && "\\`*_{}[]()#+-.!|>~".Contains(s[i + 1]))
            {
                tampon.Append(s[i + 1]);
                i += 2;
                continue;
            }
            if (c == '`')
            {
                var n = 1;
                while (i + n < s.Length && s[i + n] == '`') n++;
                var fin = s.IndexOf(new string('`', n), i + n, StringComparison.Ordinal);
                if (fin > i + n)
                {
                    Vider();
                    sortie.Add(new Segment(s.Substring(i + n, fin - i - n).Trim(), gras, ital, true));
                    i = fin + n;
                    continue;
                }
            }
            if ((c == '*' || c == '_') && i + 1 < s.Length && s[i + 1] == c)
            {
                var fin = s.IndexOf(new string(c, 2), i + 2, StringComparison.Ordinal);
                var avant = i == 0 ? ' ' : s[i - 1];
                if (fin > i + 2 && !char.IsWhiteSpace(s[i + 2]) && (c == '*' || !Mot(avant)))
                {
                    Vider();
                    Lire(s.Substring(i + 2, fin - i - 2), true, ital, sortie);
                    i = fin + 2;
                    continue;
                }
            }
            if ((c == '*' || c == '_') && i + 1 < s.Length && s[i + 1] != c && !char.IsWhiteSpace(s[i + 1]))
            {
                var avant = i == 0 ? ' ' : s[i - 1];
                if (c == '*' || !Mot(avant))
                {
                    var fin = FermetureItalique(s, i, c);
                    if (fin > 0)
                    {
                        Vider();
                        Lire(s.Substring(i + 1, fin - i - 1), gras, true, sortie);
                        i = fin + 1;
                        continue;
                    }
                }
            }
            if (c == '[')
            {
                var m = Regex.Match(s[i..], @"^\[([^\]\n]+)\]\(\s*<?([^)\s>]+)>?(?:\s+""[^""]*"")?\s*\)");
                if (m.Success)
                {
                    Vider();
                    sortie.Add(new Segment(m.Groups[1].Value, gras, ital, false, m.Groups[2].Value));
                    i += m.Length;
                    continue;
                }
            }
            if ((c == 'h') && (s.AsSpan(i).StartsWith("http://") || s.AsSpan(i).StartsWith("https://"))
                && (i == 0 || !Mot(s[i - 1])))
            {
                var m = AdresseNue.Match(s, i);
                if (m.Success && m.Index == i)
                {
                    var url = m.Value.TrimEnd('.', ',', ';', ':', '!', '?', '\'', '*', '_');
                    Vider();
                    sortie.Add(new Segment(url, gras, ital, false, url));
                    i += url.Length;
                    continue;
                }
            }
            tampon.Append(c);
            i++;
        }
        Vider();
    }

    private static void Texte(string t, bool gras, bool ital, List<Segment> sortie) =>
        sortie.Add(new Segment(t, gras, ital));

    /// <summary>Position du caractère fermant l'italique commencé en « debut », ou -1.</summary>
    private static int FermetureItalique(string s, int debut, char c)
    {
        for (var j = debut + 1; j < s.Length; j++)
        {
            if (s[j] == '\n' && j + 1 < s.Length && s[j + 1] == '\n') return -1;
            if (s[j] != c) continue;
            if (char.IsWhiteSpace(s[j - 1])) continue;
            if (j + 1 < s.Length && s[j + 1] == c) { j++; continue; }       // « ** » : pas une fermeture
            if (c == '_' && j + 1 < s.Length && Mot(s[j + 1])) continue;    // snake_case
            return j;
        }
        return -1;
    }

    /// <summary>Adresse sûre à ouvrir par le système : http, https ou mailto seulement.</summary>
    public static bool LienSur(string? url, out Uri? uri)
    {
        uri = null;
        if (string.IsNullOrWhiteSpace(url) || !Uri.TryCreate(url, UriKind.Absolute, out var u)) return false;
        if (u.Scheme != Uri.UriSchemeHttp && u.Scheme != Uri.UriSchemeHttps && u.Scheme != Uri.UriSchemeMailto) return false;
        uri = u;
        return true;
    }
}
