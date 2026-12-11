"""0.2.41 — the core API must be capability-gated (Tauri-style IPC allow-list).

Before 0.2.41, Application registered all 20 core API methods
(system.*, window.*, storage.*, applicationUpdate.*) UNCONDITIONALLY. Any
JavaScript running in the window — which for an app that renders remote
content, ads or a third-party widget can be attacker-controlled — could reach
system.openPath (launch an arbitrary executable/URL), write to storage, or
drive the updater. Tauri 2.0 gates every IPC command behind an explicit
capability; this adds the same idea at group granularity.

DEFAULT is None = allow everything (byte-for-byte unchanged for existing apps).
Passing core_api=["storage"] registers ONLY that group; core_api=[] disables
all core APIs, leaving only business @api_method methods.

Each test is a mutation check: revert the 0.2.41 fix in application.py and
this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.application import Application
from fasthtml_desktop.bridge import api_method
from fasthtml_desktop.settings import Settings

CORE_GROUPS = ("system", "window", "storage", "applicationUpdate")


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Cap"\nslug="cap"\nversion="1.0.0"\n'
        'identifier="com.x.cap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def _groups_of(app: Application) -> set[str]:
    return {n.split(".", 1)[0] for n in app.bridge.methods}


# --- default: everything (backward compatibility) --------------------------

def test_default_registers_all_four_groups(settings):
    app = Application(settings)
    assert _groups_of(app) == set(CORE_GROUPS)
    # 0.2.46: the exact count is DERIVED from the core_api module's dict
    # literal (the dict moved out of application.py in the god-object split),
    # so the assertion cannot silently drift if a core method is added later.
    import pathlib
    import re
    import fasthtml_desktop.core_api as core_api
    src = pathlib.Path(core_api.__file__).read_text(encoding="utf-8")
    body = src[src.index("def build_core_api_registry"):]
    body = body[:body.index("\n\n\ndef gate_names")]
    declared = re.findall(r'"((?:system|window|storage|applicationUpdate)\.[A-Za-z]+)"\s*:', body)
    expect = len(set(declared))
    assert expect > 10, f"expected a substantial core API, parsed {expect}"
    assert len(dict(app.bridge.methods)) == expect, \
        f"expected {expect} core methods, got {len(dict(app.bridge.methods))}"


# --- explicit capability set ------------------------------------------------

def test_only_allowed_groups_are_registered(settings):
    app = Application(settings, core_api=["storage"])
    assert _groups_of(app) == {"storage"}
    assert set(app.bridge.methods) == {"storage.get", "storage.set", "storage.delete"}


def test_empty_capability_disables_all_core_api(settings):
    """core_api=[] is the locked-down posture: no core API at all."""
    app = Application(settings, core_api=[])
    assert dict(app.bridge.methods) == {}


def test_gated_method_is_not_found(settings):
    """A gated-out method must be METHOD_NOT_FOUND, not a partial stub."""
    app = Application(settings, core_api=["window"])
    # NOTE: NEVER use a real executable path here — even when the gate
    # passes the call through (default app), `open_path` would really launch it
    # via os.startfile. A nonexistent path fails at resolution, not launch.
    res = app.bridge.call(
        "system.openPath", {"path": "C:\\nonexistent-forge-tests\\no-such.exe"}
    )
    assert res["ok"] is False, res
    assert res["error"]["code"] == "METHOD_NOT_FOUND", res["error"]


def test_allowed_group_still_works(settings):
    app = Application(settings, core_api=["storage"])
    ok = app.bridge.call("storage.set", {"key": "k", "value": 1})
    assert ok["ok"] and ok["data"] is True, ok
    got = app.bridge.call("storage.get", {"key": "k"})
    assert got["data"] == 1


# --- validation --------------------------------------------------------------

@pytest.mark.parametrize("bad", [["sytem"], ["system", "bogus"], ["System"], ["nope"]])
def test_unknown_group_rejected_at_construction(settings, bad):
    with pytest.raises(ValueError, match="未知 core_api"):
        Application(settings, core_api=bad)


def test_string_core_api_is_iterated_not_treated_as_one_group(settings):
    """A single string must not silently become 20 one-char groups ."""
    with pytest.raises(ValueError, match="未知 core_api"):
        Application(settings, core_api="system")


# --- business API is unaffected --------------------------------------------

def test_business_api_unaffected_by_capability(settings):
    app = Application(settings, core_api=[])          # ALL core API off

    class Api:
        @api_method("cap.hi")
        def hi(self):
            return "hi"

    app.register_api(Api)
    assert app.bridge.call("cap.hi")["data"] == "hi"