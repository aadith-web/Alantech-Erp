"""Unit tests for purchase/min_qty.py. The database is faked, so no records are created."""

from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch

from alantech_erp.purchase import min_qty


class TestMinQty(TestCase):
	def setUp(self):
		self.row = NS(
			material_request_type="Purchase",
			has_variants=0,
			warehouse="Stores",
			warehouse_group=None,
			warehouse_reorder_level=10,
			warehouse_reorder_qty=50,
		)
		self.fake = patch.object(min_qty, "frappe").start()
		self.fake.db.get_single_value.return_value = 1
		patch.object(min_qty, "get_items_for_reorder", lambda: {"ITEM": [self.row]}).start()
		self.stock = patch.object(min_qty, "_stock_on_hand", return_value=10).start()
		self.open = patch.object(min_qty, "_has_open_request", return_value=False).start()
		self.create = patch.object(min_qty, "_create_request", return_value="MR-1").start()
		self.addCleanup(patch.stopall)

	def test_at_minimum_creates_request(self):
		self.assertEqual(min_qty.create_requests(), ["MR-1"])

	def test_below_minimum_creates_request(self):
		self.stock.return_value = 0
		self.assertEqual(min_qty.create_requests(), ["MR-1"])

	def test_above_minimum_does_nothing(self):
		self.stock.return_value = 11
		self.assertEqual(min_qty.create_requests(), [])

	def test_open_request_is_not_duplicated(self):
		self.open.return_value = True
		self.assertEqual(min_qty.create_requests(), [])

	def test_no_minimum_is_not_checked(self):
		self.row.warehouse_reorder_level = 0
		self.assertEqual(min_qty.create_requests(), [])
		self.stock.assert_not_called()

	def test_setting_off_skips_the_run(self):
		self.fake.db.get_single_value.return_value = 0
		self.assertEqual(min_qty.create_requests(), [])
		self.create.assert_not_called()

	def test_one_failing_item_is_logged(self):
		self.create.side_effect = ValueError
		self.assertEqual(min_qty.create_requests(), [])
		self.fake.log_error.assert_called_once()

	def test_run_is_logged(self):
		min_qty.create_requests()
		self.fake.log.assert_called_once_with(
			"Minimum quantity check: 1 rows checked, 1 requests created (MR-1), 0 failed"
		)
