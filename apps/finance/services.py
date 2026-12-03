import re
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import DocumentSequence

PILOT_AMOUNT = re.compile(r"(?:0|[1-9][0-9]{0,13})(?:\.[0-9]{1,2})?")
SERIES_CODE = re.compile(r"[A-Z0-9][A-Z0-9_-]{0,23}")


def pilot_amount(value):
    if not isinstance(value, str) or not PILOT_AMOUNT.fullmatch(value):
        raise ValidationError("Enter a nonnegative amount with at most two decimal places.")
    return Decimal(value).quantize(Decimal("0.01"))


def reserve_number(*, agency_id, series, period):
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Reserve a number in the same transaction as document issuance.")
    if not SERIES_CODE.fullmatch(series) or not SERIES_CODE.fullmatch(period):
        raise ValidationError("Use a valid series and period code.")
    sequence, _ = DocumentSequence.objects.select_for_update().get_or_create(
        agency_id=agency_id, series=series, period=period,
    )
    number = sequence.next_number
    sequence.next_number += 1
    sequence.save(update_fields=["next_number"])
    return number
