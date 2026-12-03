from django.db import models


class DocumentSequence(models.Model):
    agency = models.ForeignKey("agencies.Agency", on_delete=models.PROTECT)
    series = models.CharField(max_length=24)
    period = models.CharField(max_length=24)
    next_number = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["agency", "series", "period"], name="unique_financial_document_sequence",
            ),
            models.CheckConstraint(
                condition=models.Q(next_number__gte=1), name="financial_sequence_positive",
            ),
        ]
