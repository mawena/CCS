using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using CcsNatif.Core;

namespace CcsNatif;

/// <summary>Fichiers : navigation dans les dossiers du serveur (« files.roots », « files.list »). Lecture seule.</summary>
public sealed class FichiersVue : UserControl, IVue
{
    private readonly StackPanel _racine = new();
    private readonly WrapPanel _racines = new();
    private readonly TextBlock _chemin = Ui.Texte("", "TexteDoux", 13);
    private readonly StackPanel _liste = new();
    private readonly TextBlock _info = Ui.Texte("", "Discret", 13);
    private CcsClient? _client;
    private string _root = "";
    private string _rel = "";

    public FichiersVue()
    {
        _racine.Children.Add(Ui.EnTete("Fichiers", "Dossiers du serveur (lecture seule)", (_, _) => Recharger()));
        _racine.Children.Add(_racines);
        _chemin.Margin = new Thickness(0, 8, 0, 8);
        _racine.Children.Add(_chemin);
        _racine.Children.Add(_info);
        _racine.Children.Add(_liste);
        var bientot = Ui.Texte("Aperçu et ouverture des fichiers : bientôt.", "Discret", 12);
        bientot.Margin = new Thickness(0, 16, 0, 0);
        _racine.Children.Add(bientot);
        Content = Ui.Page(_racine);
    }

    public void Activer(CcsClient client)
    {
        if (_client != client)
        {
            _client = client;
            _root = "";
            _rel = "";
        }
        Recharger();
    }

    private async void Recharger()
    {
        var client = _client;
        if (client == null) return;
        _info.Text = "Chargement…";
        try
        {
            var r = await client.Appeler("files.roots");
            _racines.Children.Clear();
            var roots = r.Textes("roots");
            foreach (var nom in roots)
            {
                var racine = nom;
                _racines.Children.Add(Ui.Bouton(racine, (_, _) => { _root = racine; _rel = ""; Lister(); }));
            }
            if (_root.Length == 0 && roots.Count > 0) _root = roots[0];
            if (_root.Length == 0)
            {
                _info.Text = "";
                _liste.Children.Clear();
                _liste.Children.Add(Ui.Vide("Aucun dossier partagé", "Le serveur n'expose aucune racine de fichiers."));
                return;
            }
            Lister();
        }
        catch (Exception ex)
        {
            _info.Text = "Impossible de lister les dossiers : " + ex.Message;
        }
    }

    private async void Lister()
    {
        var client = _client;
        if (client == null || _root.Length == 0) return;
        var root = _root;
        var rel = _rel;
        _chemin.Text = root + (rel.Length > 0 ? " / " + rel.Replace("/", " / ") : "");
        _info.Text = "Chargement…";
        try
        {
            var r = await client.Appeler("files.list", new JsonObject { ["root"] = root, ["rel"] = rel });
            if (root != _root || rel != _rel) return;   // l'utilisateur a changé de dossier entre-temps
            _liste.Children.Clear();
            _info.Text = "";

            if (rel.Length > 0)
            {
                var parent = rel.Contains('/') ? rel[..rel.LastIndexOf('/')] : "";
                _liste.Children.Add(Ui.Ligne(Ui.Texte("..  (dossier parent)", "TexteDoux", 14, false, false),
                    (_, _) => { _rel = parent; Lister(); }));
            }

            var entrees = r.Liste("entries");
            if (entrees.Count == 0)
            {
                _liste.Children.Add(Ui.Vide("Dossier vide", ""));
                return;
            }
            foreach (var e in entrees)
            {
                var nom = e.Texte("name");
                var chemin = e.Texte("path");
                var dossier = e.Bool("dir");
                if (dossier)
                {
                    _liste.Children.Add(Ui.Ligne(Ui.Texte("[+] " + nom, "Texte", 14, true, false),
                        (_, _) => { _rel = chemin; Lister(); }));
                }
                else
                {
                    var t = Ui.Texte("     " + nom, "TexteDoux", 14, false, false);
                    t.Margin = new Thickness(8, 6, 8, 6);
                    _liste.Children.Add(t);
                }
            }
            if (r.Bool("truncated"))
                _liste.Children.Add(Ui.Texte("Liste tronquée : seuls les premiers éléments sont affichés.", "Alerte", 12));
        }
        catch (Exception ex)
        {
            _info.Text = "Impossible de lister ce dossier : " + ex.Message;
        }
    }
}
