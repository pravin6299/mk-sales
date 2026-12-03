"""Run with manage.py shell against a freshly seeded, disposable pilot database."""
from concurrent.futures import ThreadPoolExecutor
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, connections
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext

from apps.agencies.models import Membership
from apps.crm.models import Lead
from apps.documents.models import LeadAttachment
from apps.documents.services import MAX_UPLOAD_BYTES
from apps.journey.models import Project


assert settings.DEBUG and settings.SANDBOX_LEDGER_ENABLED
owner = Membership.objects.get(user__username="pilot-owner", agency__name="AgencyFlow Pilot Lab")
assert not Lead.objects.filter(agency=owner.agency, name__startswith="Benchmark ").exists()
Lead.objects.bulk_create([
    Lead(agency=owner.agency, name=f"Benchmark Prospect {index:04d}",
         phone=f"20277{index:05d}", normalized_phone=f"20277{index:05d}")
    for index in range(2000)
])
project = Project.objects.get(deal__lead__agency=owner.agency, title="Bluebird Print Launch")
client = Client()
client.force_login(owner.user)
root = f"/api/v1/workspaces/{owner.agency_id}"
paths = {
    "lead search capped": f"{root}/search/?q=Benchmark%20Prospect",
    "lead pagination page 20": "/leads/?q=Benchmark&page=20",
    "project 360": f"{root}/profiles/project/{project.pk}/",
    "ledger": f"{root}/customer-ledger/?project={project.pk}",
    "profitability": f"{root}/costing/?project={project.pk}",
}
for label, path in paths.items():
    assert client.get(path).status_code == 200
    elapsed, counts = [], []
    for iteration in range(20):
        start = perf_counter()
        if iteration == 0:
            with CaptureQueriesContext(connection) as queries:
                response = client.get(path)
            counts.append(len(queries))
        else:
            response = client.get(path)
            elapsed.append((perf_counter() - start) * 1000)
        assert response.status_code == 200, response.content
        if label == "lead search capped":
            assert len(response.json()["results"]) == 10
    print(f"{label}: {counts[0]} SQL queries, median {median(elapsed):.1f} ms, "
          f"p95 {sorted(elapsed)[18]:.1f} ms, {len(response.content)} bytes")

session = client.cookies[settings.SESSION_COOKIE_NAME].value
batch = tuple(paths.values()) * 20


def sample(group):
    worker = Client()
    worker.cookies[settings.SESSION_COOKIE_NAME] = session
    results = []
    try:
        for path in group:
            began = perf_counter()
            response = worker.get(path)
            assert response.status_code == 200
            results.append((perf_counter() - began) * 1000)
        return results
    finally:
        connections.close_all()


began = perf_counter()
with ThreadPoolExecutor(max_workers=4) as pool:
    samples = sorted(value for group in pool.map(sample, [batch[index::4] for index in range(4)]) for value in group)
seconds = perf_counter() - began
print(f"Concurrent mixed reads: {len(samples)} requests on 4 threads in {seconds:.2f} s, "
      f"{len(samples) / seconds:.1f} req/s, median {median(samples):.1f} ms, p95 {samples[94]:.1f} ms")


with TemporaryDirectory(prefix="agencyflow-upload-benchmark-") as directory:
    storage = {**settings.STORAGES, "private": {
        "BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": directory},
    }}
    with override_settings(STORAGES=storage):
        upload_path = f"{root}/leads/{project.deal.lead_id}/attachments/"
        signature = b"%PDF-1.4\n"
        for size, expected in ((MAX_UPLOAD_BYTES, 201), (MAX_UPLOAD_BYTES + 1, 400)):
            content = signature + b" " * (size - len(signature))
            upload = SimpleUploadedFile("synthetic.pdf", content, content_type="application/pdf")
            began = perf_counter()
            response = client.post(upload_path, {"file": upload})
            duration = (perf_counter() - began) * 1000
            assert response.status_code == expected, response.content
            if expected == 201:
                assert LeadAttachment.objects.get(pk=response.json()["id"]).scan_state == "quarantined"
            print(f"Upload boundary: {size} bytes, HTTP {expected}, {duration:.1f} ms")
