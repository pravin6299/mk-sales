from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.agencies.models import Agency, Membership

from .models import ModuleEntitlement


@override_settings(SANDBOX_LEDGER_ENABLED=True)
class PilotRoleMatrix(TestCase):
    def test_sensitive_pilot_permissions_remain_server_side(self):
        agency = Agency.objects.create(name="Permission matrix")
        for key in ("crm", "delivery", "finance", "procurement", "automation", "portal"):
            ModuleEntitlement.objects.create(agency=agency, module=key, enabled=True, allocated=True)
        browser = APIClient()
        root = f"/api/v1/workspaces/{agency.pk}/"
        for label, role, expected in (
            ("owner", "owner", (200, 200, 200, 200)),
            ("manager", "manager", (403, 403, 403, 200)),
            ("seller", "sales", (403, 403, 403, 200)),
            ("designer", "team", (403, 403, 403, 200)),
            ("finance", "finance", (200, 200, 403, 200)),
            ("buyer", "team", (403, 200, 403, 200)),
            ("client", "client", (403, 403, 403, 403)),
        ):
            with self.subTest(role=label):
                user = get_user_model().objects.create_user(f"pilot-matrix-{label}")
                member = Membership.objects.create(agency=agency, user=user, role=role)
                if label == "buyer":
                    member.permissions.add(Permission.objects.get(
                        content_type__app_label="procurement", codename="change_purchaseorder",
                    ))
                browser.force_login(user)
                responses = tuple(browser.get(root + suffix).status_code for suffix in (
                    "customer-ledger/", "procurement/", "automations/", "my-tasks/",
                ))
                self.assertEqual(responses, expected)
