import hashlib
import hmac
import time

from django.conf import settings
from django.db import transaction
from rest_framework import exceptions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Agency

from .models import AuditEntry, ModuleEntitlement
from .services import MODULE_DEPENDENCIES


class AllocationSnapshot(serializers.Serializer):
    product = serializers.SlugField(max_length=64, required=False)
    allocation_id = serializers.UUIDField()
    revision = serializers.IntegerField(min_value=1)
    name = serializers.CharField(max_length=120)
    lifecycle = serializers.ChoiceField(Agency.Lifecycle.choices, required=False)
    subscription_status = serializers.ChoiceField(Agency.Subscription.choices, required=False)
    modules = serializers.ListField(
        child=serializers.ChoiceField(tuple(MODULE_DEPENDENCIES)), max_length=len(MODULE_DEPENDENCIES),
    )


@transaction.atomic
def apply_snapshot(*, allocation_id, revision, name, modules, lifecycle=None, subscription_status=None):
    agency, created = Agency.objects.select_for_update().get_or_create(
        allocation_id=allocation_id, defaults={"name": name},
    )
    existing = {
        row.module: row for row in ModuleEntitlement.objects.filter(agency=agency)
    }
    requested = set(modules)
    lifecycle = lifecycle or agency.lifecycle
    subscription_status = subscription_status or agency.subscription_status
    if agency.allocation_revision >= revision:
        current = {key for key, row in existing.items() if row.allocated}
        same_snapshot = (
            agency.allocation_revision == revision and current == requested and agency.name == name
            and lifecycle == agency.lifecycle and subscription_status == agency.subscription_status
        )
        return agency if same_snapshot else None
    for module in existing.keys() | requested:
        allocated = module in requested
        row = existing.get(module)
        if row is None:
            ModuleEntitlement.objects.create(
                agency=agency, module=module, allocated=True, enabled=created and module == "crm",
            )
        elif row.allocated != allocated:
            row.allocated = allocated
            row.revision += 1
            row.save(update_fields=["allocated", "revision"])
    from apps.flowengine.services import cancel_unavailable_modules

    agency.name = name
    agency.allocation_revision = revision
    agency.lifecycle = lifecycle
    agency.subscription_status = subscription_status
    agency.save(update_fields=["name", "allocation_revision", "lifecycle", "subscription_status"])
    cancel_unavailable_modules(agency.pk)
    AuditEntry.objects.create(
        agency=agency, action="allocation.applied", subject_id=str(allocation_id),
        details={"revision": revision, "lifecycle": lifecycle, "subscription_status": subscription_status},
    )
    return agency


class ProductAllocationView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        signing_key = settings.PLATFORM_PROVISIONING_KEY
        timestamp = request.headers.get("X-Platform-Timestamp", "")
        signature = request.headers.get("X-Platform-Signature", "")
        if not signing_key or not timestamp.isascii() or not timestamp.isdecimal() or len(timestamp) > 11:
            raise exceptions.PermissionDenied()
        if abs(int(time.time()) - int(timestamp)) > 300:
            raise exceptions.PermissionDenied()
        body = request.body
        if len(body) > 8192:
            raise exceptions.ParseError("Allocation snapshot exceeds the size limit.")
        expected = hmac.new(signing_key.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
        if not signature.isascii() or not hmac.compare_digest(expected, signature):
            raise exceptions.PermissionDenied()
        serializer = AllocationSnapshot(data=request.data)
        serializer.is_valid(raise_exception=True)
        snapshot = serializer.validated_data
        product = snapshot.pop("product", None)
        expected_product = settings.PLATFORM_PRODUCT_SLUG
        if (expected_product and product != expected_product) or (not expected_product and product):
            raise exceptions.PermissionDenied()
        agency = apply_snapshot(**snapshot)
        if agency is None:
            return Response({"code": "allocation_revision_conflict"}, status=409)
        return Response({"workspace_id": agency.pk, "revision": agency.allocation_revision})
