from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import FederatedIdentity
from apps.agencies.models import Agency, Membership
from apps.crm.models import Lead
from apps.documents.models import LeadAttachment
from apps.journey.models import Client, Deal, Deliverable, Project, Quotation
from apps.platform_core.models import ModuleEntitlement, OutboxEvent

from .models import Decision, ProjectShare


def project_fixture(agency, title="Sample project"):
    lead = Lead.objects.create(agency=agency, name=title, phone="202-555-0120", normalized_phone="2025550120")
    deal = Deal.objects.create(lead=lead, title=title)
    quote = Quotation.objects.create(
        deal=deal, number=1, description="Design", amount="125", currency="INR", expires_on=timezone.localdate(),
    )
    client = Client.objects.create(quotation=quote, company="Sample client")
    return Project.objects.create(deal=deal, client=client, title=title)


class PortalTests(TestCase):
    def setUp(self):
        self.enterContext(self.settings(STORAGES={
            "private": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        }))
        self.agency = Agency.objects.create(name="Portal Workspace")
        ModuleEntitlement.objects.bulk_create([
            ModuleEntitlement(agency=self.agency, module=module, enabled=True, allocated=True)
            for module in ("crm", "delivery", "portal")
        ])
        users = get_user_model()
        self.owner = users.objects.create_user("portal-owner")
        self.client_user = users.objects.create_user("portal-client")
        self.peer_user = users.objects.create_user("second-customer")
        Membership.objects.create(user=self.owner, agency=self.agency, role="owner")
        Membership.objects.create(user=self.peer_user, agency=self.agency, role="client")
        self.identity = FederatedIdentity.objects.create(
            user=self.client_user, issuer="https://identity.example.test", subject="portal-client",
            verified_email="client@example.test",
        )
        self.project = project_fixture(self.agency)
        self.deliverable = Deliverable.objects.create(project=self.project, description="Concept", version=1)
        self.staff = APIClient()
        self.staff.force_login(self.owner)
        self.root = f"/api/v1/workspaces/{self.agency.pk}/"
        self.admin = f"{self.root}portal-admin/{self.project.pk}/"

    def activate(self):
        answer = self.staff.post(self.admin + "invite/", {"email": self.identity.verified_email}, format="json")
        self.assertEqual(answer.status_code, 201)
        browser = APIClient(enforce_csrf_checks=True)
        browser.force_login(self.client_user)
        session = browser.session
        session["federated_identity_id"] = self.identity.pk
        session.save()
        browser.get(answer.json()["path"])
        browser.get("/invitation/confirm/")
        self.assertEqual(browser.post("/invitation/confirm/", HTTP_X_CSRFTOKEN=browser.cookies["csrftoken"].value).status_code, 302)
        return browser

    def test_direct_decision_and_private_preview_isolation(self):
        client = self.activate()
        token = {"HTTP_X_CSRFTOKEN": client.cookies["csrftoken"].value}
        share = ProjectShare.objects.get(project=self.project)
        path = f"{self.root}portal/{share.pk}/"
        self.assertEqual(client.get(path).status_code, 404)
        self.staff.post(self.admin + "publish/", {"published": True, "show_quote": True, "show_billing": False}, format="json")
        key = storages["private"].save("lab/review.png", ContentFile(b"fixture image"))
        attachment = LeadAttachment.objects.create(
            lead=self.project.deal.lead, storage_key=key, filename="preview.png", content_type="image/png",
            size=13, scan_state="clean",
        )
        review = self.staff.post(self.admin + "review/", {
            "deliverable_id": self.deliverable.pk, "attachment_id": attachment.pk,
        }, format="json").json()["id"]
        review_path = f"{path}reviews/{review}/"
        self.assertEqual(client.get(path).json()["unread"], 1)
        self.assertEqual(client.post(review_path + "decision/", {"choice": "approved"}, format="json").status_code, 403)
        self.assertEqual(client.get(review_path + "file/").status_code, 200)
        peer = APIClient()
        peer.force_login(self.peer_user)
        self.assertEqual(peer.get(path).status_code, 404)
        self.assertEqual(peer.get(review_path + "file/").status_code, 404)
        self.assertEqual(self.staff.post(review_path + "decision/", {"choice": "approved"}, format="json").status_code, 404)
        for _ in range(2):
            self.assertEqual(client.post(review_path + "decision/", {"choice": "approved"}, format="json", **token).status_code, 200)
        self.deliverable.refresh_from_db()
        self.assertEqual(self.deliverable.accepted_by, self.client_user)
        self.assertEqual(Decision.objects.get().actor, self.client_user)
        self.assertEqual(OutboxEvent.objects.filter(type="portal.review.approved", actor=self.client_user).count(), 1)
        grant = share.accessgrant_set.get()
        self.staff.post(f"{self.admin}revoke/{grant.pk}/", {})
        self.assertEqual(client.get(path).status_code, 404)

    def test_revision_blocks_staff_approval_and_superseded_decisions(self):
        client = self.activate()
        token = {"HTTP_X_CSRFTOKEN": client.cookies["csrftoken"].value}
        self.staff.post(self.admin + "publish/", {"published": True, "show_quote": False, "show_billing": False}, format="json")
        first = self.staff.post(self.admin + "review/", {"deliverable_id": self.deliverable.pk}, format="json").json()["id"]
        share = ProjectShare.objects.get(project=self.project)
        path = f"{self.root}portal/{share.pk}/reviews/{first}/decision/"
        self.assertEqual(client.post(path, {"choice": "revision", "comment": "Use revised branding"}, format="json", **token).status_code, 200)
        response = self.staff.post(self.root + "journey/approve/", {
            "deal_id": self.project.deal_id, "deliverable_id": self.deliverable.pk, "evidence": "Staff approval",
        }, format="json")
        self.assertEqual(response.status_code, 409)
        Deliverable.objects.create(project=self.project, description="Revision", version=2)
        self.assertEqual(client.post(path, {"choice": "approved"}, format="json", **token).status_code, 409)

    def test_ticket_reply_replay_and_client_privacy(self):
        from uuid import uuid4

        from .models import AccessGrant, SupportTicket

        share = ProjectShare.objects.create(project=self.project, published=True)
        member = Membership.objects.create(agency=self.agency, role="client", user=self.client_user)
        AccessGrant.objects.create(share=share, member=member)
        AccessGrant.objects.create(share=share, member=Membership.objects.get(user=self.peer_user))
        client = APIClient()
        client.force_login(self.client_user)
        route = f"{self.root}portal/{share.pk}/"
        payload = {"reference": str(uuid4()), "subject": "Proof question", "message": "Can you confirm the bleed?"}
        created = client.post(route + "tickets/", payload, format="json")
        self.assertEqual(created.status_code, 200, created.content)
        self.assertEqual(client.post(route + "tickets/", payload, format="json").json(), created.json())
        self.assertEqual(client.post(route + "tickets/", {**payload, "message": "Edited"}, format="json").status_code, 409)
        ticket_id = created.json()["id"]
        client.force_login(self.peer_user)
        self.assertEqual(client.get(route).json()["tickets"], [])
        reply = self.admin + f"tickets/{ticket_id}/"
        answer = {"reply": "The proof uses a three millimeter bleed."}
        self.assertEqual(client.post(reply, answer, format="json").status_code, 403)
        self.assertEqual(self.staff.post(reply, answer, format="json").status_code, 200)
        self.assertEqual(self.staff.post(reply, answer, format="json").status_code, 200)
        self.assertEqual(self.staff.post(reply, {"reply": "Different"}, format="json").status_code, 409)
        client.force_login(self.client_user)
        self.assertEqual(client.get(route).json()["tickets"][0]["reply"], answer["reply"])
        AccessGrant.objects.filter(share=share, member=member).update(active=False)
        self.assertEqual(client.get(route).status_code, 404)
        self.assertEqual(client.post(route + "tickets/", payload, format="json").status_code, 404)
        self.assertEqual(SupportTicket.objects.count(), 1)
        self.assertEqual(OutboxEvent.objects.filter(subject_id=ticket_id).count(), 2)
