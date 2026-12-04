// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
namespace CamAlert.Desktop.Core;

/// <summary>The go2rtc check of the settings window: state ok, not_set, refused, forbidden, not_added or unreachable;
/// how the default camera's picture comes (method helper, mjpeg, frames, none).</summary>
public sealed record Go2rtcCheck(string State, IReadOnlyList<string> Cameras, string Camera = "", bool Found = true,
                                 string Method = "", string Stream = "");

/// <summary>Report a problem (#132): summary lines, the pre-filled GitHub issue link, the full text without secrets.</summary>
public sealed record PlayerReport(IReadOnlyList<string> Summary, string Url, string Text, string FileName);
