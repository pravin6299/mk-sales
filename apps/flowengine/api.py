from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.integrations.models import Connection
from apps.platform_core.services import require_access

from .models import Definition, Execution, GraphDraft, WorkspacePause
from .graph import GraphInput, program_for, save_graph, validate_graph
from .registry import actions, condition_matches, triggers
from .services import MANAGE, can_run, decide_execution, retry_dead, save_definition, set_enabled, set_workspace_pause


class RuleInput(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    action = serializers.ChoiceField(tuple(actions))
    condition = serializers.DictField(required=False, default=dict)
    parameters = serializers.DictField()
    delay_seconds = serializers.IntegerField(min_value=0, max_value=604800, default=0)

    def validate(self, data):
        action = actions[data["action"]]
        fields = triggers[action.trigger].fields
        condition = data["condition"]
        if condition and (
            set(condition) != {"field", "equals"} or not isinstance(condition["field"], str)
            or condition["equals"] not in fields.get(condition["field"], ())
        ):
            raise serializers.ValidationError({"condition": "Choose a supported field and value."})
        data["parameters"] = action.validate(self.context["agency_id"], data["parameters"])
        return data


class ToggleInput(serializers.Serializer):
    enabled = serializers.BooleanField()


class ScopedAutomationView(APIView):
    def membership(self, request, workspace_id):
        member = get_object_or_404(
            Membership, agency_id=workspace_id, user=request.user, active=True,
        )
        require_access(member, MANAGE, "automation")
        return member


def rule_data(definition):
    version = definition.version
    return {
        "id": definition.pk, "name": definition.name, "enabled": definition.enabled, "visual": bool(version.graph),
        "version": version.number, "trigger": version.trigger, "condition": version.condition,
        "action": version.action, "delay_seconds": version.delay_seconds, "parameters": version.parameters,
    }


class RulesView(ScopedAutomationView):
    def get(self, request, workspace_id):
        self.membership(request, workspace_id)
        definitions = Definition.objects.filter(agency_id=workspace_id, version__isnull=False).select_related("version").order_by("name", "id")
        assignees = Membership.objects.filter(
            agency_id=workspace_id, active=True, user__is_active=True,
            role__in=[Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.MANAGER, Membership.Role.SALES],
        ).select_related("user").order_by("user__username")
        rows = Execution.objects.filter(
            version__definition__agency_id=workspace_id, event__agency_id=workspace_id,
        ).select_related("version__definition").order_by("-created_at", "-id")[:50]
        return Response({
            "workspace_paused": WorkspacePause.objects.filter(agency_id=workspace_id, paused_at__isnull=False).exists(),
            "rules": [rule_data(rule) for rule in definitions[:100]],
            "templates": [
                {"action": key, "label": action.label, "trigger": action.trigger,
                 "fields": triggers[action.trigger].fields, "when": triggers[action.trigger].label}
                for key, action in actions.items() if can_run(workspace_id, triggers[action.trigger])
            ],
            "assignees": [{"id": row.pk, "label": row.user.get_username()} for row in assignees],
            "executions": [
                {"id": row.pk, "rule": row.version.definition.name, "status": row.status,
                 "error": row.error, "attempts": row.attempts, "available_at": row.available_at,
                 "approval_prompt": row.program[row.cursor]["config"]["prompt"]
                 if row.status == Execution.Status.WAITING else None}
                for row in rows
            ],
            "integrations": [{"name": "CRM lead events", "status": "internal"}] + [
                {"name": link.get_provider_display(), "status": "configured" if link.enabled else "disabled"}
                for link in Connection.objects.filter(agency_id=workspace_id)[:50]
            ],
        })

    def post(self, request, workspace_id):
        member = self.membership(request, workspace_id)
        serializer = RuleInput(data=request.data, context={"agency_id": workspace_id})
        serializer.is_valid(raise_exception=True)
        return Response(rule_data(save_definition(member, **serializer.validated_data)), status=201)


class RuleView(ScopedAutomationView):
    def put(self, request, workspace_id, rule_id):
        member = self.membership(request, workspace_id)
        definition = get_object_or_404(Definition.objects.select_related("version"), agency_id=workspace_id, pk=rule_id)
        if not definition.version or definition.version.graph:
            return Response({"detail": "Edit this definition in the visual editor."}, status=409)
        serializer = RuleInput(data=request.data, context={"agency_id": workspace_id})
        serializer.is_valid(raise_exception=True)
        try:
            row = save_definition(member, definition_id=rule_id, **serializer.validated_data)
        except Definition.DoesNotExist:
            return Response(status=404)
        return Response(rule_data(row))

    def patch(self, request, workspace_id, rule_id):
        member = self.membership(request, workspace_id)
        serializer = ToggleInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            row = set_enabled(member, rule_id, serializer.validated_data["enabled"])
        except Definition.DoesNotExist:
            return Response(status=404)
        return Response(rule_data(row))


class DryRunView(ScopedAutomationView):
    def post(self, request, workspace_id):
        self.membership(request, workspace_id)
        serializer = RuleInput(data=request.data.get("rule"), context={"agency_id": workspace_id})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        action = actions[data["action"]]
        sample = request.data.get("sample")
        fields = triggers[action.trigger].fields
        if not isinstance(sample, dict) or any(
            value not in fields.get(field, ()) for field, value in sample.items()
        ):
            raise serializers.ValidationError({"sample": "Choose supported sample values."})
        return Response({"matches": condition_matches(data["condition"], sample), "action": action.label})


class RetryView(ScopedAutomationView):
    def post(self, request, workspace_id, execution_id):
        member = self.membership(request, workspace_id)
        try:
            requeued = retry_dead(member, execution_id)
        except Execution.DoesNotExist:
            return Response(status=404)
        return Response(status=status.HTTP_202_ACCEPTED if requeued else status.HTTP_409_CONFLICT)


class ExecutionDetailView(ScopedAutomationView):
    def get(self, request, workspace_id, execution_id):
        self.membership(request, workspace_id)
        execution = get_object_or_404(
            Execution, pk=execution_id, version__definition__agency_id=workspace_id, event__agency_id=workspace_id,
        )
        return Response({
            "steps": list(execution.steps.order_by("-attempt").values("attempt", "outcome", "code")[:25]),
        })


class GraphView(ScopedAutomationView):
    def get(self, request, workspace_id):
        member = self.membership(request, workspace_id)
        require_access(member, MANAGE, "visual_automation")
        drafts = GraphDraft.objects.filter(definition__agency_id=workspace_id).select_related("definition__version")
        return Response([
            {"id": draft.definition_id, "graph": draft.graph,
             "published": bool(draft.definition.version_id), "enabled": draft.definition.enabled}
            for draft in drafts[:100]
        ])

    def post(self, request, workspace_id):
        member = self.membership(request, workspace_id)
        require_access(member, MANAGE, "visual_automation")
        body = GraphInput(data=request.data.get("graph"))
        body.is_valid(raise_exception=True)
        identifier = serializers.UUIDField(required=False).run_validation(request.data["id"]) if request.data.get("id") else None
        mode = serializers.ChoiceField(("draft", "publish", "dry-run")).run_validation(request.data.get("mode"))
        graph = body.validated_data
        if mode == "dry-run":
            validate_graph(graph, workspace_id)
            sample = serializers.DictField().run_validation(request.data.get("sample", {}))
            path = program_for(graph, sample)
            return Response({"steps": [{"type": item["type"], "node": item["node"]} for item in path]})
        row = save_graph(member, graph, identifier)
        if mode == "publish":
            row = save_graph(member, graph, row.pk, publish=True)
        return Response({"id": row.pk})


class HumanDecisionInput(serializers.Serializer):
    approved = serializers.BooleanField()


class HumanDecisionView(ScopedAutomationView):
    def post(self, request, workspace_id, execution_id):
        member = self.membership(request, workspace_id)
        serializer = HumanDecisionInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            ok = decide_execution(member, execution_id, serializer.validated_data["approved"])
        except Execution.DoesNotExist:
            return Response(status=404)
        return Response(status=204 if ok else 409)


class WorkspacePauseView(ScopedAutomationView):
    def post(self, request, workspace_id):
        member = self.membership(request, workspace_id)
        schema = serializers.DictField(child=serializers.BooleanField())
        values = schema.run_validation(request.data)
        if set(values) != {"paused"}:
            raise serializers.ValidationError("Specify paused.")
        control = set_workspace_pause(member, values["paused"])
        return Response({"paused": bool(control.paused_at)})
