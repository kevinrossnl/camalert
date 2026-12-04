"""#122: Home Assistant sends its go2rtc address to a player: right after adding a player that was never set up,
and later in the options (a player that is set up only takes a local-network address)."""
from unittest.mock import AsyncMock, patch

import pytest

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from conftest import DOMAIN
from test_apps import FakeApp
from test_config_flow import form_input
from test_zeroconf import discover

from custom_components.camalert import go2rtc_setup


def field(result, key):
    for k, v in result["data_schema"].schema.items():
        if str(k) == key:
            return v
    raise KeyError(key)


def offered(result, key):
    """The options of a selector field; None for a free-text field (#137)."""
    v = field(result, key)
    return None if v is str else [o if isinstance(o, str) else o["value"] for o in v.config["options"]]


def suggested(result, key="go2rtc_server"):
    for k in result["data_schema"].schema:
        if str(k) == key:
            return (k.description or {}).get("suggested_value")
    raise KeyError(key)


async def add(hass, player):
    """Starts adding the player through the user step; returns the next step."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "player"})  # #95
    return await hass.config_entries.flow.async_configure(result["flow_id"], form_input(player))


async def test_new_player_gets_the_go2rtc_address(hass, player):
    player.settings["server"] = ""
    result = await add(hass, player)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "setup"
    assert result["description_placeholders"] == {"name": "Living room"}
    assert suggested(result) == ""  # Home Assistant knows no go2rtc a player can reach
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"go2rtc_server": "192.168.1.10:1984", "camera": "garden"})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["title"] == "Living room"
    assert (player.settings["server"], player.settings["camera"]) == ("http://192.168.1.10:1984", "garden")
    assert "go2rtc_server" not in result["data"]
    await hass.async_block_till_done()


async def test_any_address_for_a_new_player_and_skip(hass, player, kodi):
    player.settings["server"] = ""
    result = await add(hass, player)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"go2rtc_server": "ftp://x"})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"go2rtc_server": "invalid_server"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"go2rtc_server": "https://ha.public.example:1984", "camera": "a,b"})
    assert result["errors"] == {"camera": "invalid_camera"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"go2rtc_server": "https://ha.public.example:1984"})
    assert result["type"] is FlowResultType.CREATE_ENTRY  # never set up: any address
    assert player.settings["server"] == "https://ha.public.example:1984"
    kodi.settings["server"] = ""
    result = await add(hass, kodi)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})  # empty = skip
    assert result["type"] is FlowResultType.CREATE_ENTRY and kodi.settings["server"] == ""
    await hass.async_block_till_done()


async def test_no_step_for_a_set_up_or_older_player(hass, player, kodi):
    result = await add(hass, player)  # set up already
    assert result["type"] is FlowResultType.CREATE_ENTRY
    kodi.settings["server"] = ""
    kodi.capabilities = ["cameras", "post", "show", "status"]  # a player from before #122
    result = await add(hass, kodi)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_discovered_new_player_gets_the_step_too(hass, player):
    player.settings["server"] = ""
    result = await discover(hass, player)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "setup"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"go2rtc_server": "192.168.1.10"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert player.settings["server"] == "http://192.168.1.10:1984"
    await hass.async_block_till_done()


async def test_suggested_address(hass):
    assert await go2rtc_setup.suggested_go2rtc(hass) == ""
    MockConfigEntry(domain="go2rtc", data={"url": "http://192.168.1.20:1984/"}).add_to_hass(hass)
    assert await go2rtc_setup.suggested_go2rtc(hass) == "http://192.168.1.20:1984"


async def test_suggested_address_of_ha_itself(hass):
    MockConfigEntry(domain="go2rtc", data={"url": "http://localhost:1984"}).add_to_hass(hass)
    with patch.object(go2rtc_setup, "_ha_address", AsyncMock(return_value="192.168.1.7")):
        assert await go2rtc_setup.suggested_go2rtc(hass) == "http://192.168.1.7:1984"
    with patch.object(go2rtc_setup, "_go2rtc_app_installed", return_value=True), \
            patch.object(go2rtc_setup, "_ha_address", AsyncMock(return_value="192.168.1.7")), \
            patch.object(hass.config_entries, "async_entries", return_value=[]):  # only the go2rtc app
        assert await go2rtc_setup.suggested_go2rtc(hass) == "http://192.168.1.7:1984"


async def test_options_send_the_address(hass, player, setup):
    player.settings["server"] = "http://127.0.0.1:9"  # the go2rtc it uses (offered, #137): not reachable
    entry = await setup(hass, player)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert {"go2rtc_server", "camera"} <= {str(k) for k in flow["data_schema"].schema}
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"parent_device": "auto", "go2rtc_server": "http://8.8.8.8:1984"})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"go2rtc_server": "already_set_up"}
    assert player.settings["server"] == "http://127.0.0.1:9"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"parent_device": "auto", "go2rtc_server": "http://192.168.1.20:1984", "camera": "garden"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert (player.settings["server"], player.settings["camera"]) == ("http://192.168.1.20:1984", "garden")
    assert entry.options == {"parent_device": "auto", "doorbell": [], "doorbell_camera": ""}  # the address is sent, not kept
    await hass.async_block_till_done()


async def test_options_without_setup_capability(hass, player, setup):
    player.capabilities = ["cameras", "post", "show", "status", "dnd"]
    entry = await setup(hass, player)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert "go2rtc_server" not in {str(k) for k in flow["data_schema"].schema}


async def test_send_errors():
    from custom_components.camalert.api import CamAlertError, CamAlertForbidden

    class Api:
        def __init__(self, err):
            self.err = err

        async def setup(self, server, camera):
            raise self.err
    assert await go2rtc_setup.send(Api(CamAlertForbidden("x")), "http://192.168.1.10", None) == {"base": "forbidden"}
    assert await go2rtc_setup.send(Api(CamAlertError("timeout")), "http://192.168.1.10", None) == \
        {"base": "cannot_connect"}
    assert await go2rtc_setup.send(Api(RuntimeError("boom")), "http://192.168.1.10", None) == {"base": "unknown"}


async def test_ha_address(hass):
    with patch("homeassistant.components.network.async_get_source_ip", AsyncMock(return_value="192.168.1.7")):
        assert await go2rtc_setup._ha_address(hass) == "192.168.1.7"
    with patch("homeassistant.components.network.async_get_source_ip", AsyncMock(side_effect=RuntimeError)), \
            patch("homeassistant.helpers.network.get_url", return_value="http://192.168.1.8:8123"):
        assert await go2rtc_setup._ha_address(hass) == "192.168.1.8"
    with patch("homeassistant.components.network.async_get_source_ip", AsyncMock(side_effect=RuntimeError)), \
            patch("homeassistant.helpers.network.get_url", side_effect=RuntimeError):
        assert await go2rtc_setup._ha_address(hass) is None
    assert go2rtc_setup._go2rtc_app_installed(hass) is False  # no Supervisor in tests


@pytest.fixture
async def go2rtc(socket_enabled):
    """A go2rtc with front_door, garden and the helper front_door_jpeg (test_apps.STREAMS)."""
    g = await FakeApp().start()
    yield g
    await g.stop()


async def test_setup_offers_the_go2rtc_of_the_other_players(hass, player, kodi, go2rtc, setup):
    """#137: one go2rtc known from the added players: preselected, its cameras offered, the default camera the one
    the other players use."""
    player.settings.update(server=go2rtc.server, camera="garden")
    await setup(hass, player)
    kodi.settings["server"] = ""
    result = await add(hass, kodi)
    assert result["step_id"] == "setup"
    assert offered(result, "go2rtc_server") == [go2rtc.server]
    assert suggested(result) == go2rtc.server
    assert offered(result, "camera") == ["front_door", "garden"]  # no front_door_jpeg helper
    assert suggested(result, "camera") == "garden"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"go2rtc_server": go2rtc.server, "camera": "garden"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert (kodi.settings["server"], kodi.settings["camera"]) == (go2rtc.server, "garden")
    await hass.async_block_till_done()


async def test_setup_with_several_go2rtc_servers(hass, player, kodi, go2rtc, setup):
    """#137: several known: none preselected, the cameras of every reachable one offered; an address typed by hand
    still works, and Home Assistant's own go2rtc comes last."""
    player.settings.update(server=go2rtc.server, camera="garden")
    await setup(hass, player)
    MockConfigEntry(domain=DOMAIN, unique_id="app-1", data={  # a notification app on another, unreachable go2rtc
        "type": "app", "app": "pipup", "host": "127.0.0.1", "port": 9, "go2rtc": "http://127.0.0.1:9",
        "camera": "front_door"}).add_to_hass(hass)
    kodi.settings["server"] = ""
    with patch.object(go2rtc_setup, "suggested_go2rtc", AsyncMock(return_value="http://127.0.0.1:8/")):
        result = await add(hass, kodi)  # Home Assistant's own go2rtc (not reachable either)
    assert offered(result, "go2rtc_server") == [go2rtc.server, "http://127.0.0.1:9", "http://127.0.0.1:8"]
    assert not suggested(result) and not suggested(result, "camera")
    assert offered(result, "camera") == ["front_door", "garden"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"go2rtc_server": "127.0.0.1:7", "camera": "a,b"})
    assert result["errors"] == {"camera": "invalid_camera"}
    assert offered(result, "camera") is None  # the typed go2rtc cannot be asked: free text
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"go2rtc_server": "127.0.0.1:7"})
    assert result["type"] is FlowResultType.CREATE_ENTRY and kodi.settings["server"] == "http://127.0.0.1:7"
    await hass.async_block_till_done()


async def test_setup_without_a_known_go2rtc_is_free_text(hass, player):
    """#137: nothing known: both fields free text, nothing filled in."""
    player.settings["server"] = ""
    result = await add(hass, player)
    assert offered(result, "go2rtc_server") is None and offered(result, "camera") is None
    assert not suggested(result) and not suggested(result, "camera")


async def test_known_go2rtc_skips_unknown_and_scrubbed_addresses(hass, player, kodi, setup):
    player.settings.update(server="http://***:***@192.168.1.10:1984", camera="garden")  # scrubbed by the report
    await setup(hass, player)
    kodi.capabilities = ["cameras", "post", "show", "status"]  # no report: nothing to read
    await setup(hass, kodi)
    known = await go2rtc_setup.known_go2rtc(hass)
    assert known.servers == [] and known.preselected() == ""
    assert known.camera("http://192.168.1.10:1984", None) == ""


async def test_options_offer_the_known_go2rtc_without_preselecting(hass, player, go2rtc, setup):
    player.settings.update(server=go2rtc.server)
    entry = await setup(hass, player)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert offered(flow, "go2rtc_server") == [go2rtc.server]
    assert offered(flow, "camera") == ["front_door", "garden"]
    assert suggested(flow) is None  # saving the options must not send it again
    await hass.async_block_till_done()


async def test_go2rtc_cameras(hass, go2rtc):
    assert await go2rtc_setup.go2rtc_cameras(hass, go2rtc.server) == ["front_door", "garden"]
    assert await go2rtc_setup.go2rtc_cameras(hass, "http://8.8.8.8:1984") is None  # not in the local network
    assert await go2rtc_setup.go2rtc_cameras(hass, go2rtc.server + "/nothing/") is None  # invalid address
    with patch.object(go2rtc_setup, "LOOKUP_TIMEOUT", 0.01):
        assert await go2rtc_setup.go2rtc_cameras(hass, "http://127.0.0.1:9") is None
    assert await go2rtc_setup.all_cameras(hass, ["http://127.0.0.1:9"]) is None


def test_browser_title():
    assert go2rtc_setup.browser_title({"browser": "Chrome 131 (Windows)"}, "", "abcdef1234") == \
        "CamAlert Chrome (Windows)"
    assert go2rtc_setup.browser_title({"browser": "Firefox 140.0.1 (Linux)"}, "", "abcdef1234") == \
        "CamAlert Firefox (Linux)"
    assert go2rtc_setup.browser_title({"browser": "Chrome 131"}, "Kitchen tablet", "abcdef1234") == "Kitchen tablet"
    for status in (None, {}, {"browser": "?"}, {"browser": "? (Windows)"}):
        assert go2rtc_setup.browser_title(status, "", "abcdef1234") == "CamAlert browser 1234"
