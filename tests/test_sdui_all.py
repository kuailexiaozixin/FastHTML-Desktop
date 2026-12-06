"""All 40 SDUI primitives serialise to the expected node type — parity with
wesktop tests/test_sdui.py's per-primitive cases, expressed parametrically.
"""
import pytest

import fasthtml_desktop.sdui as s


# (class, kwargs, expected node type) for all 40 primitives across 6 groups.
CASES = [
    # Layout (9)
    (s.Stack, {}, "column"), (s.Stack, {"direction": "row"}, "row"),
    (s.ZStack, {}, "stack"), (s.Spacer, {}, "spacer"), (s.Divider, {}, "divider"),
    (s.Grid, {}, "grid"), (s.Card, {}, "card"), (s.Tabs, {}, "tabs"),
    (s.Breadcrumb, {}, "breadcrumb"), (s.Empty, {}, "empty"),
    # Display (10)
    (s.Heading, {}, "heading"), (s.Text, {}, "text"), (s.Code, {}, "code-block"),
    (s.Status, {}, "status"), (s.Badge, {}, "badge"),
    (s.ProgressBar, {}, "progress-bar"), (s.Spinner, {}, "spinner"),
    (s.Timeline, {}, "timeline"), (s.Diff, {}, "diff"), (s.Markdown, {}, "markdown"),
    # Data (6)
    (s.Table, {}, "table"), (s.DataGrid, {}, "data-grid"), (s.List, {}, "list"),
    (s.KeyValue, {}, "key-value"), (s.JsonView, {}, "json-view"), (s.Tree, {}, "tree"),
    # Input (8)
    (s.Button, {}, "button"), (s.Input, {}, "input"), (s.TextArea, {}, "textarea"),
    (s.Select, {}, "select"), (s.Checkbox, {}, "checkbox"), (s.Switch, {}, "switch"),
    (s.Radio, {}, "radio"), (s.Slider, {}, "slider"),
    # Feedback (3)
    (s.Alert, {}, "alert"), (s.Toast, {}, "toast"), (s.Logs, {}, "logs"),
    # Overlay (4)
    (s.Modal, {}, "modal"), (s.Drawer, {}, "drawer"),
    (s.Popover, {}, "popover"), (s.Confirm, {}, "confirm"),
]


@pytest.mark.parametrize("cls,kwargs,expected", CASES)
def test_primitive_serialises_to_expected_type(cls, kwargs, expected):
    node_out = cls(**kwargs).to_node()
    assert node_out["type"] == expected
    assert "props" in node_out


def test_input_type_alias_serialises_as_type():
    n = s.Input(name="x", input_type="password").to_node()
    assert n["props"]["type"] == "password"
    assert "input_type" not in n["props"]


def test_if_condition_lifted_from_every_primitive():
    for cls, kwargs, _ in CASES:
        n = cls(**kwargs, if_condition="state.ok").to_node()
        assert n["if"] == "state.ok"
        assert "if_condition" not in n["props"]


def test_sdui_node_children_and_alias():
    n = s.SDUINode(type="stack", children=[], if_condition="x")
    assert n.model_dump(by_alias=True)["if"] == "x"
