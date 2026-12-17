using System.IO;
using System.Windows;

namespace CcsNatif;

public partial class App : Application
{
    public App()
    {
        // Toute erreur non rattrapée (démarrage compris) est écrite dans %APPDATA%\CCS\erreur.log
        // et affichée, au lieu de fermer l'application en silence.
        DispatcherUnhandledException += (_, e) =>
        {
            Signaler(e.Exception);
            e.Handled = true;
        };
        AppDomain.CurrentDomain.UnhandledException += (_, e) => Signaler(e.ExceptionObject as Exception);
    }

    private static void Signaler(Exception? ex)
    {
        var texte = ex?.ToString() ?? "erreur inconnue";
        try
        {
            var dossier = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "CCS");
            Directory.CreateDirectory(dossier);
            File.AppendAllText(Path.Combine(dossier, "erreur.log"), DateTime.Now.ToString("s") + "\n" + texte + "\n\n");
        }
        catch (Exception) { /* le journal est un plus */ }
        MessageBox.Show(texte, "CCS : erreur", MessageBoxButton.OK, MessageBoxImage.Error);
    }

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        // Le thème doit exister avant la première fenêtre (les styles lisent ces pinceaux).
        Theme.Appliquer(Theme.SystemeClair());
        new MainWindow().Show();
    }
}
