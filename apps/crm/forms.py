import re

from django import forms

from apps.agencies.models import Membership

from .models import Lead


class LeadForm(forms.ModelForm):
    status = forms.ChoiceField(choices=Lead.Status.choices, required=False)


    def clean_status(self):
        return self.cleaned_data["status"] or self.instance.status

    class Meta:
        model = Lead
        fields = (
            "name", "phone", "source", "email", "interested_service",
            "assignee", "status", "follow_up", "notes",
        )
        widgets = {
            "follow_up": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, membership, **kwargs):
        super().__init__(*args, **kwargs)
        self.membership = membership
        if membership.allows("crm.manage_leads"):
            self.fields["assignee"].queryset = Membership.objects.filter(
                agency=membership.agency, active=True, role__in=[
                    Membership.Role.OWNER, Membership.Role.ADMIN,
                    Membership.Role.MANAGER, Membership.Role.SALES,
                ],
            ).select_related("user")
            self.fields["assignee"].label_from_instance = lambda item: (
                item.user.get_full_name() or item.user.username
            )
        else:
            del self.fields["assignee"]

    def clean(self):
        data = super().clean()
        phone = data.get("phone")
        email = data.get("email")
        leads = Lead.objects.filter(agency=self.membership.agency).exclude(pk=self.instance.pk)
        if phone:
            normalized = re.sub(r"[^0-9]", "", phone)
            if len(normalized) < 7 or not re.fullmatch(r"[+0-9(). -]+", phone):
                self.add_error("phone", "Enter a valid phone number.")
            elif leads.filter(normalized_phone=normalized).exists():
                self.add_error("phone", forms.ValidationError("This phone number is already in use in this workspace.", code="duplicate"))
            else:
                self.instance.normalized_phone = normalized
        if email and leads.filter(email__iexact=email).exists():
            self.add_error("email", forms.ValidationError("This email address is already in use in this workspace.", code="duplicate"))
        return data
