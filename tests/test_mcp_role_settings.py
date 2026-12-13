"""0.2.143 — the MCP role is declarable in forge.toml ([mcp] role).

Before this, ``Application.mcp_server(role=...)`` accepted a role ONLY as a
runtime argument; an app that wanted a fixed role had to thread it through
every call site, and nothing validated it until the server was built. The
framework's own config discipline (0.2.31: unknown keys are refused by name)
demands the same for a declarative surface: ``[mcp] role = "auditor"`` loads,
and a typo'd role fails AT LOAD TIME listing the available roles — never a
silent fallback to a bootstrap the user did not ask for.

Pinned:
  * ``[mcp] role`` loads (absent = None: the historical runtime-only path);
  * an unknown role raises SettingsError naming the offender AND the available
    roles (0.2.31 discipline applied to a new table);
  * ``Application.mcp_server()`` defaults to the settings role.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.mcp.roles import ROLES
from fasthtml_desktop.settings import Settings, SettingsError

_BASE = """[project]
name = "McpCfg"
slug = "mcpcfg"
version = "1.0.0"
identifier = "com.x.mcpcfg"
developer = "D"
format = 6
[compatibility]
pythonApi = "1"
javascriptApi = "1"
dataSchema = "1"
"""


def _load(tmp_path, extra: str) -> Settings:
    p = tmp_path / "forge.toml"
    p.write_text(_BASE + extra, encoding="utf-8")
    return Settings.load(p)


def test_mcp_role_loads_from_settings(tmp_path):
    s = _load(tmp_path, '[mcp]\nrole = "auditor"\n')
    assert s.mcp.role == "auditor", s.mcp


def test_absent_mcp_table_keeps_the_runtime_only_path(tmp_path):
    s = _load(tmp_path, "")
    assert s.mcp.role is None, s.mcp


def test_unknown_mcp_role_is_refused_by_name(tmp_path):
    with pytest.raises(SettingsError) as exc:
        _load(tmp_path, '[mcp]\nrole = "audittor"\n')
    msg = str(exc.value)
    assert "audittor" in msg, msg
    assert "未知" in msg or "role" in msg, msg
    # and the available roles are listed, so the typo is diagnosable
    for name in ("implementor", "auditor", "reviewer", "deployer"):
        assert name in msg, (name, msg)


@pytest.mark.parametrize("bad", ["", "   ", 42])
def test_bad_mcp_role_shapes_are_refused(tmp_path, bad):
    with pytest.raises(SettingsError):
        _load(tmp_path, f'[mcp]\nrole = {bad!r}\n')


def test_mcp_unknown_key_is_refused(tmp_path):
    with pytest.raises(SettingsError, match="未知配置项"):
        _load(tmp_path, "[mcp]\nroel = \"auditor\"\n")


def test_application_mcp_server_defaults_to_the_settings_role(tmp_path, monkeypatch):
    import fasthtml_desktop.mcp.server as mcp_mod

    recorded = {}

    def _fake_build(settings, methods, *, role=None, plugins=None):
        recorded["role"] = role
        return object()

    monkeypatch.setattr(mcp_mod, "build_mcp_server", _fake_build)
    s = _load(tmp_path, '[mcp]\nrole = "reviewer"\n')
    app = Application(s)
    app.mcp_server()
    assert recorded["role"] == "reviewer", recorded
