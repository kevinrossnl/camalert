"""Small client for the CamAlert HTTP API on a player (Enigma2 receiver, Kodi or Android TV).

API version 1 (status has api_version/capabilities): actions are sent with POST and a JSON body, reads with GET;
the token always goes in the X-CamAlert-Token header. Older players (no api_version in /status) get GET requests
like before.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

INTEGRATION_VERSION = "1.5.0"  # = manifest.json version
ACTIONS = ("show", "mosaic", "tour", "hide", "ptz", "webhook", "setup", "update")  # change something on the player: POST
TIMEOUT = 10  # seconds per request
MODELS = {"enigma2": "Enigma2 receiver", "kodi": "Kodi", "androidtv": "Android TV", "browser": "Web browser",
          "pipup": "PiPup (TV app)", "tvoverlay": "TvOverlay (TV app)",
          "nfandroidtv": "Notifications for Android TV / Fire TV"}  # device model per /status platform (#44, #64)


def build_url(host: str, port: int, https: bool, action: str, params: dict | None = None) -> str:
    """URL for an API action; empty parameters are left out."""
    scheme = "https" if https else "http"
    host = "[%s]" % host if ":" in host and not host.startswith("[") else host
    query = urlencode({k: v for k, v in (params or {}).items() if v not in (None, "")})
    return "%s://%s:%d/camalert/%s%s" % (scheme, host, int(port), action, ("?" + query) if query else "")


def show_params(cam, mode=None):
    """camera may be one name, 'a,b' or a list: 2-4 cameras are shown together in the multi-camera window (strip)."""
    if isinstance(cam, (list, tuple)):
        names = [str(c).strip() for c in cam if str(c).strip()]
    else:
        names = [c.strip() for c in (cam or "").split(",") if c.strip()]
    if len(names) > 1 and not mode:
        mode = "strip" if len(names) <= 4 else None
    return (",".join(names) or None), mode


def version_tuple(v) -> tuple:
    out = []
    for part in str(v or "0").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits or 0))
    return tuple(out)


def plan_request(action: str, params: dict | None, capabilities) -> tuple[str, dict, dict | None]:
    """(method, query params, JSON body or None) for an action on a player with these capabilities
    (None = unknown/older player: GET with query parameters)."""
    params = {k: v for k, v in (params or {}).items() if v is not None and v != ""}  # sec=0 stays (#81)
    is_action = action in ACTIONS or (action == "dnd" and "on" in params) or \
        (action == "settings" and bool(params))
    if capabilities is not None and "post" in capabilities and is_action:
        return "POST", {}, params
    return "GET", params, None


def model(platform) -> str:
    """Device model for the /status platform; older players without platform were all Enigma2 receivers."""
    if not platform:
        return MODELS["enigma2"]
    return MODELS.get(platform, "CamAlert player (%s)" % platform)


class CamAlertError(Exception):
    """Player not reachable or request refused."""


class CamAlertForbidden(CamAlertError):
    """403: wrong or missing token, or the caller is not allowed ('Allowed callers' in CamAlert)."""


class CamAlertCertificateError(CamAlertError):
    """HTTPS with certificate check on, but the player's certificate is not trusted (CamAlert's own certificate)."""


class CamAlertNotSupported(CamAlertError):
    """The player does not know this action (older plugin or not available on this platform)."""


class CamAlertAlreadySetUp(CamAlertError):
    """The player is already set up and the go2rtc address is outside the local network (#122)."""


def check_answer(status: int, data, action: str = "") -> dict[str, Any]:
    """The answer of a player as a dict, or the matching CamAlertError for its HTTP-like status (players over HTTP
    and browser players over the WebSocket, #92, answer the same way)."""
    if status == 400 and isinstance(data, dict) and data.get("error"):
        raise CamAlertError(data["error"])
    if status == 403:
        why = data.get("error") if isinstance(data, dict) else ""
        raise CamAlertForbidden(why if "updates from Home Assistant" in str(why) else "forbidden (token or network)")
    if status == 409 and isinstance(data, dict) and data.get("error"):
        return data  # setup refused (#122): the caller reads result/error
    if status == 429:
        raise CamAlertError("too many requests")
    if status in (404, 405, 501):
        raise CamAlertNotSupported("not supported by this player (%s)" % action)
    if status >= 500:
        raise CamAlertError("player error (HTTP %d)" % status)
    if not isinstance(data, dict):
        raise CamAlertError("unexpected answer")
    return data


class CamAlertApi:
    def __init__(self, session, host: str, port: int, https: bool = False, verify_ssl: bool = False, token: str = ""):
        self._session = session
        self.host, self.port, self.https, self.verify_ssl, self.token = host, port, https, verify_ssl, token
        self.api_version: int | None = None
        self.capabilities: list[str] | None = None  # None until /status was read (or an older player)
        self.platform: str | None = None
        self.min_ha_version: str | None = None
        self.desktop_app = False  # a browser type player that is the Windows or Linux app (#172)

    def supports(self, capability: str) -> bool:
        """True if the player has this capability (unknown/older players: assume yes, they tell with an error)."""
        return self.capabilities is None or capability in self.capabilities

    @property
    def configuration_url(self) -> str | None:
        host = "[%s]" % self.host if ":" in self.host and not self.host.startswith("[") else self.host
        return "%s://%s" % ("https" if self.https else "http", host)

    @property
    def model(self) -> str:
        return "Desktop app" if self.desktop_app else model(self.platform)

    def integration_too_old(self) -> bool:
        return bool(self.min_ha_version) and version_tuple(self.min_ha_version) > version_tuple(INTEGRATION_VERSION)

    async def _get(self, action: str, params: dict | None = None) -> dict[str, Any]:
        import aiohttp  # provided by Home Assistant

        method, query, body = plan_request(action, params, self.capabilities)
        headers = {"X-CamAlert-Token": self.token} if self.token else {}
        url = build_url(self.host, self.port, self.https, action, query)
        kwargs = {"headers": headers, "timeout": aiohttp.ClientTimeout(total=TIMEOUT)}
        if self.https and not self.verify_ssl:
            kwargs["ssl"] = False  # CamAlert's own certificate; with the check on, the session verifies it
        if body is not None:
            kwargs["json"] = body
        cert_errors = tuple(e for e in (getattr(aiohttp, "ClientConnectorCertificateError", None),
                                        getattr(aiohttp, "ClientSSLError", None)) if e)
        try:
            async with self._session.request(method, url, **kwargs) as resp:
                data = await resp.json(content_type=None)
        except cert_errors as err:
            raise CamAlertCertificateError(str(err)) from err
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CamAlertError(str(err) or type(err).__name__) from err
        return check_answer(resp.status, data, action)

    async def status(self) -> dict[str, Any]:
        data = await self._get("status")
        if data.get("api_version"):
            self.api_version = int(data["api_version"])
            self.capabilities = list(data.get("capabilities") or [])
            self.platform = data.get("platform")
            self.min_ha_version = data.get("min_ha_version")
            self.desktop_app = str(data.get("browser") or "").startswith("Desktop app")
        return data

    async def cameras(self) -> list[dict[str, Any]]:
        return (await self._get("cameras")).get("cameras", [])

    async def show(self, cam: str | list | None = None, seconds: int | None = None, mode: str | None = None,
                   priority: str | None = None, label: str | None = None, say: str | None = None,
                   say_url: str | None = None, window_id: str | None = None) -> dict:
        cam, mode = show_params(cam, mode)
        if seconds == 0 and self.capabilities is not None and "hold" not in self.capabilities:
            seconds = 300  # #81: a player without "until hide" gets the longest fixed duration instead
        params = {"cam": cam, "sec": seconds, "mode": mode, "priority": priority, "label": label}
        if self.capabilities is not None and "speak" in self.capabilities:  # #89; older players: no say
            params.update(say=say, say_url=say_url)
        if window_id and self.capabilities is not None and "windows" in self.capabilities:  # #87; older: normal window
            params["id"] = window_id
        return await self._get("show", params)

    async def dnd(self, on: bool | None = None) -> dict:
        return await self._get("dnd", {} if on is None else {"on": "1" if on else "0"})

    async def settings(self, **values) -> dict:
        """Window position and/or size (#84) or guest mode (#11, "1"/"0") of the player; without values: read."""
        return await self._get("settings", values)

    async def setup(self, server: str, camera: str | None = None) -> dict:
        """Sends the go2rtc address (and default camera) to the player (#122). CamAlertAlreadySetUp when the
        player is set up and the address is not in the local network; CamAlertError for an invalid address."""
        data = await self._get("setup", {"server": server, "camera": camera})
        if not data.get("result"):
            raise CamAlertAlreadySetUp(data.get("error") or "refused")
        return data

    async def update(self, version: str) -> dict:
        """Installs CamAlert release `version` on the player (#126). The player answers at once and reports the
        progress in /status (update_state); CamAlertError when it refuses (not newer, update running)."""
        data = await self._get("update", {"version": version})
        if not data.get("result"):
            raise CamAlertError(data.get("error") or "refused")
        return data

    async def webhook(self, url: str, secret: str | None = None) -> dict:
        """Where the colour keys go; secret (#82) makes the player sign every key press."""
        params = {"url": url} if url else {"url": ""}
        if url and secret:
            params["secret"] = secret
        return await self._get("webhook", params)

    async def ptz(self, cam: str, move: str) -> dict:
        return await self._get("ptz", {"cam": cam, "move": move})

    async def log(self, lines: int = 300) -> list[str]:
        return (await self._get("log", {"lines": lines})).get("lines", [])

    async def report(self) -> dict:
        """#132: {"report": ..., "issue_url": ...}, already without secrets on the player."""
        return await self._get("report")

    async def events(self) -> list[dict]:
        return (await self._get("events")).get("events", [])

    async def mosaic(self, cams: list[str] | None = None, seconds: int | None = None) -> dict:
        return await self._get("mosaic", {"cam": ",".join(cams) if cams else None, "sec": seconds})

    async def hide(self, window_id: str | None = None) -> dict:
        """Closes everything; window_id (#87): only that window (players without "windows": everything)."""
        if window_id and self.capabilities is not None and "windows" in self.capabilities:
            return await self._get("hide", {"id": window_id})
        return await self._get("hide")
