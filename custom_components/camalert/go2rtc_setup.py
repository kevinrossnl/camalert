"""Home Assistant sends its go2rtc address to a player (#122): the suggested address and the request.

A player that was never set up accepts any address; a player that is set up only one in the local network
(the player decides, see /camalert/setup in docs/integrations/api.md)."""
from __future__ import annotations

import asyncio
import logging
import re
from collections import Counter
from urllib.parse import urlsplit

from .api import CamAlertAlreadySetUp, CamAlertError, CamAlertForbidden

_LOGGER = logging.getLogger(__name__)
CONF_GO2RTC = "go2rtc_server"
CONF_CAMERA = "camera"
GO2RTC_PORT = 1984
LOOKUP_TIMEOUT = 4  # seconds for one player's report or one go2rtc camera list (#137)
STREAMS_MAX = 1024 * 1024
LOOPBACK = ("127.0.0.1", "localhost", "::1")


async def _ha_address(hass) -> str | None:
    """The LAN address of Home Assistant, None when unknown."""
    try:
        from homeassistant.components.network import async_get_source_ip
        ip = await async_get_source_ip(hass)
        if ip:
            return ip
    except Exception:  # noqa: BLE001 - network integration not loaded
        pass
    try:
        from homeassistant.helpers.network import get_url
        return urlsplit(get_url(hass, allow_external=False, allow_cloud=False)).hostname
    except Exception:  # noqa: BLE001 - no internal URL configured
        return None


def _go2rtc_app_installed(hass) -> bool:
    """The go2rtc app (add-on) is installed on Home Assistant OS / Supervised."""
    try:
        from homeassistant.components.hassio import get_addons_info, is_hassio
        if not is_hassio(hass):
            return False
        return any("go2rtc" in str(slug) for slug in (get_addons_info(hass) or {}))
    except Exception:  # noqa: BLE001 - no Supervisor
        return False


async def suggested_go2rtc(hass) -> str:
    """The go2rtc address to offer: the URL of the go2rtc integration (with Home Assistant's LAN address when it
    points to Home Assistant itself), else Home Assistant's LAN address with port 1984 when the go2rtc app is
    installed; empty when none is known (the built-in go2rtc of Home Assistant is not reachable from a player)."""
    host = None
    for entry in hass.config_entries.async_entries("go2rtc"):
        url = (entry.data or {}).get("url")
        if not url:
            continue
        p = urlsplit(url)
        if p.hostname and p.hostname not in LOOPBACK:
            return url.rstrip("/")
        host = host or await _ha_address(hass)
        if host:
            return "%s://%s:%d" % (p.scheme or "http", host, p.port or GO2RTC_PORT)
    if _go2rtc_app_installed(hass):
        host = host or await _ha_address(hass)
        if host:
            return "http://%s:%d" % (host, GO2RTC_PORT)
    return ""


def offer_setup(status: dict | None) -> bool:
    """Offer the setup step after adding: the player can be set up and says it was never set up."""
    return bool(status) and "setup" in (status.get("capabilities") or []) and status.get("configured") is False


async def send(api, server: str, camera: str | None) -> dict:
    """{} when sent, else form errors: invalid_server, already_set_up, forbidden, cannot_connect."""
    try:
        await api.setup(server.strip(), (camera or "").strip() or None)
    except CamAlertAlreadySetUp:
        return {CONF_GO2RTC: "already_set_up"}
    except CamAlertForbidden:
        return {"base": "forbidden"}
    except CamAlertError as err:
        if "camera" in str(err):
            return {CONF_CAMERA: "invalid_camera"}
        if "invalid" in str(err):
            return {CONF_GO2RTC: "invalid_server"}
        return {"base": "cannot_connect"}
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Unexpected error while setting up a CamAlert player")
        return {"base": "unknown"}
    return {}


# --- what the setup forms offer (#137) --------------------------------------------------------------------------------
async def _used_by(hass, entry) -> tuple[str, str]:
    """(go2rtc address, default camera) of an added player; empty when unknown. A notification app keeps them in
    its entry; a CamAlert player tells them in its problem report (#132: settings without secrets); a browser
    player also in its hello."""
    from .apps import CONF_DEFAULT_CAMERA, CONF_SERVER, is_app
    from .browser import CONF_BROWSER_ID, hub, is_browser
    if is_app(entry.data):
        return entry.data.get(CONF_SERVER) or "", entry.data.get(CONF_DEFAULT_CAMERA) or ""
    server = ""
    if is_browser(entry.data):  # a connected browser says its go2rtc when it connects
        server = hub(hass).hello(entry.data.get(CONF_BROWSER_ID, "")).get("server", "")
    api = getattr(getattr(entry, "runtime_data", None), "api", None)
    if api is None or "report" not in (api.capabilities or []):
        return server, ""
    try:
        async with asyncio.timeout(LOOKUP_TIMEOUT):
            answer = await api.report()
    except Exception:  # noqa: BLE001 - offline, older or refusing player: just not offered
        return server, ""
    settings = ((answer or {}).get("report") or {}).get("settings") or {}
    return str(settings.get("server") or server), str(settings.get("camera") or "")


class Known:
    """The go2rtc servers to offer, most used first, and the default camera per go2rtc."""

    def __init__(self, servers=None, cameras=None):
        self.servers = list(servers or [])
        self.cameras = dict(cameras or {})  # server -> Counter of default cameras

    def preselected(self) -> str:
        """The go2rtc to fill in: only when exactly one is known."""
        return self.servers[0] if len(self.servers) == 1 else ""

    def camera(self, server: str, offered: list[str] | None) -> str:
        """The default camera most players of this go2rtc use (one that it has, when its list is known)."""
        from .apps import normalize_server
        for name, _n in (self.cameras.get(normalize_server(server)) or Counter()).most_common():
            if offered is None or name in offered:
                return name
        return ""


async def known_go2rtc(hass) -> Known:
    """The go2rtc addresses the added players use (#137), most used first, then Home Assistant's own go2rtc."""
    from .apps import NAME, normalize_server
    from .const import DOMAIN
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by]
    used = await asyncio.gather(*(_used_by(hass, e) for e in entries))
    count, cameras = Counter(), {}
    for server, camera in used:
        server = normalize_server(server)  # "" for a scrubbed (user:pass@) or invalid address
        if not server:
            continue
        count[server] += 1
        if camera and NAME.match(camera):
            cameras.setdefault(server, Counter())[camera] += 1
    servers = [s for s, _n in count.most_common()]
    own = normalize_server(await suggested_go2rtc(hass))
    if own and own not in servers:
        servers.append(own)
    return Known(servers, cameras)


async def go2rtc_cameras(hass, server: str) -> list[str] | None:
    """The cameras of a go2rtc in the local network (its /api/streams, helper streams left out as the players do);
    None when it cannot be asked (then the camera stays free text)."""
    from .apps import normalize_server, setup_cameras
    from .browser import lan_server
    try:
        base = await lan_server(hass, normalize_server(server))
        text = await _streams(hass, base) if base else None
    except Exception:  # noqa: BLE001 - not reachable, timeout, TLS: free text
        return None
    return (setup_cameras(text) or None) if text is not None else None


async def _streams(hass, base: str) -> str | None:
    """go2rtc's /api/streams answer, None unless 200."""
    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    async with asyncio.timeout(LOOKUP_TIMEOUT):
        async with async_get_clientsession(hass).get(base + "/api/streams") as resp:
            if resp.status != 200:
                return None
            return (await resp.content.read(STREAMS_MAX)).decode("utf-8", "replace")


async def all_cameras(hass, servers: list[str]) -> list[str] | None:
    """The cameras of several go2rtc servers together, sorted; None when none could be asked."""
    lists = await asyncio.gather(*(go2rtc_cameras(hass, s) for s in servers))
    found = [x for x in lists if x is not None]
    return sorted({n for x in found for n in x}) if found else None


_VERSION = re.compile(r"\s+\d[\d.]*")


def browser_title(status: dict | None, name: str, browser_id: str) -> str:
    """The name of a new browser player (#137): its own name, else the browser and system it runs in
    ("CamAlert Chrome (Windows)", from the player's status), else "CamAlert browser <end of its id>"."""
    if name:
        return name
    label = _VERSION.sub("", str((status or {}).get("browser") or "")).strip()
    if label and not label.startswith("?"):
        return "CamAlert %s" % label[:40]
    return "CamAlert browser %s" % browser_id[-4:]
