using System.Windows;

namespace RouteCache.Desktop;

public partial class App : Application
{
    protected override async void OnStartup(StartupEventArgs e)
    {
        int check = Array.IndexOf(e.Args, "--self-check");
        if (check >= 0)
        {
            StartupUri = null;
            int result = check + 1 < e.Args.Length ? await Services.SelfChecks.RunAsync(e.Args[check + 1]) : 2;
            Shutdown(result);
            return;
        }
        base.OnStartup(e);
        DispatcherUnhandledException += (_, args) =>
        {
            MessageBox.Show("操作未完成。请检查服务器连接后重试；运行任务仍由服务器管理。", "RouteCache", MessageBoxButton.OK, MessageBoxImage.Error);
            args.Handled = true;
        };
    }
}
