using CcsNatif.Core;
using Xunit;

namespace CcsNatif.Tests;

public class HorodatageTests
{
    private static readonly DateTime Maintenant = new(2026, 12, 18, 20, 30, 0);

    [Fact]
    public void Libelles()
    {
        Assert.Equal("14:05", Horodatage.Libelle(new DateTime(2026, 12, 18, 14, 5, 0), Maintenant));
        Assert.Equal("hier 23:59", Horodatage.Libelle(new DateTime(2026, 12, 17, 23, 59, 0), Maintenant));
        Assert.Equal("12 déc. 09:05", Horodatage.Libelle(new DateTime(2026, 12, 12, 9, 5, 0), Maintenant));
        Assert.Equal("3 juin 2025 08:00", Horodatage.Libelle(new DateTime(2025, 6, 3, 8, 0, 0), Maintenant));
    }

    [Fact]
    public void Sans_horodatage_c_est_maintenant()
    {
        Assert.True((DateTime.Now - Horodatage.Instant(0)).Duration() < TimeSpan.FromSeconds(5));
        var d = Horodatage.Instant(new DateTimeOffset(2026, 12, 12, 9, 5, 0, TimeSpan.Zero).ToUnixTimeSeconds());
        Assert.Equal(new DateTimeOffset(2026, 12, 12, 9, 5, 0, TimeSpan.Zero).LocalDateTime, d);
    }
}
