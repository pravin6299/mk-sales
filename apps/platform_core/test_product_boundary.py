import hashlib
import hmac
import json
import time
import uuid

from django.test import TestCase

from apps.agencies.models import Agency

from .models import AuditEntry, ModuleEntitlement


class SignedProductBoundaryTests(TestCase):
    def send(self, product, key, payload, *, age=0, signing_key=None):
        message = json.dumps({"product": product, **payload}).encode()
        timestamp = str(int(time.time()) - age)
        signature = hmac.new((signing_key or key).encode(), timestamp.encode() + b"." + message, hashlib.sha256)
        return self.client.post("/api/v1/platform/allocations/apply", data=message, content_type="application/json",
                                headers={"X-Platform-Timestamp": timestamp, "X-Platform-Signature": signature.hexdigest()})

    def test_sibling_product_keys_and_signed_audiences_are_isolated(self):
        first = {"allocation_id": str(uuid.uuid4()), "name": "Fixture organization", "revision": 1, "modules": ["crm"]}
        sibling = {**first, "allocation_id": str(uuid.uuid4()), "modules": ["crm", "inbox"]}
        with self.settings(PLATFORM_PRODUCT_SLUG="agencyflow", PLATFORM_PROVISIONING_KEY="fixture-agencyflow"):
            self.assertEqual(self.send("sibling-simulator", "fixture-agencyflow", sibling).status_code, 403)
            self.assertEqual(self.send("agencyflow", "fixture-sibling", first).status_code, 403)
            self.assertEqual(self.send("agencyflow", "fixture-agencyflow", first, age=301).status_code, 403)
            result = self.send("agencyflow", "fixture-agencyflow", first)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(self.send("agencyflow", "fixture-agencyflow", first).json(), result.json())
            self.assertFalse(Agency.objects.filter(allocation_id=sibling["allocation_id"]).exists())
            self.assertEqual(self.send("agencyflow", "fixture-agencyflow", {
                **first, "revision": 2, "lifecycle": "suspended", "subscription_status": "active",
            }).status_code, 200)
        with self.settings(PLATFORM_PRODUCT_SLUG="sibling-simulator", PLATFORM_PROVISIONING_KEY="fixture-sibling"):
            self.assertEqual(self.send("agencyflow", "fixture-sibling", first).status_code, 403)
            self.assertEqual(self.send("sibling-simulator", "fixture-sibling", sibling).status_code, 200)
        original = Agency.objects.get(allocation_id=first["allocation_id"])
        companion = Agency.objects.get(allocation_id=sibling["allocation_id"])
        self.assertEqual(original.lifecycle, "suspended")
        self.assertFalse(ModuleEntitlement.objects.filter(agency=original, module="inbox").exists())
        self.assertTrue(ModuleEntitlement.objects.filter(agency=companion, module="inbox", allocated=True).exists())
        self.assertEqual(AuditEntry.objects.filter(agency=original, action="allocation.applied").count(), 2)
