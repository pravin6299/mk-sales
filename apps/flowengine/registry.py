from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Trigger:
    event_type: str
    schema_version: int
    module: str
    fields: dict[str, tuple[str, ...]]
    label: str = ""
    schedule_field: str = ""


@dataclass(frozen=True)
class Action:
    trigger: str
    label: str
    validate: Callable
    execute: Callable


triggers: dict[str, Trigger] = {}
actions: dict[str, Action] = {}


def register_trigger(key, trigger):
    if key in triggers:
        raise ValueError(f"Duplicate FlowEngine trigger {key}")
    triggers[key] = trigger


def register_action(key, action):
    if key in actions or action.trigger not in triggers:
        raise ValueError(f"Invalid FlowEngine action registration {key}")
    actions[key] = action


def condition_matches(condition, payload):
    return not condition or payload.get(condition["field"]) == condition["equals"]
