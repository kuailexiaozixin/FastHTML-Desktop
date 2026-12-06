"""Public API surface contract — newly vendored capabilities must be reachable."""

import fasthtml_desktop as fhd


def test_window_chrome_exported():
    c = fhd.WindowChrome(frameless=True)
    assert c.frameless is True


def test_entries_exported():
    # create_entry / remove_entry are the wesktop desktop-entry capability.
    from fasthtml_desktop.desktop.entries import create_entry, remove_entry, entry_exists
    assert callable(create_entry) and callable(remove_entry) and callable(entry_exists)


def test_mcp_tools_reachable():
    from fasthtml_desktop.mcp_tools import filesystem, git, ask_user
    assert callable(filesystem.read_file) and callable(git.git_status) and callable(ask_user.ask_user)


def test_run_project_passes_chrome_and_icon(monkeypatch):
    import fasthtml_desktop.runtime as rt

    captured = {}

    class FakeApp:
        def register_api(self, api):
            return self

        def run(self, *, dev=False, chrome=None, icon=None):
            captured.update(dev=dev, chrome=chrome, icon=icon)

    monkeypatch.setattr(rt, "create_application", lambda *a, **k: FakeApp())
    monkeypatch.setattr(rt.Settings, "load", classmethod(lambda cls, *a, **k: object()))
    chrome = fhd.WindowChrome(frameless=True)
    # call the real signature with the new kwargs (proves they are accepted)
    rt.run_project(config="forge.toml", dev=True, chrome=chrome, icon="app.ico")
    assert captured["chrome"] is chrome
    assert captured["icon"] == "app.ico"
