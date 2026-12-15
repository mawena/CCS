using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using CcsNatif.Core;

namespace CcsNatif;

/// <summary>Réseau : machines (« machines.list ») et appareils du réseau maillé (« network.status »).</summary>
public sealed class ReseauVue : UserControl, IVue
{
    private readonly StackPanel _racine = new();
    private readonly WrapPanel _machines = new();
    private readonly StackPanel _appareils = new();
    private readonly TextBlock _info = Ui.Texte("", "Discret", 13);
    private CcsClient? _client;

    public ReseauVue()
    {
        _racine.Children.Add(Ui.EnTete("Réseau", "Machines et appareils du réseau maillé", (_, _) => Charger()));
        _racine.Children.Add(_info);
        var t1 = Ui.Texte("Machines", "Texte", 16, true);
        t1.Margin = new Thickness(0, 0, 0, 8);
        _racine.Children.Add(t1);
        _racine.Children.Add(_machines);
        var t2 = Ui.Texte("Appareils", "Texte", 16, true);
        t2.Margin = new Thickness(0, 12, 0, 8);
        _racine.Children.Add(t2);
        _racine.Children.Add(_appareils);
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
            var m = await client.Appeler("machines.list");
            AfficherMachines(m);
            _info.Text = "";
        }
        catch (Exception ex)
        {
            _machines.Children.Clear();
            _info.Text = "Machines indisponibles : " + ex.Message;
        }
        try
        {
            var n = await client.Appeler("network.status");
            AfficherAppareils(n);
        }
        catch (Exception ex)
        {
            _appareils.Children.Clear();
            _appareils.Children.Add(Ui.Vide("Réseau maillé indisponible", ex.Message, "Alerte"));
        }
    }

    private void AfficherMachines(JsonNode r)
    {
        _machines.Children.Clear();
        var liste = r.Liste("machines");
        if (liste.Count == 0)
        {
            _machines.Children.Add(Ui.Vide("Aucune machine", "Aucune machine n'est déclarée sur le serveur."));
            return;
        }
        foreach (var m in liste)
        {
            var p = new StackPanel();
            var nom = m.Texte("name");
            p.Children.Add(Ui.Texte(nom.Length > 0 ? nom : m.Texte("id"), "Texte", 15, true));
            var en = m.Bool("online");
            p.Children.Add(Ui.Texte(en ? "En ligne" : "Hors ligne", en ? "Succes" : "Discret", 12, true));
            var ip = m.Texte("mesh_ip");
            if (ip.Length > 0) p.Children.Add(Ui.Texte(ip, "TexteDoux", 13, false, false));
            var coeurs = m.Nombre("cores");
            if (coeurs > 0) p.Children.Add(Ui.Texte(coeurs + " cœurs, charge " + Math.Round(m.Nombre("load"), 2), "Discret", 12));
            var travaux = m.Nombre("running");
            if (travaux > 0) p.Children.Add(Ui.Texte(travaux + " travail(aux) en cours", "TexteDoux", 12));
            _machines.Children.Add(Ui.Carte(p, 260));
        }
    }

    private void AfficherAppareils(JsonNode r)
    {
        _appareils.Children.Clear();
        var tous = new List<JsonObject>();
        tous.AddRange(r.Liste("nodes"));
        tous.AddRange(r.Liste("peers"));
        if (tous.Count == 0)
        {
            _appareils.Children.Add(Ui.Vide("Aucun appareil", "Le réseau maillé ne signale aucun appareil."));
            return;
        }
        foreach (var a in tous)
        {
            var nom = a.Texte("name");
            if (nom.Length == 0) nom = a.Texte("hostname");
            if (nom.Length == 0) nom = a.Texte("id", "appareil");
            var ip = a.Texte("ip");
            if (ip.Length == 0) ip = a.Texte("mesh_ip");
            var ligne = new Grid { Margin = new Thickness(0, 4, 0, 4) };
            ligne.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            ligne.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            ligne.Children.Add(Ui.Texte(nom, "Texte", 14, false, false));
            var d = Ui.Texte(ip, "Discret", 13, false, false);
            Grid.SetColumn(d, 1);
            ligne.Children.Add(d);
            _appareils.Children.Add(ligne);
        }
    }
}
