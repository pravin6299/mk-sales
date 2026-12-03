"""Run with the project's Python. Launches two isolated local product projections."""
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[2]
PROJECTION = """
import hashlib
import hmac
import json
import os
import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client

from apps.agencies.models import Agency, Membership
from apps.crm.models import Lead
from apps.platform_core.models import AuditEntry, ModuleEntitlement

browser = Client()
product = settings.PLATFORM_PRODUCT_SLUG
sibling = os.environ["SIMULATOR_SIBLING"]
own = os.environ["SIMULATOR_ALLOCATION"]
foreign = os.environ["SIMULATOR_FOREIGN_ALLOCATION"]
key = settings.PLATFORM_PROVISIONING_KEY
modules = ["crm", "delivery"] if product == "agencyflow" else ["crm", "inbox"]

def send(audience, allocation, revision=1, lifecycle="active", signing_key=key, age=0, subscription="active"):
    body = json.dumps({"product": audience, "allocation_id": allocation, "name": "Two product sandbox",
                       "revision": revision, "modules": modules, "lifecycle": lifecycle,
                       "subscription_status": subscription}).encode()
    timestamp = str(int(time.time()) - age)
    digest = hmac.new(signing_key.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return browser.post("/api/v1/platform/allocations/apply", body, content_type="application/json",
                        headers={"X-Platform-Timestamp": timestamp, "X-Platform-Signature": digest})

assert send(sibling, foreign).status_code == 403
assert send(product, own, signing_key=os.environ["SIMULATOR_SIBLING_KEY"]).status_code == 403
assert send(product, own, age=301).status_code == 403
active = send(product, own)
assert active.status_code == 200, active.content
assert send(product, own).json() == active.json()
workspace = Agency.objects.get(allocation_id=own)
assert not Agency.objects.filter(allocation_id=foreign).exists()
assert set(ModuleEntitlement.objects.filter(agency=workspace, allocated=True).values_list("module", flat=True)) == set(modules)
owner = Membership.objects.create(agency=workspace, role="owner", user=get_user_model().objects.create_user("fixture-owner"))
if product == "agencyflow":
    Lead.objects.create(agency=workspace, name="Agencyflow-only synthetic record", phone="2025550198", normalized_phone="2025550198")
else:
    assert not Lead.objects.filter(name="Agencyflow-only synthetic record").exists()
browser.force_login(owner.user)
usage = browser.get(f"/api/v1/workspaces/{workspace.pk}/usage/")
assert usage.status_code == 200, usage.content
assert send(product, own, revision=2, lifecycle="suspended", subscription="past_due").status_code == 200
workspace.refresh_from_db()
assert workspace.lifecycle == "suspended" and workspace.subscription_status == "past_due"
assert AuditEntry.objects.filter(agency=workspace, action="allocation.applied").count() == 2
print(json.dumps({"product": product, "modules": modules, "usage": usage.json(), "lifecycle": workspace.lifecycle}))
"""


def run(product, sibling, allocation, foreign, directory):
    env = {**os.environ, "DJANGO_DEBUG": "1", "DJANGO_ALLOWED_HOSTS": "testserver", "DB_ENGINE": "sqlite",
           "SQLITE_PATH": str(Path(directory) / f"{product}.sqlite3"), "PLATFORM_PRODUCT_SLUG": product,
           "PLATFORM_PROVISIONING_KEY": f"local-fixture-{product}", "SIMULATOR_SIBLING": sibling,
           "SIMULATOR_SIBLING_KEY": f"local-fixture-{sibling}", "SIMULATOR_ALLOCATION": allocation,
           "SIMULATOR_FOREIGN_ALLOCATION": foreign}
    subprocess.run([sys.executable, "manage.py", "migrate", "--noinput", "--verbosity", "0"],
                   cwd=ROOT, env=env, check=True)
    subprocess.run([sys.executable, "manage.py", "shell"], input=PROJECTION, text=True,
                   cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    first, second = str(uuid4()), str(uuid4())
    with TemporaryDirectory(prefix="agencyflow-control-plane-") as directory:
        run("agencyflow", "sibling-simulator", first, second, directory)
        run("sibling-simulator", "agencyflow", second, first, directory)
