from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import close_old_connections, connection, connections, transaction
from django.test import SimpleTestCase, TransactionTestCase

from apps.agencies.models import Agency

from .services import pilot_amount, reserve_number


class AmountTests(SimpleTestCase):
    def test_pilot_amount_uses_exact_two_place_decimal(self):
        self.assertEqual(pilot_amount("118000.1"), Decimal("118000.10"))
        for invalid in (1.2, "1.123", "-1.00", "NaN", "1e3"):
            with self.subTest(amount=invalid), self.assertRaises(ValidationError):
                pilot_amount(invalid)


class DocumentSequenceTests(TransactionTestCase):
    def setUp(self):
        self.pilot = Agency.objects.create(name="MK Publicity Demo")
        self.studio = Agency.objects.create(name="Sample Creative Studio")

    def allocate(self, agency_id):
        with transaction.atomic():
            return reserve_number(agency_id=agency_id, series="INV", period="DEMO")

    def test_rollback_and_workspace_scope(self):
        with transaction.atomic():
            self.assertEqual(self.allocate(self.pilot.pk), 1)
            transaction.set_rollback(True)
        self.assertEqual(self.allocate(self.pilot.pk), 1)
        self.assertEqual(self.allocate(self.pilot.pk), 2)
        self.assertEqual(self.allocate(self.studio.pk), 1)

    def test_postgresql_parallel_reservations_are_unique(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL row-lock test")

        def worker():
            close_old_connections()
            try:
                return self.allocate(self.pilot.pk)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=4) as pool:
            numbers = list(pool.map(lambda _: worker(), range(8)))
        self.assertEqual(sorted(numbers), list(range(1, 9)))
