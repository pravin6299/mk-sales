from collections import defaultdict

from django.db import transaction
from django.http import Http404
from rest_framework import serializers

from apps.agencies.models import Agency, Membership
from apps.platform_core.services import require_access

from .models import Definition, GraphDraft
from .registry import actions, condition_matches, triggers
from .services import MANAGE, audit, can_run, save_definition

NODE_TYPES = ("trigger", "condition", "action", "delay", "branch", "approval")


class NodeInput(serializers.Serializer):
    id = serializers.RegexField(r"^[A-Za-z0-9_-]{1,40}$")
    type = serializers.ChoiceField(NODE_TYPES)
    config = serializers.DictField(default=dict)
    x = serializers.FloatField(min_value=-20000, max_value=20000)
    y = serializers.FloatField(min_value=-20000, max_value=20000)


class EdgeInput(serializers.Serializer):
    source = serializers.CharField(max_length=40)
    target = serializers.CharField(max_length=40)
    port = serializers.ChoiceField(("next", "yes", "no"), default="next")


class GraphInput(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    nodes = NodeInput(many=True, max_length=20)
    edges = EdgeInput(many=True, max_length=40)


def bad(message):
    raise serializers.ValidationError({"graph": message})


def validate_graph(graph, agency_id):
    nodes = {node["id"]: node for node in graph["nodes"]}
    roots = [node for node in nodes.values() if node["type"] == "trigger"]
    if len(roots) != 1 or len(nodes) != len(graph["nodes"]):
        bad("Use one trigger and unique node identifiers.")
    root = roots[0]
    trigger = root["config"].get("key")
    if not isinstance(trigger, str) or trigger not in triggers or not can_run(agency_id, triggers[trigger]):
        bad("Choose a trigger available in this workspace.")
    links = defaultdict(dict)
    for edge in graph["edges"]:
        source, target, port = edge["source"], edge["target"], edge["port"]
        if source not in nodes or target not in nodes or target == root["id"] or port in links[source]:
            bad("Connect each output to one existing non-trigger node.")
        links[source][port] = target
    for node in nodes.values():
        kind, config = node["type"], node["config"]
        ports = set(links[node["id"]])
        expected = {"yes", "no"} if kind == "branch" else {"next"}
        if not ports.issubset(expected) or (ports != expected and kind != "action"):
            bad("Connect every branch outcome and every non-action node.")
        if kind in {"branch", "condition"}:
            field = config.get("field")
            if not isinstance(field, str) or config.get("equals") not in triggers[trigger].fields.get(field, ()):
                bad("Choose an allowlisted condition field and value.")
        elif kind == "delay":
            value = config.get("seconds")
            if type(value) is not int or not 1 <= value <= 604800:
                bad("Delay must be between one second and seven days.")
        elif kind == "action":
            action = config.get("key")
            if not isinstance(action, str) or action not in actions or actions[action].trigger != trigger:
                bad("Choose an action supported by the trigger.")
            parameters = config.get("parameters", {})
            if not isinstance(parameters, dict):
                bad("Action parameters must be an object.")
            config["parameters"] = actions[action].validate(agency_id, parameters)
        elif kind == "approval" and (not isinstance(config.get("prompt"), str) or not 0 < len(config["prompt"]) <= 160):
            bad("Enter an approval prompt of up to 160 characters.")
    visited, path = set(), set()

    def visit(key):
        if key in path:
            bad("Workflow connections must be acyclic.")
        if key in visited:
            return
        path.add(key)
        for target in links[key].values():
            visit(target)
        path.remove(key)
        visited.add(key)

    visit(root["id"])
    if visited != set(nodes) or not any(row["type"] == "action" for row in nodes.values()):
        bad("All nodes must connect to the trigger and reach a registered action.")
    return root, next(row for row in nodes.values() if row["type"] == "action")


def program_for(graph, payload):
    nodes = {node["id"]: node for node in graph["nodes"]}
    links = {(edge["source"], edge["port"]): edge["target"] for edge in graph["edges"]}
    current = next(node["id"] for node in nodes.values() if node["type"] == "trigger")
    steps = []
    while current:
        node = nodes[current]
        kind, config = node["type"], node["config"]
        port = "next"
        if kind == "condition" and not condition_matches(config, payload):
            break
        if kind == "branch":
            port = "yes" if condition_matches(config, payload) else "no"
        if kind in {"action", "delay", "approval"}:
            steps.append({"type": kind, "config": config, "node": current})
        current = links.get((current, port))
    return steps


@transaction.atomic
def save_graph(member, graph, definition_id=None, publish=False):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    member = Membership.objects.get(pk=member.pk)
    require_access(member, MANAGE, "visual_automation")
    definition = Definition.objects.filter(pk=definition_id, agency_id=member.agency_id).first() if definition_id else None
    if definition_id and definition is None:
        raise Http404
    if publish:
        _, first = validate_graph(graph, member.agency_id)
        if definition and definition.version_id and definition.version.graph == graph:
            return definition
        config = first["config"]
        return save_definition(
            member, name=graph["name"], action=config["key"], condition={}, parameters=config["parameters"],
            delay_seconds=0, graph=graph, definition_id=definition.pk if definition else None,
        )
    if definition is None:
        definition = Definition.objects.create(agency_id=member.agency_id, name=graph["name"])
    GraphDraft.objects.update_or_create(definition=definition, defaults={"graph": graph})
    audit(member, "automation.graph.draft", definition.pk)
    return definition
