"""Smoke test — a FAST, broad "is the framework alive?" check.

Per fasthtml-desktop skill's smoke discipline: import + health endpoints + CLI
must all respond. Kept minimal and dependency-light so it can run after any
change as the first gate. Complements the deep API/UI/functional suites.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient


def test_smoke_import_public_api():
    import fasthtml_desktop as fhd
    assert fhd.__version__
    for name in ("Application", "Bridge", "create_ui", "run_project", "Settings"):
        assert hasattr(fhd, name), name


def test_smoke_cli_versions():
    import subprocess
    import sys
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(root / "src")}
    r = subprocess.run([sys.executable, "-m", "fasthtml_desktop", "--version"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "FastHTML-Desktop" in r.stdout


def test_smoke_health_endpoints():
    tmp = Path(tempfile.mkdtemp()); os.environ["XDG_DATA_HOME"] = str(tmp)
    p = tmp / "f.toml"
    p.write_text(
        '[project]\nname="Smoke"\nslug="smoke"\nversion="1"\n'
        'identifier="com.x.smoke"\ndeveloper="D"\nformat=6\n'
        'windowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    from fasthtml_desktop.server import build_asgi_app
    from fasthtml_desktop.settings import Settings
    client = TestClient(build_asgi_app(Settings.load(p)))
    assert client.get("/__forge/health").status_code == 200
    assert client.get("/__forge/version").status_code == 200
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/openapi.json").status_code == 200


def test_smoke_basic_rpc_roundtrip():
    from fasthtml_desktop.bridge import Bridge, api_method

    class Api:
        @api_method("smoke.ping")
        def ping(self):
            return "pong"

    b = Bridge()
    b.register_api(Api)
    r = b.call("smoke.ping")
    assert r["ok"] is True and r["data"] == "pong"
