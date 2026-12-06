# Third-Party Notices

FastHTML-Desktop is licensed under **AGPL-3.0-only** (see `LICENSE`). It vendors
source code from open-source projects; this file preserves the upstream license
notices required by those licenses. The per-file attribution headers in `src/`
identify exactly which file came from where (see also `PROVENANCE.md`).

---

## 1. kuailexiaozixin/wesktop — MIT License

The following files are vendored from `kuailexiaozixin/wesktop` (MIT):

- `src/fasthtml_desktop/desktop/runtime_bridge.py`
- `src/fasthtml_desktop/desktop/entries.py`
- `src/fasthtml_desktop/desktop/window_chrome.py`
- `src/fasthtml_desktop/sdui.py`
- `src/fasthtml_desktop/mcp/roles.py`
- `src/fasthtml_desktop/mcp_tools/*.py` (9 modules: `__init__`, `_http`, `_paths`,
  `ask_user`, `deployment`, `filesystem`, `git`, `review`, `testing`)

Upstream: https://github.com/kuailexiaozixin/wesktop

```
MIT License

Copyright (c) 2026 smm-h

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## 2. kuailexiaozixin/PPX — AGPL-3.0

Most core machinery (bridge, settings, instance, paths, services, storage,
packaging, CLI, runtime, plus this audit's additions (icon generation,
three-platform installer, application self-update) is vendored from
`kuailexiaozixin/PPX`, licensed
**AGPL-3.0**. Because AGPL requires derivative works to carry the same license,
the entire FastHTML-Desktop repository is AGPL-3.0 — our `LICENSE` is the
verbatim AGPL-3.0 text from PPX's `LICENSE`. Upstream:
https://github.com/kuailexiaozixin/PPX

---

## 3. Runtime dependencies (not vendored, installed via pip)

FastAPI, uvicorn, pywebview, python-fasthtml, FastMCP, pydantic, packaging,
PyInstaller — each keeps its own license; none is copied into this repository.
See `docs/DEPENDENCY-REVIEW.md`.

## 4. Architecture references (no code copied)

electron/electron (MIT) and tauri-apps/tauri (MIT/Apache-2.0) were studied for
architecture only — no source code from them is included. See
`docs/ARCHITECTURE-MAPPING.md`.
