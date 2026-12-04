// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
namespace CamAlert.Desktop.Core;

/// <summary>The command line of the app.</summary>
/// <param name="Autostart">Started by Windows at sign-in (<c>--autostart</c>): no settings window, also not the first time.</param>
/// <param name="Settings">Open the settings window (<c>--settings</c>, also what a second start asks the running app).</param>
public sealed record AppArgs(bool Autostart, bool Settings)
{
    public const string AutostartFlag = "--autostart";
    public const string SettingsFlag = "--settings";

    public static AppArgs Parse(IEnumerable<string> args)
    {
        var a = args.Select(x => x.Trim().ToLowerInvariant()).ToList();
        return new AppArgs(a.Contains(AutostartFlag), a.Contains(SettingsFlag));
    }

    /// <summary>The value of the Run key of the current user (installer and zip; the MSIX uses its startup task).</summary>
    public static string RunCommand(string exePath) => $"\"{exePath}\" {AutostartFlag}";
}
