from django.contrib.auth import views as auth
from django.urls import path

from apps.accounts import oidc
from apps.accounts.views import sign_in, signup
from apps.agencies import invitations
from apps.agencies.invitation_api import StaffInviteView
from apps.agencies import views as agencies
from apps.crm import views as crm
from apps.campaigns import api as campaigns
from apps.documents import api as documents
from apps.flowengine import api as flows
from apps.integrations.api import SandboxLeadAdsView, SandboxWebhookInquiryView, WebsiteInquiryView
from apps.integrations.center import ConnectionCommand, IntegrationCenter
from apps.inbox import api as inbox
from apps.journey import api as journey
from apps.notifications import views as notifications
from apps.portal import api as portal
from apps.procurement import api as procurement
from apps.platform_core import api
from apps.platform_core.reports import EmployeeProfile, OwnerReport
from apps.platform_core.profiles import BusinessProfile
from apps.crm.api import ClientEditor, LeadArchive, LeadEditor
from apps.platform_core.directory import RecordDirectory
from apps.platform_core.search import WorkspaceSearch
from apps.platform_core.provisioning import ProductAllocationView

urlpatterns = [
    path("api/v1/workspaces/<uuid:workspace_id>/lead-editor/<uuid:lead_id>/", LeadEditor.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/lead-editor/<uuid:lead_id>/archive/", LeadArchive.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/client-editor/<uuid:client_id>/", ClientEditor.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/directory/<slug:kind>/", RecordDirectory.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/customer-ledger/", journey.CustomerLedgerView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/profiles/<slug:kind>/<str:record_id>/", BusinessProfile.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/search/", WorkspaceSearch.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/integrations/", IntegrationCenter.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/integrations/<uuid:connection_id>/<slug:command>/", ConnectionCommand.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/reports/overview/", OwnerReport.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/reports/employees/<int:employee_id>/", EmployeeProfile.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/inbox/", inbox.InboxView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/inbox/<slug:command>/", inbox.InboxCommand.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/procurement/", procurement.ProcurementView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/procurement/<slug:command>/", procurement.CommandView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/costing/", procurement.CostingView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/campaigns/", campaigns.CampaignList.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/campaigns/<uuid:campaign_id>/", campaigns.CampaignDetail.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/campaigns/<uuid:campaign_id>/<slug:command>/", campaigns.CampaignCommand.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal/", portal.ClientProjects.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal/<uuid:share_id>/", portal.ClientProject.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal/<uuid:share_id>/read/", portal.ClientMarkRead.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal/<uuid:share_id>/reviews/<uuid:review_id>/decision/", portal.ClientDecision.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal/<uuid:share_id>/reviews/<uuid:review_id>/file/", portal.ClientFile.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal/<uuid:share_id>/reviews/<uuid:review_id>/comments/", portal.ClientComment.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal/<uuid:share_id>/tickets/", portal.ClientTicket.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal-admin/<uuid:project_id>/tickets/<uuid:ticket_id>/", portal.StaffTicket.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal-admin/<uuid:project_id>/", portal.StaffPortal.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal-admin/<uuid:project_id>/<slug:command>/", portal.StaffPortalCommand.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal-admin/<uuid:project_id>/<slug:command>/<int:item_id>/", portal.StaffPortalItem.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/portal-admin/<uuid:project_id>/<slug:command>/<uuid:item_id>/", portal.StaffPortalItem.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/my-tasks/", journey.MyTasksView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/my-tasks/<uuid:task_id>/complete/", journey.CompleteMyTaskView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/journey/", journey.JourneyView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/journey/<slug:command>/", journey.JourneyCommandView.as_view()),
    path("api/v1/integrations/sandbox/lead_ads/<uuid:connection_id>/", SandboxLeadAdsView.as_view()),
    path("api/v1/integrations/sandbox/webhook/<uuid:connection_id>/", SandboxWebhookInquiryView.as_view()),
    path("api/v1/integrations/website/<uuid:connection_id>/", WebsiteInquiryView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/automations/pause/", flows.WorkspacePauseView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/automations/graphs/", flows.GraphView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/automations/executions/<uuid:execution_id>/decision/", flows.HumanDecisionView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/automations/", flows.RulesView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/automations/<uuid:rule_id>/", flows.RuleView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/automations/dry-run/", flows.DryRunView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/automations/executions/<uuid:execution_id>/",
         flows.ExecutionDetailView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/automations/executions/<uuid:execution_id>/retry/",
         flows.RetryView.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/invitations/", StaffInviteView.as_view(), name="api_staff_invite"),
    path("api/v1/platform/allocations/apply", ProductAllocationView.as_view(), name="api_allocation_apply"),
    path("api/v1/workspaces/<uuid:workspace_id>/leads/<uuid:lead_id>/attachments/",
         documents.LeadAttachmentsView.as_view(), name="api_lead_attachments"),
    path("api/v1/workspaces/<uuid:workspace_id>/leads/<uuid:lead_id>/attachments/<uuid:attachment_id>/",
         documents.LeadAttachmentDownloadView.as_view(), name="api_lead_attachment"),

    path("api/v1/session", api.SessionView.as_view(), name="api_session"),
    path("api/v1/csrf", api.CsrfView.as_view(), name="api_csrf"),
    path("api/v1/logout", api.LogoutView.as_view(), name="api_logout"),
    path("api/v1/workspaces/<uuid:workspace_id>/usage/", api.WorkspaceUsage.as_view()),
    path("api/v1/workspaces/<uuid:workspace_id>/overview", api.OverviewView.as_view(), name="api_overview"),
    path("api/v1/workspaces/<uuid:workspace_id>/modules/<slug:module>", api.ModuleView.as_view(),
         name="api_module"),
    path("", crm.dashboard, name="dashboard"),
    path("login/", sign_in, name="login"),
    path("auth/oidc/start/", oidc.start, name="oidc_start"),
    path("auth/oidc/callback/", oidc.callback, name="oidc_callback"),
    path("invitation/confirm/", invitations.confirm_invitation, name="invitation_confirm"),
    path("invitation/<slug:token>/", invitations.open_invitation, name="invitation_open"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("signup/", signup, name="signup"),
    path("workspace/new/", agencies.create_workspace, name="workspace_create"),
    path("workspace/<uuid:agency_id>/switch/", agencies.switch_workspace, name="workspace_switch"),
    path("leads/", crm.lead_list, name="leads"),
    path("leads/new/", crm.lead_form, name="lead_create"),
    path("leads/<uuid:pk>/", crm.lead_detail, name="lead_detail"),
    path("leads/<uuid:pk>/edit/", crm.lead_form, name="lead_edit"),
    path("leads/<uuid:pk>/archive/", crm.archive_lead, name="lead_archive"),
    path("notifications/", notifications.history, name="notifications"),
    path("notifications/<int:pk>/read/", notifications.read, name="notification_read"),
    path("notifications/read-all/", notifications.read_all, name="notification_read_all"),
]
