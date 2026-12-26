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

    /// <summary>Start with Windows is on, but for a CamAlert in another folder (an older zip, #170).</summary>
    public static bool RunsAnother(string? stored, string exePath)
        => !string.IsNullOrEmpty(stored) && !string.Equals(stored, RunCommand(exePath), StringComparison.OrdinalIgnoreCase);
}

/// <summary>What a second start tells the running app (one CamAlert per user): byte 1 = open the settings (all that
/// 1.4 knows), then the version of the second one. Another version takes over (#170), but not one that Windows
/// starts at sign-in.</summary>
public static class SecondStart
{
    public static byte[] Message(string version, bool autostart)
        => [1, .. System.Text.Encoding.UTF8.GetBytes(autostart ? "" : version)];

    /// <summary>Null = no message for us, false = open the settings, true = end: the other version takes over.</summary>
    public static bool? TakesOver(ReadOnlySpan<byte> message, string ownVersion)
    {
        if (message.Length == 0 || message[0] != 1) return null;
        var other = System.Text.Encoding.UTF8.GetString(message[1..]);
        return other.Length > 0 && other != ownVersion;
    }
}
