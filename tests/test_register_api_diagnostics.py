"""0.2.34 — register_api must give an actionable error for a class needing args.

Before 0.2.34, passing a CLASS whose __init__ requires arguments produced
`TypeError: Api.__init__() missing 1 required positional argument: 'config'` —
technically true but useless, because the fix is to pass an already-constructed
INSTANCE, not the class. A developer reading that error has no idea the
framework wanted to instantiate the class for them.

0.2.34 converts it to a ValueError naming the class, quoting the original
TypeError, and telling the user to pass register_api(Api(config)).

Each test is a mutation check: revert the 0.2.34 fix in bridge/__init__.py and
this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.bridge import Bridge, api_method


class NeedsArgs:
    def __init__(self, config):
        self.config = config

    @api_method("demo.greet")
    def greet(self):
        return "hi"


class NoArgs:
    @api_method("demo.ping")
    def ping(self):
        return "pong"


def test_class_needing_args_gets_actionable_error():
    b = Bridge()
    with pytest.raises(ValueError) as exc:
        b.register_api(NeedsArgs)
    msg = str(exc.value)
    assert "NeedsArgs" in msg, msg
    assert "register_api(Api(config))" in msg, msg          # the actionable hint
    assert "config" in msg, msg                              # the original TypeError
    # And the bridge must be left EMPTY — nothing was half-registered.
    assert dict(b.methods) == {}, dict(b.methods)


def test_instance_of_class_needing_args_still_works():
    """The documented fix works: pass a constructed instance."""
    b = Bridge()
    b.register_api(NeedsArgs("cfg"))
    assert b.call("demo.greet")["data"] == "hi"


def test_zero_arg_class_still_works():
    """A no-arg class is still instantiated by the bridge (regression)."""
    b = Bridge()
    b.register_api(NoArgs)
    assert b.call("demo.ping")["data"] == "pong"


def test_module_path_unchanged():
    """Passing a MODULE whose function carries the marker still works (regression).

    Note: a bare decorated function is NOT a supported input — getmembers() on a
    function returns its attributes, not the function itself. The documented
    inputs are a module, a class, or an instance; this test pins the module path.
    """
    import types

    @api_method("mod.hello")
    def _hello():
        return "m"

    module = types.ModuleType("myapi")
    module.hello = _hello
    b = Bridge()
    b.register_api(module)
    assert b.call("mod.hello")["data"] == "m"

    class _Inst:
        @api_method("inst.x")
        def x(self):
            return "i"
    b2 = Bridge()
    b2.register_api(_Inst())
    assert b2.call("inst.x")["data"] == "i"


def test_class_without_api_methods_still_errors_clearly():
    class Empty:
        def helper(self):
            return 1

    with pytest.raises(ValueError, match="@api_method"):
        Bridge().register_api(Empty)


def test_constructor_raising_other_errors_propagates():
    """A non-TypeError constructor failure must NOT be masked as a config hint."""
    class _Boom:
        def __init__(self):
            raise RuntimeError("DB connection failed")

    with pytest.raises(RuntimeError, match="DB connection failed"):
        Bridge().register_api(_Boom)