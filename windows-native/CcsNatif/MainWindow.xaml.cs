using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using CcsNatif.Core;

namespace CcsNatif;

/// <summary>Écran de contenu : reçoit le client à chaque affichage.</summary>
public interface IVue
{
    void Activer(CcsClient client);
}

public partial class MainWindow : Window
{
    private readonly ApiHttp _api = new();
    private readonly Dictionary<string, UserControl> _vues = new();
    private readonly string _nomAppareil = "CCS Windows (" + Environment.MachineName + ")";
    private CcsClient? _client;
    private Alertes? _alertes;
    private string _serveur = Adresse.ParDefaut;
    private string _utilisateur = "";
    private string? _enAttente;

    public MainWindow()
    {
        InitializeComponent();
        Closed += (_, _) => { _alertes?.Arreter(); _client?.Arreter(); };

        var session = Stockage.Lire();
        if (session != null)
        {
            Demarrer(session);
        }
        else
        {
            AfficherConnexion("");
        }
    }

    // ---- connexion ---------------------------------------------------------------------------

    private void AfficherConnexion(string message)
    {
        Coque.Visibility = Visibility.Collapsed;
        PageConnexion.Visibility = Visibility.Visible;
        FormulaireConnexion.Visibility = Visibility.Visible;
        FormulaireEnrolement.Visibility = Visibility.Collapsed;
        BoutonConnexion.IsEnabled = true;
        if (ChampServeur.Text.Length == 0) ChampServeur.Text = _serveur;
        Message(message, true);
        ChampMotDePasse.Clear();
        ChampCode.Clear();
    }

    private void Message(string texte, bool erreur)
    {
        MessageConnexion.Text = texte;
        MessageConnexion.SetResourceReference(TextBlock.ForegroundProperty, erreur ? "Erreur" : "TexteDoux");
    }

    private async void SeConnecter_Click(object sender, RoutedEventArgs e)
    {
        var serveur = Adresse.Normaliser(ChampServeur.Text);
        var utilisateur = ChampUtilisateur.Text.Trim();
        var motDePasse = ChampMotDePasse.Password;
        var code = ChampCode.Text.Trim();
        if (serveur == null) { Message("Adresse du serveur invalide.", true); return; }
        if (utilisateur.Length == 0 || motDePasse.Length == 0) { Message("Saisissez l'identifiant et le mot de passe.", true); return; }

        _serveur = serveur;
        _utilisateur = utilisateur;
        BoutonConnexion.IsEnabled = false;
        Message("Connexion en cours…", false);
        try
        {
            var r = await _api.Appairer(serveur, utilisateur, motDePasse, code, _nomAppareil);
            Traiter(r);
        }
        catch (Exception ex)
        {
            Message("Connexion impossible : " + ex.Message, true);
        }
        finally
        {
            BoutonConnexion.IsEnabled = true;
        }
    }

    private async void Enroler_Click(object sender, RoutedEventArgs e)
    {
        var code = ChampCodeEnrolement.Text.Trim();
        if (_enAttente == null || code.Length == 0) { Message("Saisissez le premier code à 6 chiffres.", true); return; }
        BoutonEnrolement.IsEnabled = false;
        Message("Validation en cours…", false);
        try
        {
            var r = await _api.Inscrire(_serveur, _enAttente, code);
            Traiter(r);
        }
        catch (Exception ex)
        {
            Message("Validation impossible : " + ex.Message, true);
        }
        finally
        {
            BoutonEnrolement.IsEnabled = true;
        }
    }

    /// <summary>Suite d'une réponse d'appairage ou d'inscription.</summary>
    private void Traiter(ReponseConnexion r)
    {
        switch (r.Status)
        {
            case "ok" when !string.IsNullOrEmpty(r.Jeton):
                var session = new SessionLocale(_serveur, r.Utilisateur ?? _utilisateur, r.Jeton!);
                try { Stockage.Ecrire(session); }
                catch (Exception) { /* jeton non gardé : la session en cours fonctionne quand même */ }
                Demarrer(session);
                break;
            case "code":
                Message("Saisissez le code à 6 chiffres affiché par votre application d'authentification.", false);
                break;
            case "enroll":
                _enAttente = r.EnAttente;
                ChampSecret.Text = r.Secret ?? "";
                ChampCodeEnrolement.Clear();
                FormulaireConnexion.Visibility = Visibility.Collapsed;
                FormulaireEnrolement.Visibility = Visibility.Visible;
                Message("", false);
                break;
            case "blocked":
                Message("Trop d'essais : réessayez dans " + Math.Ceiling(r.RetourApres ?? 60) + " s.", true);
                break;
            default:
                Message(r.Message ?? "Connexion refusée.", true);
                break;
        }
    }

    private void Demarrer(SessionLocale s)
    {
        _alertes?.Arreter();
        _alertes = null;
        _client?.Arreter();
        _vues.Clear();
        _serveur = s.Serveur;
        _utilisateur = s.Utilisateur;
        ChampServeur.Text = s.Serveur;
        ChampUtilisateur.Text = s.Utilisateur;

        var client = new CcsClient(s.Serveur, s.Jeton);
        _client = client;
        client.EtatChange += (etat, raison) => Dispatcher.BeginInvoke(new Action(() => SurEtat(client, etat, raison)));
        client.Demarrer();
        _alertes = new Alertes(this, client, ChatEstAffiche, OuvrirDepuisNotification);
        _alertes.Demarrer();

        PageConnexion.Visibility = Visibility.Collapsed;
        Coque.Visibility = Visibility.Visible;
        EtatServeur.Text = "Connexion…";
        Naviguer("accueil");
    }

    private void SurEtat(CcsClient client, EtatConnexion etat, string raison)
    {
        if (client != _client) return;     // ancien client : ignoré
        var hote = Uri.TryCreate(_serveur, UriKind.Absolute, out var u) ? u.Host : _serveur;
        switch (etat)
        {
            case EtatConnexion.Connecte:
                EtatServeur.Text = "Connecté à " + hote;
                EtatServeur.SetResourceReference(TextBlock.ForegroundProperty, "Succes");
                break;
            case EtatConnexion.Connexion:
                EtatServeur.Text = "Connexion…";
                EtatServeur.SetResourceReference(TextBlock.ForegroundProperty, "Discret");
                break;
            case EtatConnexion.HorsLigne:
                EtatServeur.Text = "Hors ligne (" + raison + "). Nouvel essai automatique.";
                EtatServeur.SetResourceReference(TextBlock.ForegroundProperty, "Alerte");
                break;
            case EtatConnexion.Refuse:
                Stockage.Effacer();
                _alertes?.Arreter();
                _alertes = null;
                client.Arreter();
                _client = null;
                AfficherConnexion(raison);
                break;
        }
    }

    private void Deconnecter_Click(object sender, RoutedEventArgs e)
    {
        Stockage.Effacer();
        _alertes?.Arreter();
        _alertes = null;
        _client?.Arreter();
        _client = null;
        _vues.Clear();
        Contenu.Content = null;
        AfficherConnexion("");
    }

    // ---- navigation --------------------------------------------------------------------------

    /// <summary>Vrai si ce chat est à l'écran, fenêtre active : pas de notification pour ce que l'on regarde.</summary>
    private bool ChatEstAffiche(string chatId) =>
        IsActive && WindowState != WindowState.Minimized
        && Contenu.Content is SessionsVue v && v.ChatAffiche == chatId;

    private void OuvrirDepuisNotification(string chatId, string cwd, string sessionId)
    {
        Naviguer("sessions");
        if (_vues.TryGetValue("sessions", out var vue) && vue is SessionsVue sv && cwd.Length > 0)
            sv.OuvrirDepuisNotification(cwd, sessionId);
    }

    private void Nav_Click(object sender, RoutedEventArgs e)
    {
        if (sender is Button b && b.Tag is string nom) Naviguer(nom);
    }

    private void Naviguer(string nom)
    {
        if (_client == null) return;
        if (!_vues.TryGetValue(nom, out var vue))
        {
            if (nom == "accueil") vue = new AccueilVue();
            else if (nom == "sessions") vue = new SessionsVue();
            else if (nom == "reseau") vue = new ReseauVue();
            else vue = new FichiersVue();
            _vues[nom] = vue;
        }
        Contenu.Content = vue;
        MarquerActif(nom);
        ((IVue)vue).Activer(_client);
    }

    private void MarquerActif(string nom)
    {
        foreach (var b in new[] { NavAccueil, NavSessions, NavReseau, NavFichiers })
        {
            var actif = (string)b.Tag == nom;
            if (actif)
            {
                b.SetResourceReference(Control.BackgroundProperty, "Surface2");
                b.FontWeight = FontWeights.SemiBold;
            }
            else
            {
                b.ClearValue(Control.BackgroundProperty);
                b.ClearValue(Control.FontWeightProperty);
            }
        }
    }
}
