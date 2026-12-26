"""Unit and HTTP integration tests for ubac-gui/rpc_bridge.py."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import urllib.error
import urllib.request

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
GUI_ROOT = REPO_ROOT / "ubac-gui"
if str(GUI_ROOT) not in sys.path:
    sys.path.insert(0, str(GUI_ROOT))

from controller import UbacController  # noqa: E402
from modules.extensions_manager import UBAC_REQUIRED_EXTENSIONS  # noqa: E402
from prefs import PreferencesStore  # noqa: E402
from rpc_bridge import UbacAssetServer, UbacRpcBridge  # noqa: E402
from system.session_ctl import set_logout_test_hook  # noqa: E402


@pytest.fixture
def isolated_bridge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("UBAC_DISABLE_LOGOUT", "1")
    ps = PreferencesStore(config_path=tmp_path / "ubac-config" / "preferences.json")
    ctl = UbacController(prefs_store=ps)
    bridge = UbacRpcBridge(ctl)
    srv = UbacAssetServer(bridge, host="127.0.0.1", port=0)
    bridge.asset_base_url = srv.start()
    yield bridge, srv
    srv.stop()


def test_rpc_bootstrap_and_onboarding_flow(isolated_bridge) -> None:
    bridge, _srv = isolated_bridge
    boot = bridge.dispatch("app.bootstrap")
    assert boot["version"] == "1.0.0"
    assert boot["stage"] == "wizard"
    assert boot["assetBaseUrl"].startswith("http://127.0.0.1:")
    assert boot["ubacIconUrl"].startswith(boot["assetBaseUrl"])

    res = bridge.dispatch("onboarding.executeWizard", {"profile": "balanced", "accentColor": "purple"})
    assert res["stage"] == "get_started"
    assert res["shouldLogout"] is True

    hook_called: list[bool] = []
    set_logout_test_hook(lambda: hook_called.append(True))
    try:
        lg = bridge.dispatch("session.logout", {"delayMs": 0})
        assert lg["triggered"] is True
        assert hook_called == [True]
    finally:
        set_logout_test_hook(None)

    done = bridge.dispatch("onboarding.completeWelcome")
    assert done["stage"] == "dashboard"


def test_rpc_fonts_workspace_and_font_streaming(isolated_bridge) -> None:
    bridge, _srv = isolated_bridge
    ws = bridge.dispatch("fonts.getWorkspace")
    assert ws["installedFonts"], "Expected installed fonts list"
    streamable = [f for f in ws["installedFonts"] if f["fontUrl"]]
    assert streamable, "Expected streamable web font URLs"
    assert len(ws["emojiPacks"]) == 6

    sample_url = streamable[0]["fontUrl"]
    with urllib.request.urlopen(sample_url, timeout=5) as resp:
        assert resp.status == 200
        assert len(resp.read()) > 100


def test_rpc_http_endpoint_and_path_traversal_blocked(isolated_bridge) -> None:
    bridge, _srv = isolated_bridge
    bad_url = f"{bridge.asset_base_url}/asset/font?path=/etc/passwd"
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(bad_url, timeout=5)
    assert exc_info.value.code == 403

    bad_img = f"{bridge.asset_base_url}/asset/image?path=/etc/shadow"
    with pytest.raises(urllib.error.HTTPError) as exc_info2:
        urllib.request.urlopen(bad_img, timeout=5)
    assert exc_info2.value.code in (403, 404)

    req = urllib.request.Request(
        f"{bridge.asset_base_url}/rpc",
        data=json.dumps({"id": "t1", "method": "wallpapers.listGroups", "params": {}}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        assert data["ok"] is True
        assert data["id"] == "t1"
        assert data["result"]["groups"]

    # Appearance, extensions, performance, backups, and about endpoints return valid payloads
    assert bridge.dispatch("appearance.getState")["suiteStatus"]["items"]
    assert len(bridge.dispatch("extensions.list")["extensions"]) == len(UBAC_REQUIRED_EXTENSIONS) == 10
    assert len(bridge.dispatch("performance.getState")["profiles"]) == 3
    assert "points" in bridge.dispatch("backups.list")

    about = bridge.dispatch("system.getAbout")
    assert about["app"]["version"] == "1.0.0"
    assert about["system"]["chip"]
    assert about["developer"]["profileUrl"] == "https://github.com/uzairshahidgithub"
    assert about["developer"]["email"] == "iuztech@proton.me"

    upd = bridge.dispatch("system.checkUpdate")
    assert upd["currentVersion"] == "1.0.0"
    assert "status" in upd
