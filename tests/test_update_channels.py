"""0.2.82 — update channels (Tauri updater parity).

`[applicationUpdate] channel` selects which release stream check() queries:
the release_url may carry a {channel} placeholder substituted at check time.
Empty/"stable" keeps the pre-0.2.82 behaviour byte-for-byte. A non-stable
channel WITHOUT the placeholder is a hard error — silently querying the
stable endpoint while believing you are on beta is the worst failure mode.

Each test is a mutation check: revert the 0.2.82 change and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.settings import Settings, SettingsError
from fasthtml_desktop.update.application_update import ApplicationUpdater


@pytest.fixture
def _httpx_recorder(monkeypatch):
    """Replace httpx.get with a recorder returning a canned newer release."""
    import fasthtml_desktop.update.application_update as upd

    calls: list[str] = []

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"tag_name": "v99.0.0", "html_url": "https://example.test/r",
                    "assets": [], "body": "notes"}

    def _fake_get(url, **kw):
        calls.append(url)
        return _Resp()

    monkeypatch.setattr(upd.httpx, "get", _fake_get)
    return calls


def _settings(tmp_path, monkeypatch, *, release_url: str, channel_line: str = ""):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="UP"\nslug="upt"\nversion="1.0.0"\n'
        'identifier="com.x.upt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        f'[applicationUpdate]\nreleaseUrl = "{release_url}"\n{channel_line}',
        encoding="utf-8",
    )
    return Settings.load(p)


# --- settings parse ------------------------------------------------------------------

def test_channel_parsed(tmp_path, monkeypatch):
    s = _settings(tmp_path, monkeypatch,
                  release_url="https://example.test/{channel}/latest.json",
                  channel_line='channel = "beta"\n')
    assert s.application_update.channel == "beta"


def test_channel_defaults_to_empty(tmp_path, monkeypatch):
    s = _settings(tmp_path, monkeypatch, release_url="https://example.test/r.json")
    assert s.application_update.channel == ""


@pytest.mark.parametrize("bad", ["be ta", "../evil", "beta/v2", "beta?x=1"])
def test_bad_channel_characters_are_refused(tmp_path, monkeypatch, bad):
    with pytest.raises(SettingsError, match="channel"):
        _settings(tmp_path, monkeypatch,
                  release_url="https://example.test/r.json",
                  channel_line=f'channel = "{bad}"\n')


def test_channel_must_be_a_string(tmp_path, monkeypatch):
    with pytest.raises(SettingsError, match="channel"):
        _settings(tmp_path, monkeypatch,
                  release_url="https://example.test/r.json",
                  channel_line='channel = 42\n')


def test_channel_in_known_registry():
    import fasthtml_desktop.settings as st
    assert "channel" in st._KNOWN_TABLES["applicationUpdate"]


# --- URL resolution --------------------------------------------------------------------

def test_stable_channel_uses_the_url_verbatim(tmp_path, monkeypatch, _httpx_recorder):
    s = _settings(tmp_path, monkeypatch,
                  release_url="https://example.test/releases/latest.json")
    result = ApplicationUpdater(s).check()
    assert result["code"] == 0, result
    assert _httpx_recorder == ["https://example.test/releases/latest.json"]
    assert result["channel"] == "stable"


def test_explicit_stable_channel_substitutes_too(tmp_path, monkeypatch, _httpx_recorder):
    """A {channel} placeholder substitutes for stable as well (templating consistency)."""
    s = _settings(tmp_path, monkeypatch,
                  release_url="https://example.test/{channel}/latest.json",
                  channel_line='channel = "stable"\n')
    result = ApplicationUpdater(s).check()
    assert result["code"] == 0, result
    assert _httpx_recorder == ["https://example.test/stable/latest.json"]
    assert result["channel"] == "stable"


def test_unset_channel_substitutes_stable_into_a_templated_url(tmp_path, monkeypatch, _httpx_recorder):
    """No channel configured + templated URL → the effective channel is stable."""
    s = _settings(tmp_path, monkeypatch,
                  release_url="https://example.test/{channel}/latest.json")
    result = ApplicationUpdater(s).check()
    assert result["code"] == 0, result
    assert _httpx_recorder == ["https://example.test/stable/latest.json"]
    assert result["channel"] == "stable"


def test_beta_channel_substitutes_the_placeholder(tmp_path, monkeypatch, _httpx_recorder):
    s = _settings(tmp_path, monkeypatch,
                  release_url="https://example.test/{channel}/latest.json",
                  channel_line='channel = "beta"\n')
    result = ApplicationUpdater(s).check()
    assert result["code"] == 0, result
    assert _httpx_recorder == ["https://example.test/beta/latest.json"]
    assert result["channel"] == "beta"


def test_nonstable_without_placeholder_is_a_hard_error(tmp_path, monkeypatch, _httpx_recorder):
    """Querying stable while believing beta is the worst silent failure."""
    s = _settings(tmp_path, monkeypatch,
                  release_url="https://example.test/releases/latest.json",
                  channel_line='channel = "beta"\n')
    result = ApplicationUpdater(s).check()
    assert result["code"] == -1, result
    assert "{channel}" in result["msg"], result
    assert _httpx_recorder == [], "no request may be made without the placeholder"


def test_nonstable_without_placeholder_is_not_retryable(tmp_path, monkeypatch, _httpx_recorder):
    s = _settings(tmp_path, monkeypatch,
                  release_url="https://example.test/releases/latest.json",
                  channel_line='channel = "nightly"\n')
    release = ApplicationUpdater(s)._get_release()
    assert release["status"] is False and release["retryable"] is False, release
    assert _httpx_recorder == []


def test_substituted_url_still_validates_scheme(tmp_path, monkeypatch, _httpx_recorder):
    """The scheme whitelist applies AFTER substitution."""
    s = _settings(tmp_path, monkeypatch,
                  release_url="ftp://example.test/{channel}/latest.json",
                  channel_line='channel = "beta"\n')
    result = ApplicationUpdater(s).check()
    assert result["code"] == -1 and "http/https" in result["msg"], result
    assert _httpx_recorder == []


def test_check_reports_the_effective_channel(tmp_path, monkeypatch, _httpx_recorder):
    s = _settings(tmp_path, monkeypatch,
                  release_url="https://example.test/{channel}/latest.json",
                  channel_line='channel = "beta"\n')
    assert ApplicationUpdater(s).check()["channel"] == "beta"
    s2 = _settings(tmp_path, monkeypatch,
                   release_url="https://example.test/releases/latest.json")
    assert ApplicationUpdater(s2).check()["channel"] == "stable"