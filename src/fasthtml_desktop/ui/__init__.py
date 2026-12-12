# [composed from fasthtml-desktop skill: integration-patterns.md + pywebview-shell.md]
"""Optional FastHTML UI helpers and the canonical main.py shell.

FastHTML is server-rendered (no static HTML on disk), so the native window
loads the local ASGI URL. These helpers are thin; they wrap fasthtml.common.
"""

from __future__ import annotations

from typing import Any


BRIDGE_SCRIPT = r"""
(function(){
  const listeners = new Map();
  const DEFAULT_TIMEOUT_MS = 30000;
  class PpxError extends Error {
    constructor(error, requestId){
      super((error && error.message) || 'Forge API 调用失败');
      this.name = 'PpxError';
      this.code = (error && error.code) || 'UNKNOWN';
      this.requestId = requestId;
    }
  }
  function target(){
    if (typeof window === 'undefined') throw new PpxError({code:'BRIDGE_UNAVAILABLE'});
    return window;
  }
  function withTimeout(promise, ms, msg, requestId){
    if (!Number.isFinite(ms) || ms <= 0) return promise;
    let timer;
    const t = new Promise((_, rej)=>{ timer = setTimeout(()=>rej(new PpxError({code:'TIMEOUT', message:msg}, requestId)), ms); });
    return Promise.race([promise, t]).finally(()=>clearTimeout(timer));
  }
  function requestId(t){
    if (t.crypto && t.crypto.randomUUID) return t.crypto.randomUUID();
    return Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);
  }
  function ready(options){
    const t = target();
    if (t.pywebview && t.pywebview.api && t.pywebview.api.call) return Promise.resolve();
    const ms = (options && options.timeoutMs) || DEFAULT_TIMEOUT_MS;
    let listener;
    const pending = new Promise((resolve)=>{ listener = resolve; t.addEventListener('pywebviewready', listener, {once:true}); });
    return withTimeout(pending, ms, '等待 Bridge 就绪超时').finally(()=>t.removeEventListener && t.removeEventListener('pywebviewready', listener)).then(()=>{
      if (!t.pywebview || !t.pywebview.api || !t.pywebview.api.call) throw new PpxError({code:'BRIDGE_UNAVAILABLE'});
    });
  }
  async function call(method, params, options){
    const t = target(); const opts = options || {};
    const ms = opts.timeoutMs || DEFAULT_TIMEOUT_MS;
    const rid = requestId(t); const started = Date.now();
    try { await ready({timeoutMs: ms}); } catch(e){ if (e instanceof PpxError && !e.requestId) e.requestId = rid; throw e; }
    const remaining = Number.isFinite(ms) && ms > 0 ? ms - (Date.now()-started) : ms;
    const result = await withTimeout(Promise.resolve(t.pywebview.api.call(method, params || null, rid)), remaining, 'Forge API 调用超时', rid);
    if (!result || !result.ok) throw new PpxError((result && result.error) || {}, (result && result.requestId) || rid);
    return result.data;
  }
  function on(event, listener){
    const cbs = listeners.get(event) || new Set(); cbs.add(listener); listeners.set(event, cbs);
    return ()=>{ const d = cbs.delete(listener); if (!cbs.size && listeners.get(event) === cbs) listeners.delete(event); return d; };
  }
  window.__forgeDispatch = function(event, data){
    for (const l of [...(listeners.get(event) || [])]) { try { Promise.resolve(l(data)).catch(e=>console.error('Forge 事件处理失败', event, e)); } catch(e){ console.error('Forge 事件处理失败', event, e); } }
  };
  // 0.2.123: the reactive-SDUI consumption contract (R2's JS face).
  // forge.sdui(name, render, fetch?, mount?) subscribes to `sdui.<name>` BEFORE
  // the initial fetch resolves, so no update is lost; if an update beats
  // the fetch, the fetched (older) tree is dropped rather than rendered
  // over the fresh one. Returns the unsubscribe function.
  // 0.2.127: render may be omitted when mount is given — the reference
  // renderer (sdui_render) is used. A custom renderer remains a plain
  // function argument: replaceable by design, not by accident.
  async function sdui(name, render, fetch, mount){
    if (typeof name !== 'string' || !name) throw new PpxError({code:'INVALID_PARAMS', message:'forge.sdui 需要非空 name'});
    if (render == null && mount) render = (tree)=>{ sdui_render(tree, mount); };
    if (typeof render !== 'function') throw new PpxError({code:'INVALID_PARAMS', message:'forge.sdui 需要 render 回调函数或 mount 元素'});
    let seen = false;
    const off = on('sdui.' + name, (tree)=>{ seen = true; try { render(tree); } catch(e){ console.error('Forge sdui 渲染失败', name, e); } });
    if (fetch) {
      try { const initial = await fetch(); if (!seen) render(initial); }
      catch(e){ console.error('Forge sdui 初屏获取失败', name, e); }
    }
    return off;
  }
  // 0.2.125: the reference SDUI renderer (R2's JS face, completed).
  // forge.sdui_render(tree, mount) builds DOM from a dumped tree into `mount`
  // (replacing its children) and returns the root element. Covers the common
  // primitives; an unknown type degrades to a labelled div (data-sdui-type)
  // instead of throwing, so a newer server tree still renders something
  // inspectable. Buttons fire their `command` prop through forge.call.
  function _sduiEl(tag){ return document.createElement(tag); }
  function _sduiPx(v){ return (v == null) ? '' : (typeof v === 'number' ? v + 'px' : String(v)); }
  function _sduiRenderNode(n){
    if (!n || typeof n !== 'object'){
      const d = _sduiEl('div'); d.textContent = (n == null ? '' : String(n)); return d;
    }
    const p = n.props || {};
    let el;
    switch (n.type){
      case 'column': case 'row': {
        el = _sduiEl('div');
        el.style.display = 'flex';
        el.style.flexDirection = (n.type === 'column') ? 'column' : 'row';
        if (p.gap != null) el.style.gap = _sduiPx(p.gap);
        if (p.align) el.style.alignItems = String(p.align);
        if (p.justify) el.style.justifyContent = String(p.justify);
        if (p.wrap) el.style.flexWrap = 'wrap';
        break; }
      case 'grid': {
        el = _sduiEl('div');
        el.style.display = 'grid';
        if (p.gap != null) el.style.gap = _sduiPx(p.gap);
        if (p.columns != null) el.style.gridTemplateColumns = (typeof p.columns === 'number') ? ('repeat(' + p.columns + ', 1fr)') : String(p.columns);
        break; }
      case 'text': {
        el = _sduiEl('div');
        el.textContent = (p.content != null ? String(p.content) : '');
        break; }
      case 'heading': {
        const lvl = Math.min(6, Math.max(1, parseInt(p.level, 10) || 2));
        el = _sduiEl('h' + lvl);
        el.textContent = (p.content != null ? String(p.content) : '');
        break; }
      case 'badge': {
        el = _sduiEl('span');
        el.textContent = (p.label != null ? String(p.label) : '');
        break; }
      case 'button': {
        el = _sduiEl('button');
        el.textContent = (p.label != null ? String(p.label) : '');
        if (p.command) el.addEventListener('click', ()=>{ call(p.command, p.args || {}).catch(e=>console.error('Forge sdui 命令失败', p.command, e)); });
        break; }
      case 'input': {
        el = _sduiEl('input');
        if (p.placeholder) el.placeholder = String(p.placeholder);
        if (p.value != null) el.value = String(p.value);
        if (p.label) el.setAttribute && el.setAttribute('aria-label', String(p.label));
        break; }
      case 'card': {
        el = _sduiEl('div');
        el.style.border = '1px solid #ddd'; el.style.borderRadius = '8px';
        if (p.padding != null) el.style.padding = _sduiPx(p.padding);
        if (p.elevated) el.style.boxShadow = '0 2px 8px rgba(0,0,0,0.15)';
        if (p.title){ const t = _sduiEl('div'); t.textContent = String(p.title); t.style.fontWeight = '600'; el.appendChild(t); }
        if (p.subtitle){ const st = _sduiEl('div'); st.textContent = String(p.subtitle); el.appendChild(st); }
        break; }
      case 'divider': { el = _sduiEl('hr'); break; }
      case 'spacer': {
        el = _sduiEl('div');
        if (p.size != null) el.style.height = _sduiPx(p.size);
        break; }
      default: {
        el = _sduiEl('div');
        if (el.dataset) el.dataset.sduiType = String(n.type);
        break; }
    }
    for (const c of (n.children || [])) el.appendChild(_sduiRenderNode(c));
    return el;
  }
  function sdui_render(tree, mount){
    if (!mount || typeof mount.appendChild !== 'function')
      throw new PpxError({code:'INVALID_PARAMS', message:'sdui_render 需要 mount 元素'});
    const root = _sduiRenderNode(tree);
    if (mount.replaceChildren) mount.replaceChildren(root); else { mount.innerHTML = ''; mount.appendChild(root); }
    return root;
  }
  window.forge = Object.freeze({call, on, ready, sdui, sdui_render, PpxError});
})();
"""


def create_ui(title: str = "FastHTML-Desktop", *, headers: tuple[Any, ...] = ()) -> tuple[Any, Any]:
    """Create a FastHTML app + router with the pywebview bridge bootstrap script.

    Usage::

        app, rt = create_ui("My App")

        @rt("/")
        def index():
            return Div(H1("Hello"))
    """
    from fasthtml.common import Script, fast_app

    # Verbatim logic from PPX ppx-js/src/index.js (AGPL), injected inline so
    # no JS build step is needed. Names Ppx->Forge, __ppxDispatch->__forgeDispatch.
    bridge_script = Script(BRIDGE_SCRIPT)
    return fast_app(title=title, hdrs=(bridge_script, *headers))


def find_free_port(start: int = 5001, end: int = 6000) -> int:
    """Pick a free localhost port (from fasthtml-desktop integration notes)."""
    import socket

    for port in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("未找到可用端口")
