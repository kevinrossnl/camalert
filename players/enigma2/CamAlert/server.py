# -*- coding: utf-8 -*-
# CamAlert - show IP cameras (via go2rtc) on an Enigma2 receiver.
# Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
"""HTTP API of the receiver: a thin Twisted adapter around camalert_core.api (routes, validation, access rules
and answers are the same on every player, see docs/integrations/api.md)."""
import os
import subprocess
import time
from urllib.parse import parse_qs

from twisted.web import resource, server
from twisted.internet import reactor, threads
from Components.config import config, configfile

from . import _, __version__
from .display import Controller, all_camera_names, camera_urls, log
from .camalert_core import api, discovery
from .camalert_core.present import SETUP_RECEIVED
from .camalert_core.obs.camlog import LOG
from .camalert_core.urls import valid_port

_port = None
_https = False
# #121: announced as _camalert._tcp while the API is on (avahi service file, else the core's mDNS responder)
ADVERTISER = discovery.Advertiser(log=lambda m, level="normal": log(m, level=level))
CERT = "/etc/enigma2/camalert.crt"
KEY = "/etc/enigma2/camalert.key"


def ensure_certificate():
    """Creates a self-signed certificate (10 years) for the HTTPS API if there is none yet."""
    if os.path.exists(CERT) and os.path.exists(KEY):
        return True
    try:
        subprocess.check_call(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650",
                               "-subj", "/CN=CamAlert", "-keyout", KEY, "-out", CERT],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.chmod(KEY, 0o600)
        return True
    except (OSError, subprocess.CalledProcessError) as e:
        log("could not create certificate:", e)
        return False


def _wizard_done(c):
    """The first-start wizard was finished (setting from #120; False on a plugin without it)."""
    try:
        return bool(c.wizard_done.value)
    except AttributeError:
        return False


SAY_PATH = "/tmp/camalert-say.wav"


def _say(url):
    """In a thread: download the announcement (WAV, local network) and play it after the chime (#89)."""
    from .camalert_core.speech import fetch_wav
    from .services import chime_command
    data = fetch_wav(url)
    with open(SAY_PATH, "wb") as f:
        f.write(data)
    time.sleep(1.2)  # after the window opened and the chime (if any) started
    subprocess.Popen(chime_command(SAY_PATH), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("spoken announcement", level="verbose")


class Backend(api.Backend):
    """What camalert_core.api needs from the Enigma2 plugin."""
    platform = "enigma2"
    version = __version__

    def settings(self):
        c = config.plugins.camalert
        return {"enabled": c.enabled.value, "allow": c.allow.value, "token": c.token.value,
                "duration": int(c.duration.value), "camera": c.camera.value, "dnd": bool(c.dnd.value),
                "ha_webhook": c.ha_webhook.value, "ha_webhook_secret": c.ha_webhook_secret.value,
                "allow_update": bool(c.allow_update.value), "speak": c.speak.value,
                "position": c.position.value, "size": c.size.value, "guest_mode": bool(c.guest_mode.value),
                "server": c.server.value, "source": c.source.value, "wizard_done": _wizard_done(c)}

    def controller(self):
        return Controller.instance

    def node(self):
        from .mqtt import node_id, node_name
        return node_id(), node_name()

    def cameras(self):
        """Runs in a thread (go2rtc mode needs the network)."""
        cams = []
        for n in all_camera_names():
            urls = camera_urls(n)
            cams.append({"name": n, "title": urls[2] if urls else n, "snapshot": bool(urls and urls[1])})
        ctl = Controller.instance
        if ctl is not None:
            ctl._names, ctl._names_at = [c["name"] for c in cams], time.time()
        return cams

    def set_webhook(self, url, secret=""):
        """Called from a thread (the webhook route resolves host names, #53): save on the main thread. secret signs
        the colour keys (#82)."""
        def save():
            c = config.plugins.camalert
            c.ha_webhook.value = url
            c.ha_webhook.save()
            c.ha_webhook_secret.value = secret
            c.ha_webhook_secret.save()
            configfile.save()
        reactor.callFromThread(save)

    def set_display(self, key, value):
        """Window position or size from the API (#84): saved on the main thread, used by the next window."""
        def save():
            item = getattr(config.plugins.camalert, key)
            item.value = value
            item.save()
            configfile.save()
        reactor.callFromThread(save)

    def speak(self, url, text, priority):
        """#89: fetch the WAV in a thread and play it next to the TV sound (ALSA, like the chime). Text without an
        audio url cannot be spoken on a receiver (no speech engine)."""
        if not url:
            log("spoken announcement skipped: no audio url (a receiver has no speech engine)", level="verbose")
            return False
        ctl = Controller.instance
        if ctl is not None and ctl.muted():
            log("spoken announcement skipped: the receiver is muted")
            return False
        threads.deferToThread(_say, url).addErrback(lambda e: log("spoken announcement failed:", e.getErrorMessage()))
        return True

    def set_guest(self, on):
        """Guest mode from the API (#11): saved on the main thread, applies to the next request at once."""
        self.set_display("guest_mode", bool(on))

    def set_setup(self, server, camera):
        """go2rtc address (and default camera) from Home Assistant (#122): saved on the main thread, then the
        camera list is refreshed and a short message is shown."""
        def save():
            c = config.plugins.camalert
            c.server.value = server
            c.server.save()
            if camera:
                c.camera.value = camera
                c.camera.save()
            configfile.save()
            refresh = getattr(Controller.instance, "refresh_names", None)
            if refresh is not None:
                refresh()  # the camera list of the new go2rtc
            from Screens.MessageBox import MessageBox
            from Tools import Notifications
            Notifications.AddPopup(_(SETUP_RECEIVED), MessageBox.TYPE_INFO, 5, id="CamAlertSetup")
        reactor.callFromThread(save)

    def log_tail(self, lines):
        return LOG.tail(lines)

    def metrics(self):
        from .display import metrics
        return metrics()

    def status_extra(self):
        from . import mqtt
        return {"mqtt": mqtt.connected()}

    def update_status(self):
        from . import updater
        return updater.STATE.as_status()

    def report_settings(self):
        """#132: {schema id: value}; camalert_core.report drops the secrets."""
        from .settingsio import report_values
        return report_values()

    def report_extra(self):
        """#132: model and image from /etc/image-version (no serial numbers or addresses)."""
        from .settingsio import image_info
        return image_info()

    def start_update(self, version):
        """#126: download, check, and install while in standby without a recording (updater.py)."""
        from . import updater
        updater.start(version)

    def settings_values(self):
        """#147: the settings as the menu export writes them."""
        from .settingsio import current
        return current()

    def apply_settings(self, values):
        """#147: saved like the menu import (settingsio.apply, on the main thread: this route does not block);
        then, as after the menu import, the API, MQTT and the camera list restart, a moment after the answer."""
        from .settingsio import apply
        changed = apply(values)
        if changed:
            reactor.callLater(1, restart_after_import)
        return changed

    def settings_backups(self):
        """#147: the menu's backup folder (/etc/enigma2/camalert-backups)."""
        from .settingsio import backups
        return backups()

    def log(self, message, level="normal"):
        log(message, level=level)


def restart_after_import():
    """What the settings screen does after an import or undo (setup.settings_replaced), for the HTTP API (#147)."""
    from . import mqtt
    start()
    mqtt.start()
    refresh = getattr(Controller.instance, "refresh_names", None)
    if refresh is not None:
        refresh()


BACKEND = Backend()


def write(req, resp):
    """Writes an api.Response to a Twisted request; returns the body for render()."""
    req.setResponseCode(resp.code)
    req.setHeader(b"content-type", resp.content_type.encode())
    for k, v in resp.headers.items():
        req.setHeader(k.encode(), v.encode())
    return resp.payload()


def finish(req, resp):
    try:
        req.write(write(req, resp))
        req.finish()
    except Exception:  # client went away
        pass


def to_request(req):
    def text(v):
        return v.decode("utf-8", "replace") if isinstance(v, bytes) else (v or "")
    method = text(req.method).upper()
    body = b""
    if method == "POST" and getattr(req, "content", None) is not None:
        req.content.seek(0)
        body = req.content.read(65536)
    # Twisted puts form bodies into req.args too: only the query string counts as args, the body is parsed by api
    query = text(req.uri).partition("?")[2]
    args = {k: v[0] for k, v in parse_qs(query, keep_blank_values=True).items()}
    return api.Request(method, text(req.path), args, req.getClientAddress().host,
                       text(req.getHeader(b"x-camalert-token")) or None, text(req.getHeader(b"user-agent")), body,
                       text(req.getHeader(b"content-type")))


class Api(resource.Resource):
    isLeaf = True

    def render(self, req):
        r = to_request(req)
        route = api.route_of(r.path)
        if route is not None and route.blocking:  # never block the GUI: answer from a thread
            threads.deferToThread(api.handle, BACKEND, r).addCallbacks(
                lambda resp: finish(req, resp),
                lambda err: finish(req, api.error(500, "internal error")))
            return server.NOT_DONE_YET
        return write(req, api.handle(BACKEND, r))


def announce():
    """#121: Home Assistant finds the receiver while its API listens and is on; call after the settings changed."""
    c = config.plugins.camalert
    info = None
    if _port is not None and discovery.should_advertise({"enabled": c.enabled.value, "allow": c.allow.value}):
        from .mqtt import node_id, node_name
        info = discovery.service_info(node_id(), node_name(), Backend.platform, Backend.version, api.API_VERSION,
                                      valid_port(c.http_port.value, 8099), _https)
    return ADVERTISER.update(info)


def site_of(root):
    """The web server, without Twisted's own log: that puts every address, also with ?token=..., in the debug log of
    Enigma2, which people share. CamAlert logs its requests itself, without secrets."""
    site = server.Site(root)
    site.log = lambda _request: None
    return site


def start():
    global _port, _https
    stop()
    _https = False
    root = resource.Resource()
    root.putChild(b"camalert", Api())
    c = config.plugins.camalert
    try:
        if c.api_https.value and ensure_certificate():
            from twisted.internet import ssl
            ctx = ssl.DefaultOpenSSLContextFactory(KEY, CERT)
            _port = reactor.listenSSL(valid_port(c.http_port.value, 8099), site_of(root), ctx)
            _https = True
            log("listening on port", valid_port(c.http_port.value, 8099), "(https)")
        else:
            _port = reactor.listenTCP(valid_port(c.http_port.value, 8099), site_of(root))
            log("listening on port", valid_port(c.http_port.value, 8099))
    except Exception as e:
        log("could not start HTTP API:", e)
    announce()


def stop():
    global _port
    if _port is not None:
        _port.stopListening()
        _port = None
