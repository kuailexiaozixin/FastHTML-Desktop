"""UI tests — the HTML/JS a browser actually receives and runs.

Two layers:
  1. SSR DOM: FastHTML renders the scaffolded homepage with the right title,
     input, button onclick bridge call, output target, and the bridge
     reference in head.
  2. Bridge JS behavior: fetch the served self-origin bridge resource and
     EXECUTE it in Node with a simulated pywebview window — verifying call
     success/failure, requestId forwarding, event dispatch/unsubscribe, ready,
     and frozen API. (Older test_bridge_js.py only matched strings; this runs
     the real code.)

0.2.134: the bridge script is self-origin (``/__forge/bridge``) so the
framework's ``script-src 'self'`` CSP stops silently killing it.
"""
from __future__ import annotations

import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient
from fasthtml.common import Button, Div, H1, Input, P

from fasthtml_desktop.ui import BRIDGE_SCRIPT_PATH, create_ui

NODE = shutil.which("node")


# ---------------------------- helpers ----------------------------------------

def _render_page(title="Demo UI"):
    app, rt = create_ui(title)

    @rt("/")
    def index():
        return Div(
            H1("Demo UI"),
            P("Powered by FastHTML-Desktop"),
            Input(id="name", placeholder="Your name"),
            Button("Greet", onclick=(
                "forge.call('user.greet',{name:document.getElementById('name').value})"
                ".then(r=>document.getElementById('out').textContent=r.message)"
                ".catch(e=>document.getElementById('out').textContent=e.code+': '+e.message)"
            )),
            P(id="out"),
        )

    return TestClient(app).get("/")


def _extract_bridge(_page_html: str | None = None) -> str:
    """The bridge resource itself — the page only references it (CSP-safe)."""
    app, rt = create_ui("x")

    @rt("/")
    def index():
        return Div("x")

    return TestClient(app).get(BRIDGE_SCRIPT_PATH).text


# ---------------------------- 1. SSR DOM --------------------------------------

def test_ssr_status_and_content_type():
    r = _render_page()
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


def test_ssr_title_and_components():
    page = _render_page().text
    assert "<title>Demo UI</title>" in page
    assert "<h1>Demo UI</h1>" in page
    assert 'id="name"' in page and 'placeholder="Your name"' in page
    assert 'id="out"' in page
    assert ">Greet</button>" in page


def test_ssr_button_wires_bridge_call():
    page = _render_page().text
    # onclick carries the forge.call with namespace + then/catch chain.
    assert "forge.call(" in page and "user.greet" in page
    assert ".then(" in page and ".catch(" in page
    assert "getElementById('name')" in page
    assert "getElementById('out')" in page


def test_ssr_injects_bridge_script_in_head():
    page = _render_page().text
    assert f'src="{BRIDGE_SCRIPT_PATH}"' in page            # self-origin bridge, CSP-safe
    # Script must be in <head> so forge is defined before body scripts run.
    assert page.find("<script") < page.find("<body")


@pytest.mark.skipif(not NODE, reason="node not available")
def test_bridge_script_syntax_valid():
    bridge = _extract_bridge()
    result = subprocess.run([NODE, "--check", "-"], input=bridge, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


# ---------------------------- 2. Bridge JS behavior ---------------------------

NODE_DRIVER = r"""
import fs from 'fs';
const listeners = {};
const calls = [];
const win = {
  crypto: { randomUUID: () => 'fixed-uuid' },
  addEventListener: (ev, fn) => { (listeners[ev] ||= []).push(fn); },
  removeEventListener: (ev, fn) => { listeners[ev] = (listeners[ev]||[]).filter(f=>f!==fn); },
  pywebview: { api: { call: (method, params, rid) => {
    calls.push({method, params, rid});
    if (method === 'fail') return Promise.resolve({ok:false, error:{code:'METHOD_NOT_FOUND', message:'nope'}, requestId: rid});
    if (method === 'echo') return Promise.resolve({ok:true, data:{method, params, rid}, error:null, requestId: rid});
    return Promise.resolve({ok:true, data:'ok', error:null, requestId: rid});
  }}},
};
globalThis.window = win;
eval(fs.readFileSync(process.argv[2], 'utf8'));
const out = [];
const ok = (name, cond) => out.push(`${cond ? 'PASS' : 'FAIL'} ${name}`);
const data = await window.forge.call('echo', {x: 1});
ok('success resolves data', data.method === 'echo' && data.params.x === 1);
ok('requestId forwarded', calls[0].rid === 'fixed-uuid' && data.rid === 'fixed-uuid');
try { await window.forge.call('fail'); ok('failure rejects', false); }
catch (e) { ok('failure rejects', e.name === 'PpxError'); ok('error code preserved', e.code === 'METHOD_NOT_FOUND'); ok('error requestId', e.requestId === 'fixed-uuid'); }
let got = [];
const off = window.forge.on('progress', d => got.push(d));
window.__forgeDispatch('progress', {pct: 50});
ok('event delivered', got.length === 1 && got[0].pct === 50);
off();
window.__forgeDispatch('progress', {pct: 90});
ok('unsubscribe works', got.length === 1);
await window.forge.ready();
ok('ready immediate', true);
ok('frozen API', Object.isFrozen(window.forge));
ok('API surface', ['call','on','ready','PpxError'].every(k => k in window.forge));
console.log(out.join('\n'));
if (out.some(l => l.startsWith('FAIL'))) process.exit(1);
"""


@pytest.mark.skipif(not NODE, reason="node not available")
def test_bridge_js_real_behavior(tmp_path):
    bridge = _extract_bridge()
    (tmp_path / "bridge.js").write_text(bridge, encoding="utf-8")
    driver = tmp_path / "drive.mjs"
    driver.write_text(NODE_DRIVER, encoding="utf-8")
    result = subprocess.run(
        [NODE, str(driver), str(tmp_path / "bridge.js")],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, f"bridge behavior failed:\n{result.stdout}\n{result.stderr}"
    lines = result.stdout.strip().splitlines()
    assert len(lines) == 10, lines
    assert all(line.startswith("PASS") for line in lines), lines


# ---------------------------- 3. Scaffolded app UI (end-to-end) ---------------

def test_scaffolded_homepage_renders_correctly(tmp_path):
    """Load the ACTUAL app.py produced by `forge new` and render its homepage."""
    import importlib.util
    from fasthtml_desktop.commands.new import run as new_project

    project = new_project("Widget App", str(tmp_path))
    spec = importlib.util.spec_from_file_location("gen_ui_app", project / "src" / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    r = TestClient(module.app).get("/")
    assert r.status_code == 200
    page = r.text
    assert "<title>Widget App</title>" in page
    assert "<h1>Widget App</h1>" in page
    assert "Powered by FastHTML-Desktop" in page
    assert 'id="name"' in page and 'id="out"' in page
    assert "forge.call(" in page and "user.greet" in page
    assert f'src="{BRIDGE_SCRIPT_PATH}"' in page            # CSP-safe self-origin bridge


# ---------------------------- 4. SDUI protocol (UI data contract) -------------

def test_sdui_primitives_serialize_to_renderer_shape():
    """SDUI nodes must emit the {type, props, children?} shape browser renderer expects."""
    from fasthtml_desktop.sdui import Button, Heading, Stack, node

    btn = Button(label="Deploy", variant="primary", command="deploy").to_node()
    assert btn == {"type": "button", "props": {"label": "Deploy", "variant": "primary", "command": "deploy"}}
    h = Heading(content="Hi", level=2).to_node()
    assert h["type"] == "heading" and h["props"]["content"] == "Hi" and h["props"]["level"] == 2
    tree = node("stack", [node("heading", text="Hello", level=2)])
    assert tree["type"] == "stack" and tree["children"][0]["props"]["text"] == "Hello"


def test_sdui_provider_registry_contract():
    """Providers are async callables returning (ui_tree, initial_state)."""
    import asyncio
    from fasthtml_desktop.sdui import get_sdui_provider, list_sdui_providers, register_sdui_provider

    async def provider():
        return {"type": "stack"}, {"count": 1}

    register_sdui_provider("ui.test.page", provider)
    assert "ui.test.page" in list_sdui_providers()
    assert get_sdui_provider("ui.test.page") is provider
    tree, state = asyncio.run(get_sdui_provider("ui.test.page")())
    assert tree == {"type": "stack"} and state == {"count": 1}


@pytest.mark.skipif(not NODE, reason="node not available")
def test_python_emit_to_js_subscriber_end_to_end(tmp_path):
    """Python Bridge.emit() JS must reach a JS-side forge.on() subscriber."""
    from fasthtml_desktop.bridge import Bridge

    bridge = _extract_bridge()
    (tmp_path / "bridge.js").write_text(bridge, encoding="utf-8")

    # Real Python-side emit -> capture the injected JS.
    py_bridge = Bridge()

    class Window:
        def __init__(self):
            self.scripts = []

        def evaluate_js(self, code):
            self.scripts.append(code)

    window = Window()
    py_bridge.set_window(window)
    py_bridge.emit("progress", {"pct": 42})
    assert len(window.scripts) == 1

    # Feed that JS into the browser-side bridge with an active subscriber.
    driver = tmp_path / "e2e.mjs"
    driver.write_text(
        r"""
import fs from 'fs';
globalThis.window = { crypto:{randomUUID:()=>'id'}, addEventListener(){}, removeEventListener(){} };
eval(fs.readFileSync(process.argv[2], 'utf8'));
let received = null;
const off = window.forge.on('progress', d => { received = d; });
eval(process.argv[3]);
console.log(received && received.pct === 42 ? 'PASS' : 'FAIL:' + JSON.stringify(received));
off();
""",
        encoding="utf-8",
    )
    result = subprocess.run(
        [NODE, str(driver), str(tmp_path / "bridge.js"), window.scripts[0]],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0 and result.stdout.strip() == "PASS", (
        f"{result.stdout}\n{result.stderr}"
    )


def test_fasthtml_default_hdrs_cdn_dependencies():
    """Pin the external CDN scripts FastHTML injects (offline caveat in UI report)."""
    page = _render_page().text
    cdns = re.findall(r'src="(https?://[^"]+)"', page)
    assert len(cdns) == 4, cdns
    assert any("htmx" in u for u in cdns)
    assert any("fasthtml" in u for u in cdns)
    assert any("surreal" in u for u in cdns)
    assert any("css-scope" in u for u in cdns)
