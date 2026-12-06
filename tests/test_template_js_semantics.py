"""Prove-It: template app.py JS used old bridge semantics (r.ok?r.data:r.error)
but the ppx-js-derived forge.call() now resolves data directly and throws
PpxError on failure. The generated app would show [object Object] / never catch.
"""
from fasthtml_desktop.commands.new import run as new_project


def test_template_js_uses_new_bridge_semantics(tmp_path):
    project = new_project("Demo", str(tmp_path))
    code = (project / "src" / "app.py").read_text(encoding="utf-8")
    assert "r.ok?" not in code, "template still uses obsolete {ok,data} envelope"
    assert ".catch(" in code, "template must handle rejected PpxError"
    assert "forge.call(" in code
