using System.Windows;
using System.Windows.Media;
using Microsoft.Win32;

namespace CcsNatif;

/// <summary>
/// Charte « Graphite » : gris neutres, accent = l'encre (quasi noir en clair, quasi blanc en sombre),
/// aucune couleur décorative ni dégradé ; la couleur n'est réservée qu'aux états.
/// Les pinceaux sont posés dans les ressources de l'application (DynamicResource dans le XAML).
/// </summary>
public static class Theme
{
    /// <summary>Vrai si Windows est en thème clair pour les applications (clair par défaut en cas de doute).</summary>
    public static bool SystemeClair()
    {
        try
        {
            using var cle = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize");
            return !(cle?.GetValue("AppsUseLightTheme") is int v && v == 0);
        }
        catch (Exception)
        {
            return true;
        }
    }

    public static void Appliquer(bool clair)
    {
        void P(string nom, string hexClair, string hexSombre)
        {
            var couleur = (Color)ColorConverter.ConvertFromString(clair ? hexClair : hexSombre);
            var pinceau = new SolidColorBrush(couleur);
            pinceau.Freeze();
            Application.Current.Resources[nom] = pinceau;
        }

        P("Fond", "#F7F7F8", "#0E0E10");
        P("Surface", "#FFFFFF", "#161618");
        P("Surface2", "#EFEFF1", "#1C1C1F");
        P("Texte", "#18181B", "#ECECEE");
        P("TexteDoux", "#52525B", "#A1A1AA");
        P("Discret", "#71717A", "#8A8A93");
        P("Ligne", "#E4E4E7", "#14FFFFFF");
        P("LigneForte", "#D4D4D8", "#24FFFFFF");
        P("Accent", "#18181B", "#ECECEE");
        P("AccentDoux", "#0D000000", "#12FFFFFF");
        P("AccentTexte", "#FFFFFF", "#111113");
        P("Succes", "#2F7D4F", "#4CAF7A");
        P("Alerte", "#B26B00", "#D9A03F");
        P("Erreur", "#C0392B", "#E5685C");
    }
}
