"""Second-audit untested paths: icon SUCCESS generation, injected bridge JS
syntax validity (node --check), and installer verify on real file headers.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from fasthtml.common import Div
from PIL import Image

from fasthtml_desktop.commands.icon import generate_icons
from fasthtml_desktop.pkg.installer import verify_installer
from fasthtml_desktop.ui import create_ui


def test_icon_success_generates_three_files(tmp_path):
    src = tmp_path / "src.png"
    Image.new("RGBA", (512, 512), (10, 20, 30, 255)).save(src)
    out = tmp_path / "assets"
    made = generate_icons(src, out)
    assert sorted(p.name for p in made) == ["logo.icns", "logo.ico", "logo.png"]
    assert all(p.stat().st_size > 0 for p in made)
    # generated PNG is a valid 1024x1024 image
    with Image.open(out / "logo.png") as im:
        assert im.size == (1024, 1024)


def test_injected_bridge_js_is_syntactically_valid(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not on PATH")
    app, rt = create_ui("x")

    @rt("/")
    def index():
        return Div("x")

    page = TestClient(app).get("/").text
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", page, re.S)
    import html as htmlmod
    bridge = next((s for s in scripts if "__forgeDispatch" in s), "")
    assert bridge, "bridge script not injected"
    js_file = tmp_path / "bridge.js"
    js_file.write_text(htmlmod.unescape(bridge), encoding="utf-8")
    result = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_installer_verify_linux_deb_header(tmp_path):
    f = tmp_path / "app.deb"
    f.write_bytes(b"!<arch>\n" + b"x" * 2000)
    assert verify_installer(f, "Linux") == []


def test_installer_verify_too_small(tmp_path):
    f = tmp_path / "app.exe"
    f.write_bytes(b"MZ")
    errors = verify_installer(f, "Windows")
    assert any("异常小" in e for e in errors)
