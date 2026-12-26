// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using CamAlert.Desktop.Core;
using Microsoft.Win32;

namespace CamAlert.Desktop;

/// <summary>Where the app keeps its files: %LOCALAPPDATA%\CamAlert on Windows (an MSIX package keeps it in its own
/// data), $XDG_CONFIG_HOME/camalert (~/.config/camalert) on Linux.</summary>
internal static class Paths
{
    public static string Data
    {
        get
        {
            if (OperatingSystem.IsWindows())
                return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "CamAlert");
            var xdg = Environment.GetEnvironmentVariable("XDG_CONFIG_HOME");
            var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            return Path.Combine(string.IsNullOrEmpty(xdg) ? Path.Combine(home, ".config") : xdg, "camalert");
        }
    }

    public static ISecretProtector Protector() => OperatingSystem.IsWindows() ? new DpapiProtector() : new FileModeProtector();
}

/// <summary>Windows: DPAPI for the current user, unreadable for other users and on other computers.</summary>
internal sealed class DpapiProtector : ISecretProtector
{
    private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("CamAlert desktop");

    public string Protect(string plain)
    {
        if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException();
        return "dpapi:" + Convert.ToBase64String(ProtectedData.Protect(Encoding.UTF8.GetBytes(plain), Entropy,
                                                                       DataProtectionScope.CurrentUser));
    }

    public string Unprotect(string data)
    {
        if (!OperatingSystem.IsWindows() || !data.StartsWith("dpapi:", StringComparison.Ordinal)) return "";
        try
        {
            return Encoding.UTF8.GetString(ProtectedData.Unprotect(Convert.FromBase64String(data[6..]), Entropy,
                                                                   DataProtectionScope.CurrentUser));
        }
        catch (Exception e) when (e is CryptographicException or FormatException)
        {
            return "";
        }
    }
}

/// <summary>Linux: the file itself is readable by the user only (0600, like ~/.ssh); the values are only encoded.
/// A keyring (Secret Service portal) is a later step (#145).</summary>
internal sealed class FileModeProtector : ISecretProtector
{
    public string Protect(string plain) => "b64:" + Convert.ToBase64String(Encoding.UTF8.GetBytes(plain));

    public string Unprotect(string data)
    {
        if (!data.StartsWith("b64:", StringComparison.Ordinal)) return "";
        try
        {
            return Encoding.UTF8.GetString(Convert.FromBase64String(data[4..]));
        }
        catch (FormatException)
        {
            return "";
        }
    }
}

/// <summary>
/// Start with the computer. Windows from the Microsoft Store (MSIX): the package's startup task (also switchable in
/// Settings › Apps › Startup); Windows zip: the Run key of the current user; Linux: an XDG autostart entry.
/// </summary>
internal static class Autostart
{
    private const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    private const string ValueName = "CamAlert";

    private static string DesktopFile
    {
        get
        {
            // in a Flatpak XDG_CONFIG_HOME is the app's own folder: the session reads ~/.config/autostart
            var xdg = Environment.GetEnvironmentVariable("FLATPAK_ID") is { Length: > 0 } ? null
                : Environment.GetEnvironmentVariable("XDG_CONFIG_HOME");
            var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            return Path.Combine(string.IsNullOrEmpty(xdg) ? Path.Combine(home, ".config") : xdg, "autostart",
                                Environment.GetEnvironmentVariable("FLATPAK_ID") is { Length: > 0 } id ? id + ".desktop" : "camalert.desktop");
        }
    }

    /// <summary>In an MSIX package the startup task of the manifest does it (on after the first start; the user
    /// switches it in Windows' settings): the app shows the switch but leaves it to Windows.</summary>
    public static bool ManagedByWindows => OperatingSystem.IsWindows() && Native.IsPackaged();

    public static bool IsOn()
    {
        if (OperatingSystem.IsWindows())
        {
            if (ManagedByWindows) return true;
            using var key = Registry.CurrentUser.OpenSubKey(RunKey);
            return key?.GetValue(ValueName) is string;
        }
        return File.Exists(DesktopFile);
    }

    /// <summary>On, but for a CamAlert in another folder: this one takes its place (#170). Off stays off.</summary>
    public static void Refresh()
    {
        if (!OperatingSystem.IsWindows() || ManagedByWindows || Environment.ProcessPath is not { } exe) return;
        string? stored;
        using (var key = Registry.CurrentUser.OpenSubKey(RunKey)) stored = key?.GetValue(ValueName) as string;
        if (AppArgs.RunsAnother(stored, exe)) Set(true);
    }

    public static bool Set(bool on)
    {
        if (OperatingSystem.IsWindows())
        {
            if (ManagedByWindows) return true;
            using var key = Registry.CurrentUser.CreateSubKey(RunKey);
            if (on) key.SetValue(ValueName, AppArgs.RunCommand(Environment.ProcessPath ?? "CamAlert.exe"));
            else key.DeleteValue(ValueName, false);
            return on;
        }
        if (on)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(DesktopFile)!);
            var exec = Environment.GetEnvironmentVariable("FLATPAK_ID") is { Length: > 0 } id
                ? $"flatpak run {id} {AppArgs.AutostartFlag}"
                : $"\"{Environment.ProcessPath}\" {AppArgs.AutostartFlag}";
            File.WriteAllText(DesktopFile, "[Desktop Entry]\nType=Application\nName=CamAlert\nIcon=io.github.kevinrossnl.CamAlert\nExec="
                                           + exec + "\nX-GNOME-Autostart-enabled=true\n");
        }
        else if (File.Exists(DesktopFile)) File.Delete(DesktopFile);
        return on;
    }
}

/// <summary>The few Win32 calls the alert window needs.</summary>
internal static partial class Native
{
    [StructLayout(LayoutKind.Sequential)]
    private struct RECT
    {
        public int Left, Top, Right, Bottom;
    }

    [LibraryImport("user32.dll")]
    private static partial IntPtr GetForegroundWindow();

    [LibraryImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool GetWindowRect(IntPtr hwnd, out RECT rect);

    [LibraryImport("user32.dll", EntryPoint = "GetWindowLongPtrW")]
    private static partial IntPtr GetWindowLongPtr(IntPtr hwnd, int index);

    [LibraryImport("user32.dll", EntryPoint = "SetWindowLongPtrW")]
    private static partial IntPtr SetWindowLongPtr(IntPtr hwnd, int index, IntPtr value);

    [LibraryImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int cx, int cy, uint flags);

    [LibraryImport("dwmapi.dll")]
    private static partial int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);

    [LibraryImport("kernel32.dll")]
    private static partial int GetCurrentPackageFullName(ref int length, IntPtr name);

    /// <summary>The middle of the active window (also a full-screen video or game): its monitor gets the alert.
    /// Null when unknown (not Windows).</summary>
    public static (int X, int Y)? ActiveWindowCentre()
    {
        if (!OperatingSystem.IsWindows()) return null;
        var fg = GetForegroundWindow();
        if (fg == IntPtr.Zero || !GetWindowRect(fg, out var r)) return null;
        return ((r.Left + r.Right) / 2, (r.Top + r.Bottom) / 2);
    }

    /// <summary>Windows: no keyboard focus from a click on the alert window, rounded corners (Windows 11).</summary>
    public static void MakeOverlay(IntPtr hwnd)
    {
        if (!OperatingSystem.IsWindows() || hwnd == IntPtr.Zero) return;
        const int GWL_EXSTYLE = -20;
        const long WS_EX_NOACTIVATE = 0x08000000, WS_EX_TOOLWINDOW = 0x80;
        var ex = (long)GetWindowLongPtr(hwnd, GWL_EXSTYLE);
        SetWindowLongPtr(hwnd, GWL_EXSTYLE, new IntPtr(ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW));
        var round = 2; // DWMWCP_ROUND
        _ = DwmSetWindowAttribute(hwnd, 33, ref round, sizeof(int));
    }

    /// <summary>Windows: gives a window without borders this size in pixels when it has another one (more than a
    /// rounding difference); the old size, null when nothing was changed.</summary>
    public static (int W, int H)? FitClient(IntPtr hwnd, int width, int height)
    {
        if (!OperatingSystem.IsWindows() || hwnd == IntPtr.Zero || !GetWindowRect(hwnd, out var r)) return null;
        var (w, h) = (r.Right - r.Left, r.Bottom - r.Top);
        if (Math.Abs(w - width) <= 1 && Math.Abs(h - height) <= 1) return null;
        const uint SWP_NOMOVE = 0x2, SWP_NOZORDER = 0x4, SWP_NOACTIVATE = 0x10;
        return SetWindowPos(hwnd, IntPtr.Zero, 0, 0, width, height, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE) ? (w, h) : null;
    }

    /// <summary>True when the app runs from its MSIX package (Microsoft Store).</summary>
    public static bool IsPackaged()
    {
        if (!OperatingSystem.IsWindows()) return false;
        try
        {
            var len = 0;
            return GetCurrentPackageFullName(ref len, IntPtr.Zero) != 15700; // APPMODEL_ERROR_NO_PACKAGE
        }
        catch (EntryPointNotFoundException)
        {
            return false;
        }
    }
}
