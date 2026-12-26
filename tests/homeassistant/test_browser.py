"""Browser players (#92 web player, #127 extension): the CamAlert API over Home Assistant's WebSocket, discovery,
BrowserApi, the go2rtc view (local network only) and the served web player."""
import asyncio
from unittest.mock import patch

from aiohttp import web
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from conftest import DOMAIN

BID = "webtest0000001"


class FakeBrowser:
    """A browser player on a Home Assistant WebSocket test client: answers the requests like the JS core."""

    def __init__(self, ws, bid=BID, name="Wall tablet", server="http://127.0.0.1:1984", more=None):
        self.ws, self.bid, self.name, self.server, self.more = ws, bid, name, server, more
        self.requests = []
        self.screen = "none"
        self.task = None
        self.next = 100
        self.answer = None  # override: f(action, params) -> (code, body) or None

    async def connect(self):
        hello = {"id": 1, "type": "camalert/browser/connect", "browser_id": self.bid, "name": self.name,
                 "version": "1.3.1", "server": self.server}
        if self.more is not None:
            hello["more_servers"] = self.more
        await self.ws.send_json(hello)
        msg = await self.ws.receive_json()
        assert msg["success"], msg
        self.task = asyncio.create_task(self._loop())
        return self

    def _default(self, action, params):
        if action == "status":
            return 200, {"result": True, "version": "1.3.1", "id": self.bid, "name": self.name, "platform": "browser",
                         "api_version": 1, "capabilities": ["cameras", "dnd", "events", "hide", "hold", "log", "mosaic",
                                                            "screen", "settings", "setup", "show", "status", "test"],
                         "min_ha_version": "1.0.0", "window": None, "live": None, "paused": False, "dnd": False,
                         "mqtt": False, "screen": self.screen, "configured": True, "position": "top_right",
                         "size": "medium"}
        if action == "cameras":
            return 200, {"result": True, "cameras": [{"name": "front_door", "title": "Front door", "snapshot": True}]}
        if action == "show":
            self.screen = "photo"
            return 200, {"result": True, "action": "show", "cam": params.get("cam", "front_door")}
        if action == "hide":
            self.screen = "none"
            return 200, {"result": True, "action": "hide"}
        if action in ("events", "log"):
            return 200, {"result": True, "events": [], "lines": []}
        if action == "settings":
            return 200, {"result": True, "position": "top_right", "size": "medium"}
        return 404, {"result": False, "error": "unknown action"}

    async def _loop(self):
        while True:
            msg = await self.ws.receive_json()
            if msg.get("type") != "event" or msg["event"].get("type") != "request":
                continue
            r = msg["event"]
            self.requests.append((r["action"], r["params"]))
            out = (self.answer and self.answer(r["action"], r["params"])) or self._default(r["action"], r["params"])
            if out == "silent":
                continue
            self.next += 1
            await self.ws.send_json({"id": self.next, "type": "camalert/browser/reply", "request_id": r["id"],
                                     "code": out[0], "body": out[1]})

    async def close(self):
        if self.task:
            self.task.cancel()
        await self.ws.close()


async def _ha(hass):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()


def browser_entry(bid=BID, title="Wall tablet"):
    return MockConfigEntry(domain=DOMAIN, title=title, unique_id=bid, data={"type": "browser", "browser_id": bid})


async def test_a_new_browser_is_discovered_and_added(hass, hass_ws_client):
    await _ha(hass)
    b = await FakeBrowser(await hass_ws_client(hass)).connect()
    await hass.async_block_till_done()
    flows = [f for f in hass.config_entries.flow.async_progress() if f["handler"] == DOMAIN]
    assert len(flows) == 1 and flows[0]["context"]["source"] == "browser"
    assert flows[0]["context"]["title_placeholders"] == {"name": "Wall tablet"}
    result = await hass.config_entries.flow.async_configure(flows[0]["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"type": "browser", "browser_id": BID}
    assert result["title"] == "Wall tablet"
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.runtime_data.api.model == "Web browser"
    assert entry.runtime_data.data["platform"] == "browser"
    assert ("status", {}) in b.requests
    # the same browser again: no second offer
    b2 = await FakeBrowser(await hass_ws_client(hass)).connect()
    await hass.async_block_till_done()
    assert not [f for f in hass.config_entries.flow.async_progress() if f["handler"] == DOMAIN]
    await b.close()
    await b2.close()


async def test_the_desktop_app_is_not_called_a_web_browser(hass, hass_ws_client):
    """#172: the Windows or Linux app connects like the browser player, but the device is a desktop app."""
    await _ha(hass)
    b = FakeBrowser(await hass_ws_client(hass), name="CamAlert DESK")
    b.answer = lambda action, params: (200, dict(b._default(action, params)[1], browser="Desktop app (Windows)")) \
        if action == "status" else None
    await b.connect()
    await hass.async_block_till_done()
    flow = [f for f in hass.config_entries.flow.async_progress() if f["handler"] == DOMAIN][0]
    assert flow["context"]["title_placeholders"] == {"name": "CamAlert DESK"}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["title"] == "CamAlert DESK"
    await hass.async_block_till_done()
    assert hass.config_entries.async_entries(DOMAIN)[0].runtime_data.api.model == "Desktop app"
    await b.close()


async def test_a_browser_without_a_name_is_named_after_the_browser(hass, hass_ws_client):
    """#137: no name of its own: "CamAlert <browser> (<system>)" from its status, not "CamAlert browser <id>"."""
    await _ha(hass)
    b = FakeBrowser(await hass_ws_client(hass), name="")
    b.answer = lambda action, params: (200, dict(b._default(action, params)[1], browser="Edge 142 (Windows)")) \
        if action == "status" else None
    await b.connect()
    await hass.async_block_till_done()
    flow = [f for f in hass.config_entries.flow.async_progress() if f["handler"] == DOMAIN][0]
    assert flow["context"]["title_placeholders"] == {"name": "CamAlert browser 0001"}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["title"] == "CamAlert Edge (Windows)"
    await hass.async_block_till_done()
    await b.close()


async def test_a_new_hello_on_the_same_connection(hass, hass_ws_client):
    """#163: a browser with a new name or go2rtc address subscribes again without closing its connection: requests go
    to the new subscription, the go2rtc view knows the new address, and nothing is left when the browser goes."""
    from custom_components.camalert.browser import hub
    await _ha(hass)
    ws = await hass_ws_client(hass)
    b = await FakeBrowser(ws).connect()
    await ws.send_json({"id": 50, "type": "camalert/browser/connect", "browser_id": BID, "name": "Desk",
                        "version": "1.3.1", "server": "http://127.0.0.1:1985"})
    for _ in range(100):
        if hub(hass).hello(BID).get("name") == "Desk":
            break
        await asyncio.sleep(0.02)
    assert hub(hass).hello(BID)["server"] == "http://127.0.0.1:1985"
    code, body = await hub(hass).request(BID, "show", {"cam": "garden"})
    assert code == 200 and body["cam"] == "garden"
    await b.close()
    for _ in range(100):
        if not hub(hass).connected(BID):
            break
        await asyncio.sleep(0.02)
    assert not hub(hass).connected(BID)


async def test_setup_step_and_options_send_the_go2rtc_address_to_a_browser(hass, hass_ws_client):
    """#122 for a browser player: the setup step after the discovery flow sends the go2rtc address and the default
    camera to the browser (request "setup"), and so do the options later (a local address)."""
    await _ha(hass)
    b = FakeBrowser(await hass_ws_client(hass), server="")
    settings = {}

    def answer(action, params):
        if action == "status":
            code, body = b._default(action, params)
            return code, dict(body, configured=bool(settings.get("server")))
        if action == "setup":
            settings.update(server=params["server"], camera=params.get("camera", ""))
            return 200, {"result": True}
        return None
    b.answer = answer
    await b.connect()
    await hass.async_block_till_done()
    flow = [f for f in hass.config_entries.flow.async_progress() if f["handler"] == DOMAIN][0]
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "setup"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"go2rtc_server": "http://192.168.1.10:1984", "camera": "front_door"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert ("setup", {"server": "http://192.168.1.10:1984", "camera": "front_door"}) in b.requests
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert {"go2rtc_server", "camera"} <= {str(k) for k in flow["data_schema"].schema}
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"parent_device": "auto", "go2rtc_server": "http://192.168.1.20:1984", "camera": "garden"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert settings == {"server": "http://192.168.1.20:1984", "camera": "garden"}
    await hass.async_block_till_done()
    await b.close()


async def test_a_deleted_browser_player_is_offered_again(hass, hass_ws_client):
    """After the player was deleted in Home Assistant the browser is offered again: at once while it is connected,
    and on its next connect (not only once per Home Assistant run). An ignored one is not offered."""
    await _ha(hass)
    b = await FakeBrowser(await hass_ws_client(hass)).connect()
    await hass.async_block_till_done()

    def offers():
        return [f for f in hass.config_entries.flow.async_progress() if f["handler"] == DOMAIN]
    assert len(offers()) == 1
    await hass.config_entries.flow.async_configure(offers()[0]["flow_id"], {})
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert not offers()
    assert (await hass.config_entries.async_remove(entry.entry_id))["require_restart"] is False
    await hass.async_block_till_done()
    assert len(offers()) == 1  # still connected: offered again at once
    # a reconnect while the offer is open: no second one
    await b.close()
    b = await FakeBrowser(await hass_ws_client(hass)).connect()
    await hass.async_block_till_done()
    assert len(offers()) == 1
    # the offer dismissed (flow aborted), then the next connect offers it again
    hass.config_entries.flow.async_abort(offers()[0]["flow_id"])
    await b.close()
    b = await FakeBrowser(await hass_ws_client(hass)).connect()
    await hass.async_block_till_done()
    assert len(offers()) == 1
    # ignored: never offered again
    await hass.config_entries.flow.async_init(DOMAIN, context={"source": "ignore"},
                                             data={"unique_id": BID, "title": "Wall tablet"})
    await hass.async_block_till_done()
    await b.close()
    b = await FakeBrowser(await hass_ws_client(hass)).connect()
    await hass.async_block_till_done()
    assert not offers()
    await b.close()


async def test_confirm_fails_while_the_browser_is_gone(hass, hass_ws_client):
    await _ha(hass)
    b = await FakeBrowser(await hass_ws_client(hass), bid="webgone0000001", name="").connect()
    await hass.async_block_till_done()
    flow = [f for f in hass.config_entries.flow.async_progress() if f["handler"] == DOMAIN][0]
    assert flow["context"]["title_placeholders"]["name"].endswith("0001")
    await b.close()
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "cannot_connect"}


async def test_actions_reach_the_browser(hass, hass_ws_client):
    await _ha(hass)
    entry = browser_entry()
    entry.add_to_hass(hass)
    b = await FakeBrowser(await hass_ws_client(hass)).connect()
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.data["screen"] == "none"
    await hass.services.async_call(DOMAIN, "show", {"camera": "front_door", "seconds": 20, "priority": "high"},
                                   blocking=True)
    action, params = [r for r in b.requests if r[0] == "show"][-1]
    assert params["cam"] == "front_door" and params["sec"] == 20 and params["priority"] == "high"
    await hass.services.async_call(DOMAIN, "hide", {}, blocking=True)
    assert b.requests[-1][0] == "hide" or ("hide", {}) in b.requests
    # what a browser player does not have is refused at once, without asking it
    api = entry.runtime_data.api
    from custom_components.camalert.api import CamAlertNotSupported
    for call in (api.webhook("http://192.168.1.20:8123/x"), api.update("9.9.9"), api.ptz("front_door", "up")):
        try:
            await call
        except CamAlertNotSupported:
            pass
        else:
            raise AssertionError("not refused")
    assert api.configuration_url is None
    await b.close()


async def test_answers_map_like_http_and_timeouts(hass, hass_ws_client, monkeypatch):
    from custom_components.camalert import browser
    from custom_components.camalert.api import CamAlertError
    monkeypatch.setattr(browser, "TIMEOUT", 0.3)
    await _ha(hass)
    b = await FakeBrowser(await hass_ws_client(hass)).connect()
    api = browser.BrowserApi(hass, BID)
    b.answer = lambda a, p: (400, {"result": False, "error": "invalid camera name"}) if a == "show" else None
    try:
        await api.show("bad name")
    except CamAlertError as err:
        assert "invalid camera name" in str(err)
    b.answer = lambda a, p: "silent" if a == "hide" else None
    try:
        await api.hide()
    except CamAlertError as err:
        assert "did not answer" in str(err)
    assert (await api.status())["platform"] == "browser"
    await b.close()
    await hass.async_block_till_done()
    try:
        await api.status()
    except CamAlertError as err:
        assert "not connected" in str(err) or "disconnected" in str(err)
    else:
        raise AssertionError("no error")


async def test_only_the_asked_connection_may_answer(hass, hass_ws_client):
    from custom_components.camalert import browser
    await _ha(hass)
    b = await FakeBrowser(await hass_ws_client(hass)).connect()
    b.answer = lambda a, p: "silent"
    other = await hass_ws_client(hass)
    task = asyncio.create_task(browser.BrowserApi(hass, BID).status())
    for _ in range(50):
        if b.requests:
            break
        await asyncio.sleep(0.02)
    await other.send_json({"id": 5, "type": "camalert/browser/reply", "request_id": 1, "code": 200, "body": {}})
    msg = await other.receive_json()
    assert msg["success"] is False and msg["error"]["code"] == "not_found"
    await b.close()
    try:
        await task
    except Exception:  # noqa: BLE001 - disconnected or timed out: either way not answered by the other client
        pass
    await other.close()


async def test_reconfigure_is_refused_for_a_browser(hass):
    await _ha(hass)
    entry = browser_entry()
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "browser_player"


async def go2rtc_fake():
    seen = []

    async def frame(request):
        seen.append(("GET", request.path, request.query_string))
        return web.Response(body=b"\xff\xd8jpeg", content_type="image/jpeg")

    async def streams(request):
        seen.append(("GET", request.path, request.query_string))
        return web.json_response({"front_door": {"producers": []}})

    async def mjpeg(request):
        resp = web.StreamResponse(headers={"Content-Type": "multipart/x-mixed-replace; boundary=frame"})
        await resp.prepare(request)
        await resp.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n\xff\xd8\r\n")
        return resp

    async def webrtc(request):
        seen.append(("POST", request.path, await request.text()))
        return web.Response(text="v=0 answer", content_type="application/sdp")

    app = web.Application()
    app.router.add_get("/api/frame.jpeg", frame)
    app.router.add_get("/api/streams", streams)
    app.router.add_get("/api/stream.mjpeg", mjpeg)
    app.router.add_post("/api/webrtc", webrtc)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    return runner, "http://127.0.0.1:%d" % port, seen


async def test_go2rtc_view_and_static_files(hass, hass_ws_client, hass_client, socket_enabled):
    await _ha(hass)
    runner, url, seen = await go2rtc_fake()
    entry = browser_entry()
    entry.add_to_hass(hass)
    b = await FakeBrowser(await hass_ws_client(hass), server=url).connect()
    client = await hass_client()
    r = await client.get("/api/camalert/go2rtc/%s/api/frame.jpeg?src=front_door&cache=10s" % BID)
    assert r.status == 200 and await r.read() == b"\xff\xd8jpeg"
    assert seen[-1] == ("GET", "/api/frame.jpeg", "src=front_door&cache=10s")
    r = await client.get("/api/camalert/go2rtc/%s/api/streams" % BID)
    assert (await r.json()) == {"front_door": {"producers": []}}
    r = await client.get("/api/camalert/go2rtc/%s/api/stream.mjpeg?src=front_door" % BID)
    assert r.status == 200 and (await r.content.read(9)) == b"--frame\r\n"
    r = await client.post("/api/camalert/go2rtc/%s/api/webrtc?src=front_door" % BID, data="v=0 offer",
                          headers={"Content-Type": "application/sdp"})
    assert r.status == 200 and await r.text() == "v=0 answer"
    # refused: other paths, wrong method, unknown browser, too large
    assert (await client.get("/api/camalert/go2rtc/%s/api/config" % BID)).status == 404
    assert (await client.get("/api/camalert/go2rtc/%s/api/webrtc" % BID)).status == 404
    assert (await client.get("/api/camalert/go2rtc/webnobody00001/api/streams")).status == 404
    big = await client.post("/api/camalert/go2rtc/%s/api/webrtc" % BID, data=b"x" * 70000)
    assert big.status == 413
    # the web player itself is served without login
    page = await client.get("/camalert_static/page/player.html")
    assert page.status == 200 and "CamAlert" in await page.text()
    await b.close()
    await runner.cleanup()
    # go2rtc gone: 502
    b2 = await FakeBrowser(await hass_ws_client(hass), server=url).connect()
    assert (await client.get("/api/camalert/go2rtc/%s/api/streams" % BID)).status == 502
    await b2.close()


async def test_go2rtc_view_streams_mjpeg_part_by_part(hass, hass_ws_client, hass_client, socket_enabled):
    """#138: the MJPEG stream is passed on as it comes (no buffering, no total timeout), with its boundary."""
    await _ha(hass)
    got_first, closed = asyncio.Event(), asyncio.Event()
    part = b"--cam\r\nContent-Type: image/jpeg\r\nContent-Length: 4\r\n\r\n\xff\xd8%c\xd9\r\n"

    async def mjpeg(request):
        resp = web.StreamResponse(headers={"Content-Type": "multipart/x-mixed-replace; boundary=cam"})
        await resp.prepare(request)
        await resp.write(part % 1)
        await got_first.wait()  # the second part only after the client has the first one
        await asyncio.sleep(1.5)  # a quiet camera: the stream stays open
        try:
            for n in range(2, 200):  # 5 frames a second until the proxy lets go
                await resp.write(part % n)
                await asyncio.sleep(0.2)
        except (asyncio.CancelledError, ConnectionResetError):
            closed.set()
            raise
        return resp

    app = web.Application()
    app.router.add_get("/api/stream.mjpeg", mjpeg)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    url = "http://127.0.0.1:%d" % site._server.sockets[0].getsockname()[1]
    browser_entry().add_to_hass(hass)
    b = await FakeBrowser(await hass_ws_client(hass), server=url).connect()
    client = await hass_client()
    r = await client.get("/api/camalert/go2rtc/%s/api/stream.mjpeg?src=front_door_jpeg" % BID)
    assert r.status == 200
    assert r.headers["Content-Type"] == "multipart/x-mixed-replace; boundary=cam"
    assert r.headers["Cache-Control"] == "no-store" and "Content-Length" not in r.headers
    first = await asyncio.wait_for(r.content.readexactly(len(part % 1)), 5)
    assert first == part % 1
    got_first.set()
    second = await asyncio.wait_for(r.content.readexactly(len(part % 2)), 10)
    assert second == part % 2
    r.close()  # the browser closes the window: the proxy stops reading go2rtc's stream at its next frame
    await asyncio.wait_for(closed.wait(), 10)
    await b.close()
    await runner.cleanup()


async def test_go2rtc_view_passes_a_frame_on_whole(hass, hass_ws_client, hass_client, socket_enabled):
    """A camera picture arrives in many network chunks (a real 1280x720 frame.jpeg is 100-300 kB): the view passes
    on every byte, with and without Content-Length (go2rtc sends chunked), also a large stream list. Reading only
    the first chunk gave the browser a JPEG with the right size but black or half pictures."""
    await _ha(hass)
    import os as _os
    picture = b"\xff\xd8" + _os.urandom(300 * 1024) + b"\xff\xd9"
    listing = {"cam%03d" % n: {"producers": [{"url": "rtsp://192.0.2.1/%d" % n}]} for n in range(400)}

    async def slow(request, body, content_type):
        headers = {"Content-Type": content_type}
        if request.query.get("length") == "1":
            headers["Content-Length"] = str(len(body))
        resp = web.StreamResponse(headers=headers)
        await resp.prepare(request)
        for i in range(0, len(body), 7000):  # many small writes with pauses: many chunks on the way
            await resp.write(body[i:i + 7000])
            await asyncio.sleep(0.002)
        await resp.write_eof()
        return resp

    async def frame(request):
        return await slow(request, picture, "image/jpeg")

    async def streams(request):
        import json as _json
        return await slow(request, _json.dumps(listing).encode(), "application/json")

    parts = b"".join(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n%s\r\n" % (len(picture), picture)
                     for _ in range(3))

    async def mjpeg(request):
        resp = web.StreamResponse(headers={"Content-Type": "multipart/x-mixed-replace; boundary=frame"})
        await resp.prepare(request)
        for i in range(0, len(parts), 7000):
            await resp.write(parts[i:i + 7000])
            await asyncio.sleep(0.001)
        await asyncio.sleep(30)  # the stream stays open
        return resp

    app = web.Application()
    app.router.add_get("/api/frame.jpeg", frame)
    app.router.add_get("/api/stream.mjpeg", mjpeg)
    app.router.add_get("/api/streams", streams)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    url = "http://127.0.0.1:%d" % site._server.sockets[0].getsockname()[1]
    browser_entry().add_to_hass(hass)
    b = await FakeBrowser(await hass_ws_client(hass), server=url).connect()
    client = await hass_client()
    for length in ("0", "1"):
        r = await client.get("/api/camalert/go2rtc/%s/api/frame.jpeg?src=front_door&length=%s" % (BID, length))
        assert r.status == 200 and r.headers["Content-Type"] == "image/jpeg"
        body = await r.read()
        assert len(body) == len(picture) and body == picture
        r = await client.get("/api/camalert/go2rtc/%s/api/streams?length=%s" % (BID, length))
        assert (await r.json()) == listing
    # the MJPEG stream: the same bytes, unchanged, as they come
    r = await client.get("/api/camalert/go2rtc/%s/api/stream.mjpeg?src=front_door" % BID)
    assert await asyncio.wait_for(r.content.readexactly(len(parts)), 20) == parts
    r.close()
    # too large: refused, not cut off
    picture = b"\xff\xd8" + b"\0" * (8 * 1024 * 1024 + 10)
    r = await client.get("/api/camalert/go2rtc/%s/api/frame.jpeg?src=front_door" % BID)
    assert r.status == 502
    await b.close()
    await runner.cleanup()


async def test_go2rtc_view_with_several_servers(hass, hass_ws_client, hass_client, socket_enabled):
    """#131: /s<n>/ goes to the n-th go2rtc server of the player's hello (s1 = server, s2... = more_servers)."""
    await _ha(hass)
    main, url1, seen1 = await go2rtc_fake()
    other, url2, seen2 = await go2rtc_fake()
    browser_entry().add_to_hass(hass)
    b = await FakeBrowser(await hass_ws_client(hass), server=url1, more=url2 + ",http://203.0.113.5:1984").connect()
    client = await hass_client()
    assert (await client.get("/api/camalert/go2rtc/%s/api/frame.jpeg?src=a" % BID)).status == 200
    assert seen1[-1] == ("GET", "/api/frame.jpeg", "src=a") and not seen2
    assert (await client.get("/api/camalert/go2rtc/%s/s2/api/frame.jpeg?src=b" % BID)).status == 200
    assert seen2[-1] == ("GET", "/api/frame.jpeg", "src=b")
    r = await client.post("/api/camalert/go2rtc/%s/s2/api/webrtc?src=b" % BID, data="v=0 offer")
    assert r.status == 200 and seen2[-1] == ("POST", "/api/webrtc", "v=0 offer")
    # the third server is outside the local network; a fourth does not exist; s1/ is not a server path
    assert (await client.get("/api/camalert/go2rtc/%s/s3/api/streams" % BID)).status == 403
    assert (await client.get("/api/camalert/go2rtc/%s/s4/api/streams" % BID)).status == 403
    assert (await client.get("/api/camalert/go2rtc/%s/s1/api/streams" % BID)).status == 404
    assert (await client.get("/api/camalert/go2rtc/%s/s2/api/config" % BID)).status == 404
    await b.close()
    await main.cleanup()
    await other.cleanup()


def test_server_of():
    from custom_components.camalert.browser import server_of
    hello = {"server": "http://a:1984", "more_servers": "http://b:1984, http://c:1984"}
    assert server_of(hello, "server") == "http://a:1984"
    assert [server_of(hello, n) for n in (2, 3, 4)] == ["http://b:1984", "http://c:1984", ""]
    assert server_of({}, 2) == "" and server_of({"more_servers": ""}, "server") == ""


async def test_go2rtc_view_only_in_the_local_network_and_with_login(hass, hass_ws_client, hass_client,
                                                                     hass_client_no_auth):
    await _ha(hass)
    browser_entry().add_to_hass(hass)
    b = await FakeBrowser(await hass_ws_client(hass), server="http://203.0.113.5:1984").connect()
    client = await hass_client()
    assert (await client.get("/api/camalert/go2rtc/%s/api/streams" % BID)).status == 403
    anon = await hass_client_no_auth()
    assert (await anon.get("/api/camalert/go2rtc/%s/api/streams" % BID)).status == 401
    await b.close()


async def test_lan_server_rule(hass):
    from custom_components.camalert.browser import lan_server
    assert await lan_server(hass, "http://192.168.1.10:1984/x") == "http://192.168.1.10:1984"
    assert await lan_server(hass, "http://[fd00::1]:1984") == "http://[fd00::1]:1984"
    assert await lan_server(hass, "http://nas.local:1984") == "http://nas.local:1984"
    assert await lan_server(hass, "http://go2rtc:1984") == "http://go2rtc:1984"
    assert await lan_server(hass, "http://203.0.113.5:1984") is None
    assert await lan_server(hass, "ftp://192.168.1.10") is None
    assert await lan_server(hass, "http://u:p@192.168.1.10") is None
    assert await lan_server(hass, "") is None
    with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("192.168.1.30", 0))]):
        assert await lan_server(hass, "https://go2rtc.example.org") == "https://go2rtc.example.org"
    with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("203.0.113.9", 0))]):
        assert await lan_server(hass, "https://go2rtc.example.org") is None
    with patch("socket.getaddrinfo", side_effect=OSError("no such host")):
        assert await lan_server(hass, "https://go2rtc.example.org") is None


async def test_setup_twice_and_without_http(hass):
    from custom_components.camalert import browser
    await browser.async_setup(hass)  # no http here: only the WebSocket commands
    await browser.async_setup(hass)  # once is enough
    assert hass.data[DOMAIN]["browser_setup"] is True
