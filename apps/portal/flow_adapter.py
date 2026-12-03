from django.db import models

from apps.flowengine.registry import Action, Trigger, register_action, register_trigger
from apps.journey.flow_adapter import no_parameters, owners

from .models import Contract, Decision, Review


def alert_for_decision(event, parameters):
    review = Review.objects.filter(
        pk=event.subject_id, share__project__deal__lead__agency_id=event.agency_id,
        deliverable__project_id=models.F("share__project_id"),
    ).select_related("decision").first()
    decision = getattr(review, "decision", None)
    if decision is None:
        return False
    return owners(event, f"Client review · {decision.get_choice_display()}.")


def alert_open_review(event, parameters):
    review = Review.objects.filter(
        pk=event.subject_id, share__published=True, share__project__deal__lead__agency_id=event.agency_id,
        decision__isnull=True, deliverable__accepted_at__isnull=True,
    ).select_related("deliverable", "share__project").first()
    if not review or review.share.project.deliverables.filter(version__gt=review.deliverable.version).exists():
        return False
    return owners(event, "A client review is still awaiting a decision.")


def alert_renewal(event, parameters):
    contract = Contract.objects.filter(pk=event.subject_id, share__project__deal__lead__agency_id=event.agency_id).first()
    if contract and contract.renewal_on and contract.renewal_on.isoformat() == event.data.get("due_on"):
        return owners(event, "A shared contract is due for renewal.")
    return False


def register():
    register_trigger("portal.review.shared", Trigger("portal.review.shared", 1, "portal", {},
                                                     label="After a client review is shared"))
    register_action("portal.review.escalate", Action(
        "portal.review.shared", "Escalate a pending client review", no_parameters, alert_open_review,
    ))
    register_trigger("contract.renewal_due", Trigger("contract.renewal_due", 1, "portal", {},
                                                    label="When a contract renews", schedule_field="due_on"))
    register_action("contract.renewal.notify", Action(
        "contract.renewal_due", "Remind owner about a contract renewal", no_parameters, alert_renewal,
    ))
    for choice, label in Decision.Choice.choices:
        trigger = f"portal.review.{choice}"
        register_trigger(trigger, Trigger(trigger, 1, "portal", {}, label=f"When a client decision is {label.lower()}"))
        register_action(f"{trigger}.notify", Action(trigger, f"Notify owner · {label}", no_parameters, alert_for_decision))
