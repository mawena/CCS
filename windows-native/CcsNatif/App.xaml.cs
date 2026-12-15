using System.Windows;

namespace CcsNatif;

public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        // Le thème doit exister avant la première fenêtre (les styles lisent ces pinceaux).
        Theme.Appliquer(Theme.SystemeClair());
        new MainWindow().Show();
    }
}
