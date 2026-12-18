using System.Globalization;

namespace CcsNatif.Core;

/// <summary>
/// Heure d'un message du chat, comme le chat web (chat-message.js, timeLabel) : « 14:05 » aujourd'hui,
/// « hier 14:05 », « 12 déc. 14:05 » avant, l'année en plus si ce n'est pas la même.
/// </summary>
public static class Horodatage
{
    private static readonly string[] Mois = { "janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc." };

    /// <summary>Instant local d'un horodatage du serveur (epoch en secondes) ; 0 ou moins : maintenant.</summary>
    public static DateTime Instant(double ts) =>
        ts > 0 ? DateTimeOffset.FromUnixTimeMilliseconds((long)(ts * 1000)).LocalDateTime : DateTime.Now;

    public static string Libelle(DateTime d, DateTime maintenant)
    {
        var hm = d.ToString("HH:mm", CultureInfo.InvariantCulture);
        var jours = (maintenant.Date - d.Date).Days;
        if (jours == 0) return hm;
        if (jours == 1) return "hier " + hm;
        var annee = d.Year != maintenant.Year ? " " + d.Year : "";
        return $"{d.Day} {Mois[d.Month - 1]}{annee} {hm}";
    }

    /// <summary>Date complète pour l'infobulle : « 18/12/2026 14:05 ».</summary>
    public static string Complet(DateTime d) => d.ToString("dd/MM/yyyy HH:mm", CultureInfo.InvariantCulture);
}
