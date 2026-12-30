# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Structured action schema and validation tests.
# Connections: Covers actions.py, the contract every provider must meet.

import pytest

from screenpilot import ACTION_SCHEMA, Action, ActionType


def test_schema_lists_every_action_type():
    assert ACTION_SCHEMA["properties"]["type"]["enum"] == [
        "click", "type", "scroll", "wait", "done"]
    assert ACTION_SCHEMA["properties"]["x"]["maximum"] == 1000


def test_valid_actions_of_each_type():
    assert Action(ActionType.CLICK, x=0, y=1000).is_valid()
    assert Action(ActionType.TYPE, text="hello").is_valid()
    assert Action(ActionType.SCROLL, x=500, y=500, scroll_amount=-5).is_valid()
    assert Action(ActionType.WAIT, wait_seconds=2.5).is_valid()
    assert Action(ActionType.DONE, reasoning="visible").is_valid()


@pytest.mark.parametrize("action", [
    Action(ActionType.CLICK, y=10),                      # missing x
    Action(ActionType.CLICK, x=1001, y=10),              # out of range
    Action(ActionType.CLICK, x=-1, y=10),                # out of range
    Action(ActionType.CLICK, x=10, y=10, text="nope"),   # click with text
    Action(ActionType.TYPE),                             # missing text
    Action(ActionType.SCROLL, x=10, y=10),               # zero scroll
    Action(ActionType.SCROLL, x=10, y=10, scroll_amount=99),
    Action(ActionType.WAIT, wait_seconds=0),
    Action(ActionType.WAIT, wait_seconds=60),
    Action(ActionType.CLICK, x=True, y=10),              # bool is not a coord
])
def test_invalid_actions_report_errors(action):
    assert action.validate()


def test_from_dict_round_trip():
    action = Action.from_dict({
        "type": "click", "x": 115, "y": 165, "target_label": "Mail",
        "app": "Desktop", "reasoning": "open mail"})
    assert action.type is ActionType.CLICK
    assert Action.from_dict(action.to_dict()) == action


def test_from_dict_accepts_integral_float_coordinates():
    action = Action.from_dict({"type": "click", "x": 115.0, "y": 165.0})
    assert (action.x, action.y) == (115, 165)


@pytest.mark.parametrize("data", [
    {"type": "explode", "x": 1, "y": 1},                 # unknown type
    {"x": 1, "y": 1},                                    # missing type
    {"type": "click", "x": "115", "y": 165},             # string coord
    {"type": "click", "x": 115.5, "y": 165},             # fractional coord
    {"type": "click", "x": True, "y": 165},              # bool coord
    {"type": "click", "x": 1500, "y": 165},              # out of range
    {"type": "type", "text": ""},                        # empty text
    {"type": "done", "run_shell": "rm -rf /"},           # smuggled field
    {"type": "click", "x": 1, "y": 1, "target_label": "x" * 500},
    "click Mail",                                        # not an object
])
def test_from_dict_rejects_bad_model_output(data):
    with pytest.raises(ValueError):
        Action.from_dict(data)


def test_summary_names_the_action():
    action = Action(ActionType.CLICK, x=115, y=165, target_label="Mail")
    assert action.summary() == "click at (115, 165) on 'Mail'"
