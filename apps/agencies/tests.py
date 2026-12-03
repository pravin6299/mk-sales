from io import StringIO
from time import time

from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.models import FederatedIdentity, User

from .models import Invitation, Membership


class PilotInvitationTests(TestCase):
    def setUp(self):
        output = StringIO()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("provision_pilot", "Pilot Workspace", "owner@example.test", stdout=output)
        self.path = output.getvalue().strip()
        self.invite = Invitation.objects.get()
        self.user = User.objects.create_user(username="invited")
        self.identity = FederatedIdentity.objects.create(
            user=self.user, issuer="https://identity.example.test",
            subject="invited-subject", verified_email="owner@example.test",
        )
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)
        session = self.client.session
        session["federated_identity_id"] = self.identity.pk
        session["oidc_signed_in_at"] = int(time())
        session.save()
        self.client.get(self.path)
        self.url = reverse("invitation_confirm")

    def confirmed_post(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        csrf = self.client.cookies["csrftoken"].value
        return self.client.post(self.url, HTTP_X_CSRFTOKEN=csrf)

    def test_acceptance_requires_post_and_lands_on_dashboard(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(Membership.objects.count(), 0)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.assertRedirects(self.confirmed_post(), reverse("dashboard"))
        self.assertEqual(Membership.objects.get().agency, self.invite.agency)
        self.invite.refresh_from_db()
        self.assertEqual(self.invite.redeemed_by, self.user)
        self.client.get(self.path)
        self.assertRedirects(self.confirmed_post(), reverse("dashboard"))
        self.assertEqual(Membership.objects.count(), 1)

    def test_wrong_email_does_not_activate_membership(self):
        self.identity.verified_email = "different@example.test"
        self.identity.save(update_fields=["verified_email"])
        self.assertEqual(self.confirmed_post().status_code, 403)
        self.assertEqual(Membership.objects.count(), 0)

    def test_owner_issues_scoped_staff_invite_after_activation(self):
        self.assertRedirects(self.confirmed_post(), reverse("dashboard"))
        route = reverse("api_staff_invite", args=[self.invite.agency_id])
        csrf = self.client.cookies["csrftoken"].value
        headers = {"HTTP_X_CSRFTOKEN": csrf}
        body = {"email": "staff@example.test", "role": "sales"}
        self.assertEqual(self.client.post(route, body, content_type="application/json", **headers).status_code, 201)
        self.assertEqual(self.client.post(route, body, content_type="application/json", **headers).status_code, 201)
        staff_invites = Invitation.objects.filter(role="sales")
        self.assertEqual(staff_invites.count(), 2)
        self.assertEqual(staff_invites.filter(revoked_at__isnull=False).count(), 1)
        body["role"] = "owner"
        self.assertEqual(self.client.post(route, body, content_type="application/json", **headers).status_code, 400)

    def test_expired_invitation_cannot_activate(self):
        from datetime import timedelta

        from django.utils import timezone

        Invitation.objects.filter(pk=self.invite.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.confirmed_post().status_code, 403)
        self.assertEqual(Membership.objects.count(), 0)
