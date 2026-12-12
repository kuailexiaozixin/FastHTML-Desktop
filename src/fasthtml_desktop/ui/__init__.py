# [composed from fasthtml-desktop skill: integration-patterns.md + pywebview-shell.md]
"""Optional FastHTML UI helpers and the canonical main.py shell.

FastHTML is server-rendered (no static HTML on disk), so the native window
loads the local ASGI URL. These helpers are thin; they wrap fasthtml.common.
"""

from __future__ import annotations

from typing import Any


BRIDGE_SCRIPT_PATH = "/__forge/bridge"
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
    // 0.2.141: the Python bridge emits bridge.ready once it is assembled.
    // A signal that arrived before this call is remembered (above); one that
    // arrives while we wait resolves immediately and unsubscribes below.
    if (t.__forgeBridgeReady) return Promise.resolve();
    if (t.pywebview && t.pywebview.api && t.pywebview.api.call) return Promise.resolve();
    const ms = (options && options.timeoutMs) || DEFAULT_TIMEOUT_MS;
    let listener, offBridge;
    const pending = new Promise((resolve)=>{
      listener = resolve;
      t.addEventListener('pywebviewready', listener, {once:true});
      offBridge = on('bridge.ready', ()=>resolve());
    });
    return withTimeout(pending, ms, '等待 Bridge 就绪超时').finally(()=>{
      t.removeEventListener && t.removeEventListener('pywebviewready', listener);
      if (offBridge) offBridge();
    }).then(()=>{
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
    // 0.2.141: remember the Python bridge's readiness even if no listener was
    // attached yet, so a later forge.ready() resolves immediately.
    if (event === 'bridge.ready') { try { target().__forgeBridgeReady = true; } catch(e){} }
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
      // 0.2.128: coverage extension — the remaining display/input primitives.
      // Each case mirrors its primitive's prop contract exactly; where the
      // primitive carries no command (tabs), click behavior is deliberately
      // absent (selection arrives via the server's next tree).
      case 'tabs': {
        el = _sduiEl('div'); el.setAttribute && el.setAttribute('role', 'tablist');
        el.style.display = 'flex'; el.style.gap = '4px';
        for (const item of (p.items || [])){
          const b = _sduiEl('button');
          b.textContent = String(item.label != null ? item.label : item.value);
          const isActive = (p.active != null && String(item.value) === String(p.active));
          b.setAttribute && b.setAttribute('aria-selected', isActive ? 'true' : 'false');
          if (isActive) b.style.fontWeight = '700';
          el.appendChild(b);
        }
        break; }
      case 'breadcrumb': {
        el = _sduiEl('nav');
        (p.items || []).forEach((item, i) => {
          if (i > 0) { const sep = _sduiEl('span'); sep.textContent = ' / '; el.appendChild(sep); }
          const a = _sduiEl('a');
          a.textContent = String(item.label != null ? item.label : '');
          if (item.href) a.href = String(item.href);
          el.appendChild(a);
        });
        break; }
      case 'select': {
        el = _sduiEl('label');
        if (p.label){ const sp = _sduiEl('span'); sp.textContent = String(p.label); el.appendChild(sp); }
        const sel = _sduiEl('select');
        if (p.name) sel.name = String(p.name);
        if (p.placeholder){ const o = _sduiEl('option'); o.textContent = String(p.placeholder); o.value = ''; o.disabled = true; sel.appendChild(o); }
        for (const opt of (p.options || [])){
          const o = _sduiEl('option');
          if (opt && typeof opt === 'object'){ o.textContent = String(opt.label != null ? opt.label : opt.value); o.value = String(opt.value); }
          else { o.textContent = String(opt); o.value = String(opt); }
          sel.appendChild(o);
        }
        el.appendChild(sel);
        break; }
      case 'checkbox': case 'switch': {
        el = _sduiEl('label');
        const box = _sduiEl('input');
        box.type = 'checkbox';
        if (n.type === 'switch' && box.setAttribute) box.setAttribute('role', 'switch');
        if (p.name) box.name = String(p.name);
        box.checked = !!p.checked;
        el.appendChild(box);
        const sp = _sduiEl('span'); sp.textContent = (p.label != null ? String(p.label) : ''); el.appendChild(sp);
        break; }
      case 'radio': {
        el = _sduiEl('div');
        if (p.label){ const sp = _sduiEl('span'); sp.textContent = String(p.label); el.appendChild(sp); }
        for (const opt of (p.options || [])){
          const lab = _sduiEl('label');
          const r = _sduiEl('input'); r.type = 'radio';
          if (p.name) r.name = String(p.name);
          if (opt && typeof opt === 'object'){ r.value = String(opt.value); lab.textContent = String(opt.label != null ? opt.label : opt.value); }
          else { r.value = String(opt); lab.textContent = String(opt); }
          lab.appendChild(r);
          el.appendChild(lab);
        }
        break; }
      case 'slider': {
        el = _sduiEl('label');
        if (p.label){ const sp = _sduiEl('span'); sp.textContent = String(p.label); el.appendChild(sp); }
        const rng = _sduiEl('input'); rng.type = 'range';
        if (p.name) rng.name = String(p.name);
        if (p.min != null) rng.min = String(p.min);
        if (p.max != null) rng.max = String(p.max);
        if (p.step != null) rng.step = String(p.step);
        if (p.value != null) rng.value = String(p.value);
        el.appendChild(rng);
        break; }
      case 'progress-bar': {
        el = _sduiEl('div');
        const bar = _sduiEl('progress');
        bar.max = 100; bar.value = (p.value != null ? Number(p.value) : 0);
        el.appendChild(bar);
        if (p.label){ const sp = _sduiEl('span'); sp.textContent = String(p.label); el.appendChild(sp); }
        break; }
      case 'status': {
        el = _sduiEl('span');
        if (p.variant) el.dataset && (el.dataset.variant = String(p.variant));
        el.textContent = (p.label != null ? String(p.label) : '');
        break; }
      case 'alert': {
        el = _sduiEl('div');
        el.setAttribute && el.setAttribute('role', 'alert');
        const sevColor = { error: '#b91c1c', warning: '#b45309', success: '#047857', info: '#1d4ed8' }[p.severity] || '#6b7280';
        el.style.borderLeft = '4px solid ' + sevColor; el.style.padding = '8px 12px';
        if (p.title){ const t = _sduiEl('div'); t.textContent = String(p.title); t.style.fontWeight = '600'; el.appendChild(t); }
        if (p.message){ const m = _sduiEl('div'); m.textContent = String(p.message); el.appendChild(m); }
        break; }
      case 'empty': {
        el = _sduiEl('div');
        el.style.textAlign = 'center'; el.style.color = '#6b7280';
        const m = _sduiEl('div'); m.textContent = (p.message != null ? String(p.message) : ''); el.appendChild(m);
        break; }
      case 'code-block': {
        el = _sduiEl('pre');
        const c = _sduiEl('code');
        c.textContent = (p.content != null ? String(p.content) : '');
        if (p.language) c.className = 'language-' + String(p.language);
        el.appendChild(c);
        break; }
      case 'key-value': {
        el = _sduiEl('div');
        for (const e2 of (p.entries || [])){
          const row2 = _sduiEl('div');
          const k = _sduiEl('span'); k.textContent = String(e2.key); k.style.fontWeight = '600';
          const v = _sduiEl('span'); v.textContent = (e2.value != null ? String(e2.value) : '');
          row2.appendChild(k); row2.appendChild(document.createTextNode ? document.createTextNode(' ') : _sduiEl('span'));
          row2.appendChild(v);
          el.appendChild(row2);
        }
        break; }
      case 'table': {
        el = _sduiEl('table');
        const head = _sduiEl('thead'); const hrow = _sduiEl('tr');
        for (const col of (p.columns || [])){
          const th = _sduiEl('th');
          th.textContent = String(col.label != null ? col.label : col.key);
          if (col.width != null) th.style.width = _sduiPx(col.width);
          hrow.appendChild(th);
        }
        head.appendChild(hrow);
        el.appendChild(head);
        // rows arrive through the state binding (rows_key names a state path),
        // not in the tree — the reference renderer draws the header schema.
        const body = _sduiEl('tbody'); el.appendChild(body);
        break; }
      // 0.2.129: the remaining families — display surfaces and overlays.
      // Honesty notes: markdown is rendered as TEXT (no HTML injection —
      // a custom renderer may parse it); list/json-view/tree carry their
      // data via state keys (items_key/data_key), so like table rows the
      // reference renderer draws a labelled schema placeholder, never
      // invented data; logs/modal subscribe to their named bridge events.
      case 'timeline': {
        el = _sduiEl('div');
        for (const item of (p.items || [])){
          const row3 = _sduiEl('div');
          const dot = _sduiEl('span'); dot.textContent = '●';
          if (item.status) dot.dataset && (dot.dataset.status = String(item.status));
          const lab = _sduiEl('span'); lab.textContent = String(item.label != null ? item.label : '');
          row3.appendChild(dot); row3.appendChild(document.createTextNode ? document.createTextNode(' ') : _sduiEl('span')); row3.appendChild(lab);
          if (item.time){ const t = _sduiEl('span'); t.textContent = ' · ' + String(item.time); row3.appendChild(t); }
          if (item.detail){ const d = _sduiEl('div'); d.textContent = String(item.detail); row3.appendChild(d); }
          el.appendChild(row3);
        }
        break; }
      case 'diff': {
        el = _sduiEl('div');
        const oldPre = _sduiEl('pre'); oldPre.style.background = '#fee2e2';
        const oc = _sduiEl('code'); oc.textContent = (p.old_text != null ? String(p.old_text) : ''); oldPre.appendChild(oc);
        const newPre = _sduiEl('pre'); newPre.style.background = '#dcfce7';
        const nc = _sduiEl('code'); nc.textContent = (p.new_text != null ? String(p.new_text) : ''); newPre.appendChild(nc);
        el.appendChild(oldPre); el.appendChild(newPre);
        break; }
      case 'markdown': {
        el = _sduiEl('div');
        el.textContent = (p.content != null ? String(p.content) : '');
        break; }
      case 'logs': {
        el = _sduiEl('pre');
        if (p.source_event){
          const maxLines = (p.max_lines != null && p.max_lines > 0) ? Number(p.max_lines) : 200;
          on(String(p.source_event), (payload) => {
            const line = (payload && typeof payload === 'object')
              ? String(payload.line != null ? payload.line : (payload.text != null ? payload.text : JSON.stringify(payload)))
              : String(payload);
            el.textContent = (el.textContent ? el.textContent + '\n' : '') + line;
            const parts = el.textContent.split('\n');
            if (parts.length > maxLines) el.textContent = parts.slice(parts.length - maxLines).join('\n');
            if (p.auto_scroll && typeof el.scrollHeight === 'number') el.scrollTop = el.scrollHeight;
          });
        }
        break; }
      case 'spinner': {
        el = _sduiEl('span');
        const sz = _sduiPx(p.size || 16);
        el.style.display = 'inline-block'; el.style.width = sz; el.style.height = sz;
        el.style.border = '2px solid #ccc'; el.style.borderTopColor = '#333'; el.style.borderRadius = '50%';
        break; }
      case 'toast': {
        el = _sduiEl('div');
        el.style.padding = '8px 12px'; el.style.borderRadius = '6px'; el.style.background = '#111827'; el.style.color = '#fff';
        el.textContent = (p.message != null ? String(p.message) : '');
        break; }
      case 'list': case 'json-view': case 'tree': {
        el = _sduiEl('div');
        el.style.border = '1px dashed #ccc'; el.style.padding = '8px';
        const keyName = p.items_key || p.data_key || '';
        el.setAttribute && el.setAttribute('data-state-key', String(keyName));
        const note = _sduiEl('span');
        note.textContent = String(n.type) + ' (data via state: ' + String(keyName) + ')';
        el.appendChild(note);
        break; }
      case 'data-grid': {
        el = _sduiEl('table');
        const head2 = _sduiEl('thead'); const hr2 = _sduiEl('tr');
        for (const col of (p.columns || [])){
          const th = _sduiEl('th'); th.textContent = String(col.label != null ? col.label : col.key);
          hr2.appendChild(th);
        }
        head2.appendChild(hr2); el.appendChild(head2);
        const body2 = _sduiEl('tbody');
        for (const row4 of (p.data || [])){
          const tr = _sduiEl('tr');
          for (const col of (p.columns || [])){
            const td = _sduiEl('td');
            const v = row4 ? row4[col.key] : null;
            td.textContent = (v != null ? String(v) : '');
            tr.appendChild(td);
          }
          body2.appendChild(tr);
        }
        el.appendChild(body2);
        break; }
      case 'modal': {
        el = _sduiEl('div');
        el.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.4);align-items:center;justify-content:center;';
        el.style.display = 'none';   // explicit: cssText parsing must not be load-bearing
        if (p.open_event) on(String(p.open_event), () => { el.style.display = 'flex'; });
        if (p.close_event) on(String(p.close_event), () => { el.style.display = 'none'; });
        const box = _sduiEl('div');
        box.style.background = '#fff'; box.style.padding = '20px'; box.style.borderRadius = '8px';
        if (p.title){ const t = _sduiEl('div'); t.textContent = String(p.title); t.style.fontWeight = '700'; box.appendChild(t); }
        el.appendChild(box);
        el._sduiBox = box;   // children mount into the box (below)
        break; }
      case 'drawer': {
        el = _sduiEl('div');
        el.style.cssText = 'position:fixed;top:0;bottom:0;background:#fff;box-shadow:0 0 12px rgba(0,0,0,0.2);padding:16px;';
        el.style.left = (p.position === 'right') ? 'auto' : '0';
        el.style.right = (p.position === 'right') ? '0' : 'auto';
        if (p.width != null) el.style.width = _sduiPx(p.width);
        if (p.title){ const t = _sduiEl('div'); t.textContent = String(p.title); t.style.fontWeight = '700'; el.appendChild(t); }
        break; }
      case 'popover': {
        el = _sduiEl('div');
        if (el.dataset && p.placement) el.dataset.placement = String(p.placement);
        if (typeof p.trigger === 'string'){ const t = _sduiEl('button'); t.textContent = p.trigger; el.appendChild(t); }
        break; }
      case 'confirm': {
        el = _sduiEl('div');
        el.style.border = '1px solid #d1d5db'; el.style.borderRadius = '8px'; el.style.padding = '16px';
        if (p.title){ const t = _sduiEl('div'); t.textContent = String(p.title); t.style.fontWeight = '700'; el.appendChild(t); }
        if (p.message){ const m = _sduiEl('div'); m.textContent = String(p.message); el.appendChild(m); }
        const row5 = _sduiEl('div');
        const cancel = _sduiEl('button'); cancel.textContent = String(p.cancel_label || 'Cancel');
        cancel.addEventListener('click', () => { el.style.display = 'none'; });
        const confirmBtn = _sduiEl('button'); confirmBtn.textContent = String(p.confirm_label || 'OK');
        if (p.action) confirmBtn.addEventListener('click', () => { call(String(p.action), {}).catch(e=>console.error('Forge sdui 确认失败', p.action, e)); });
        row5.appendChild(cancel); row5.appendChild(confirmBtn);
        el.appendChild(row5);
        break; }
      default: {
        el = _sduiEl('div');
        if (el.dataset) el.dataset.sduiType = String(n.type);
        break; }
    }
    const host = el._sduiBox || el;   // modal mounts its children into the box
    for (const c of (n.children || [])) host.appendChild(_sduiRenderNode(c));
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

    0.2.134: the bridge script is served SELF-origin at
    ``/__forge/bridge`` and referenced as an external ``<script src=...>``.
    The CSP this framework installs is ``script-src 'self'`` — an inline
    bridge was blocked by every real WebView (browser-verified: `window.forge`
    never existed), while a remote CDN script would break the same policy.
    An external self-origin script is the only shape that satisfies both.
    (No ``.js`` suffix: FastHTML's catch-all static route would swallow a
    suffixed path before this one — verified in the route walk.)
    """
    from fasthtml.common import Script, fast_app
    from starlette.responses import Response

    # Verbatim logic from PPX ppx-js/src/index.js (AGPL), injected inline so
    # no JS build step is needed. Names Ppx->Forge, __ppxDispatch->__forgeDispatch.
    # 0.2.134: it is no longer INLINE — served as a self-origin resource so the
    # self-only CSP does not silently disable the bridge.
    bridge_script = Script(src=BRIDGE_SCRIPT_PATH)
    app, rt = fast_app(title=title, hdrs=(bridge_script, *headers))

    @rt(BRIDGE_SCRIPT_PATH)
    def forge_bridge():
        return Response(BRIDGE_SCRIPT, media_type="text/javascript")

    return app, rt


def find_free_port(start: int = 5001, end: int = 6000) -> int:
    """Pick a free localhost port (from fasthtml-desktop integration notes)."""
    import socket

    for port in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("未找到可用端口")
