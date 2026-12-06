"""InstanceLock + roles + runtime_bridge contracts (vendored from PPX / wesktop)."""

import pytest

from fasthtml_desktop.instance import InstanceAlreadyRunning, InstanceLock
from fasthtml_desktop.mcp.roles import ROLES, DEFAULT_ROLE, role


# --- InstanceLock (PPX) -----------------------------------------------------

def test_lock_acquire_release(tmp_path):
    lock = InstanceLock(tmp_path / ".lock")
    lock.acquire()
    assert lock._stream is not None
    lock.release()
    assert lock._stream is None


def test_second_lock_same_process_rejected(tmp_path):
    lock = InstanceLock(tmp_path / ".lock")
    lock.acquire()
    with pytest.raises(InstanceAlreadyRunning):
        lock.acquire()
    lock.release()


def test_lock_context_manager(tmp_path):
    with InstanceLock(tmp_path / ".lock") as lock:
        assert lock._stream is not None
    assert lock._stream is None


def test_lock_writes_pid(tmp_path):
    import os
    lock = InstanceLock(tmp_path / ".lock")
    lock.acquire()
    lock.release()  # Windows msvcrt keeps the file locked while held.
    content = (tmp_path / ".lock").read_text(encoding="ascii")
    assert content.strip() == str(os.getpid())


# --- Roles (wesktop) --------------------------------------------------------

def test_default_role_is_least_privilege():
    assert DEFAULT_ROLE == "auditor"
    assert role(None).name == "auditor"
    assert role("unknown-role").name == "auditor"


def test_roles_are_defined():
    assert set(ROLES) == {"implementor", "auditor", "reviewer", "deployer"}


def test_auditor_cannot_write():
    assert not role("auditor").allows("write_file")
    assert role("auditor").allows("read_file")


def test_deployer_allows_everything():
    assert role("deployer").allows("anything.at.all")


def test_implementor_can_write_but_not_deploy():
    assert role("implementor").allows("write_file")
    assert not role("implementor").allows("create_prod_pr")


# --- runtime_bridge (wesktop) ----------------------------------------------

def test_fetch_build_id_parses_json(monkeypatch):
    import io
    import json
    import fasthtml_desktop.desktop.runtime_bridge as rb

    class Resp:
        status = 200
        def read(self):
            return json.dumps({"build_id": "abc123"}).encode()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(rb.urllib.request, "urlopen", lambda *a, **k: Resp())
    assert rb.fetch_build_id("http://x/__forge/version") == "abc123"


def test_fetch_build_id_returns_none_on_failure(monkeypatch):
    import fasthtml_desktop.desktop.runtime_bridge as rb
    def boom(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr(rb.urllib.request, "urlopen", boom)
    assert rb.fetch_build_id("http://x") is None
