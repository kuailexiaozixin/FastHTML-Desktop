"""0.2.125 — the reference SDUI renderer executes under node (R2 third slice).

The bridge script ships a minimal tree->DOM renderer (forge.sdui_render).
String-presence tests pin the shape; THIS test executes the real script
under node with a minimal DOM stub and asserts the produced structure:
layout mapping, text content, button command dispatch through forge.call,
unknown-type degradation, and mount replacement semantics.

Skips cleanly when node is unavailable (CI without node still gets the
string-presence coverage in test_fasthtml_ui.py).
"""
from __future__ import annotations

import shutil
import subprocess

import pytest

from fasthtml_desktop.ui import BRIDGE_SCRIPT

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="需要 node 运行 JS 渲染器冒烟")


_JS_PRELUDE = r"""
globalThis.window = globalThis;
globalThis.addEventListener = function(){};
class El {
  constructor(tag){
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.style = {};
    this.dataset = {};
    this.textContent = '';
    this._listeners = {};
  }
  appendChild(c){ this.children.push(c); c.parent = this; return c; }
  replaceChildren(c){ this.children = c ? [c] : []; if (c) c.parent = this; }
  addEventListener(t, f){ (this._listeners[t] = this._listeners[t] || []).push(f); }
  setAttribute(k, v){ this[k] = v; }
  click(){ (this._listeners.click || []).forEach(f => f()); }
  get firstElementChild(){ return this.children[0] || null; }
}
globalThis.document = { createElement: (t) => new El(t) };
"""

_JS_DRIVER = r"""
const calls = [];
globalThis.pywebview = { api: { call: async (m, p, rid) => { calls.push([m, p]); return { ok: true, data: {}, requestId: rid }; } } };

function assert(cond, msg){ if (!cond) throw new Error('ASSERT: ' + msg); }
const flush = () => new Promise(r => setTimeout(r, 20));

const tree = {
  type: 'column', props: { gap: 12 },
  children: [
    { type: 'heading', props: { content: 'Hello', level: 3 }, children: [] },
    { type: 'row', props: { gap: 4 }, children: [
      { type: 'button', props: { label: 'Deploy', command: 'app.deploy' }, children: [] },
      { type: 'badge', props: { label: 'beta' }, children: [] },
    ]},
    { type: 'mystery-widget', props: {}, children: [
      { type: 'spacer', props: { size: 24 }, children: [] },
    ]},
  ],
};

const mount = new El('div');
const root = window.forge.sdui_render(tree, mount);
assert(root === mount.firstElementChild, 'returns the mounted root');
assert(root.tagName === 'DIV' && root.style.flexDirection === 'column', 'column flex');
assert(root.style.gap === '12px', 'gap px: ' + root.style.gap);
const [h, row, mystery] = root.children;
assert(h.tagName === 'H3' && h.textContent === 'Hello', 'heading level+content');
assert(row.style.flexDirection === 'row' && row.style.gap === '4px', 'row flex');
const [btn, badge] = row.children;
assert(btn.tagName === 'BUTTON' && btn.textContent === 'Deploy', 'button rendering');
assert(badge.tagName === 'SPAN' && badge.textContent === 'beta', 'badge rendering');
assert(mystery.dataset.sduiType === 'mystery-widget', 'unknown type degrades labelled');
assert(mystery.children[0].style.height === '24px', 'spacer height');

// replacement semantics: a second render replaces, never appends
window.forge.sdui_render({ type: 'text', props: { content: 'only' }, children: [] }, mount);
assert(mount.children.length === 1 && mount.children[0].textContent === 'only', 'replaceChildren semantics');

// button click routes the command through forge.call
btn.click();
flush().then(() => {
  assert(JSON.stringify(calls) === JSON.stringify([['app.deploy', {}]]), 'command dispatched: ' + JSON.stringify(calls));
  console.log('SDUI_SMOKE_OK');
}).catch(e => { console.error(e); process.exit(1); });
"""


@needs_node
def test_reference_renderer_runs_under_node(tmp_path):
    script_file = tmp_path / "smoke.js"
    script_file.write_text(_JS_PRELUDE + BRIDGE_SCRIPT + "\n" + _JS_DRIVER,
                           encoding="utf-8")
    proc = subprocess.run(
        [NODE, str(script_file)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, f"node failed:\nstdout={proc.stdout}\nstderr={proc.stderr}"
    assert "SDUI_SMOKE_OK" in proc.stdout, proc.stdout


@needs_node
def test_sdui_render_requires_a_mount_element(tmp_path):
    script_file = tmp_path / "mount_check.js"
    driver = (
        "globalThis.window = globalThis;\n"
        "globalThis.addEventListener = function(){};\n"
        "globalThis.document = { createElement: () => ({}) };\n"
        + BRIDGE_SCRIPT + "\n"
        "try { window.forge.sdui_render({type:'text',props:{},children:[]}, null);"
        "  console.log('NO_THROW'); }"
        "catch (e) { console.log('CODE:' + e.code); }\n"
    )
    script_file.write_text(driver, encoding="utf-8")
    proc = subprocess.run(
        [NODE, str(script_file)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "CODE:INVALID_PARAMS" in proc.stdout, proc.stdout
    assert "NO_THROW" not in proc.stdout, proc.stdout


@needs_node
def test_sdui_defaults_to_the_reference_renderer(tmp_path):
    """0.2.127: forge.sdui(name, null, fetch, mount) needs no render callback —
    the reference renderer fills mount, and updates re-render through it."""
    driver = _JS_PRELUDE + BRIDGE_SCRIPT + r"""
const mount = new El('div');
const seen_trees = [];
(async () => {
  function assert(cond, msg){ if (!cond) throw new Error('ASSERT: ' + msg); }
  const off = await window.forge.sdui('dash', null,
    async () => ({ type: 'text', props: { content: 'initial' }, children: [] }), mount);
  assert(typeof off === 'function', 'returns an unsubscribe');
  assert(mount.children.length === 1 && mount.children[0].textContent === 'initial',
         'initial fetch rendered via the reference renderer');
  window.__forgeDispatch('sdui.dash', { type: 'text', props: { content: 'updated' }, children: [] });
  assert(mount.children.length === 1 && mount.children[0].textContent === 'updated',
         'update re-rendered through the reference renderer');
  // neither render nor mount -> INVALID_PARAMS by name
  let code = 'NO_THROW';
  try { await window.forge.sdui('dash'); } catch (e) { code = e.code; }
  assert(code === 'INVALID_PARAMS', 'missing render+mount refused: ' + code);
  console.log('SDUI_DEFAULT_OK');
})().catch(e => { console.error(e); process.exit(1); });
"""
    script_file = tmp_path / "default_render.js"
    script_file.write_text(driver, encoding="utf-8")
    proc = subprocess.run(
        [NODE, str(script_file)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, f"node failed:\nstdout={proc.stdout}\nstderr={proc.stderr}"
    assert "SDUI_DEFAULT_OK" in proc.stdout, proc.stdout
