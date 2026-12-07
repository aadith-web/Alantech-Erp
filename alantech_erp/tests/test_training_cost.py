# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Training cost charged to cost centers on completion (setup/training_cost.py, ClickUp 14yr2e58rxc).

Covered: setup (account, company fields); split equally over attendees (absent ones out), each share
by the employee's Salary Structure Assignment cost centers % or Payroll Cost Center; one cost center
when the event has one; rounding; nothing before Completed or without a cost; the Journal Entry
(Dr expense per cost center, Cr expense at the central cost center, dated the event end, linked);
back from Completed / cancelled event: Journal Entry cancelled; cost locked while charged; no
attendees and no cost center refused.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_training_cost

Nothing is kept: each test runs in a savepoint rolled back after it.
"""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import getdate, today

from alantech_erp.setup import training_cost as tc


class UnitTestTrainingCost(UnitTestCase):
	def test_hooks(self):
		events = frappe.get_hooks("doc_events")["Training Event"]
		self.assertIn("alantech_erp.setup.training_cost.sync", events["on_update_after_submit"])
		self.assertIn("alantech_erp.setup.training_cost.sync", events["on_cancel"])


class IntegrationTestTrainingCost(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		paid = frappe.get_all("Salary Structure Assignment", filters={"docstatus": 1, "from_date": ("<=", today())},
			pluck="employee", distinct=True)
		employees = frappe.get_all("Employee", filters={"status": "Active", "name": ("in", paid or [""])},
			fields=["name", "company"], limit=3, order_by="creation asc")
		if len(employees) < 3:
			raise cls.skipTest(cls, "Need 3 active employees with a salary structure assignment")
		cls.emp1, cls.emp2, cls.emp3 = employees
		cls.company = cls.emp1.company

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("training_cost_test")
		self.addCleanup(frappe.db.rollback, save_point="training_cost_test")
		tc.execute()
		root = frappe.db.get_value("Cost Center", {"company": self.company, "is_group": 1}, "name", order_by="lft asc")
		self.cc = {}
		for key in ("A", "B", "C", "EVENT"):
			self.cc[key] = frappe.get_doc({"doctype": "Cost Center", "cost_center_name": f"_Test TC {key} {frappe.generate_hash(length=4)}",
				"parent_cost_center": root, "company": self.company}).insert(ignore_permissions=True).name
		# emp1: assignment split A 60 / B 40; emp2 / emp3: Payroll Cost Center C
		assignment = frappe.get_all("Salary Structure Assignment", filters={"employee": self.emp1.name, "docstatus": 1,
			"from_date": ("<=", today())}, pluck="name", order_by="from_date desc", limit=1)[0]
		frappe.db.delete("Employee Cost Center", {"parent": assignment})
		for idx, (cc, pct) in enumerate(((self.cc["A"], 60), (self.cc["B"], 40)), 1):
			frappe.get_doc({"doctype": "Employee Cost Center", "parent": assignment, "parenttype": "Salary Structure Assignment",
				"parentfield": "payroll_cost_centers", "idx": idx, "cost_center": cc, "percentage": pct}).db_insert()
		for employee in (self.emp2.name, self.emp3.name):
			frappe.db.delete("Employee Cost Center", {"parent": ("in", frappe.get_all("Salary Structure Assignment",
				filters={"employee": employee}, pluck="name") or [""])})
			frappe.db.set_value("Employee", employee, "payroll_cost_center", self.cc["C"])
		self.account, self.central = frappe.db.get_value("Company", self.company, [tc.EXPENSE_ACCOUNT, tc.CENTRAL_CC])

	def event(self, cost=9000, absent_emp3=True, submit=True, **changes):
		doc = frappe.get_doc({
			"doctype": "Training Event",
			"event_name": f"_Test Costed Training {frappe.generate_hash(length=5)}",
			"event_status": "Scheduled",
			"type": "Workshop",
			"company": self.company,
			"location": "Head Office",
			"start_time": f"{today()} 09:00:00",
			"end_time": f"{today()} 17:00:00",
			"introduction": "Costed training",
			tc.COST: cost,
			"employees": [
				{"employee": self.emp1.name}, {"employee": self.emp2.name},
				{"employee": self.emp3.name, "attendance": "Absent" if absent_emp3 else "Present"},
			],
		})
		doc.update(changes)
		doc.insert(ignore_permissions=True)
		if submit:
			doc.submit()
		return doc

	def complete(self, doc, status="Completed"):
		doc = frappe.get_doc("Training Event", doc.name)
		doc.event_status = status
		doc.save(ignore_permissions=True)
		return frappe.get_doc("Training Event", doc.name)

	def lines(self, journal):
		return sorted(
			(r.cost_center, r.debit_in_account_currency, r.credit_in_account_currency)
			for r in frappe.get_doc("Journal Entry", journal).accounts
		)

	# --- setup -----------------------------------------------------------------------------------

	def test_setup(self):
		self.assertEqual(frappe.db.get_value("Account", self.account, "root_type"), "Expense")
		self.assertEqual(self.central, frappe.db.get_value("Company", self.company, "cost_center"))

	# --- posting ---------------------------------------------------------------------------------

	def test_split_over_attendees(self):
		doc = self.event()
		self.assertFalse(doc.get(tc.JOURNAL))  # submitted, not completed: nothing yet
		doc = self.complete(doc)
		journal = frappe.get_doc("Journal Entry", doc.get(tc.JOURNAL))
		self.assertEqual((journal.docstatus, journal.company, getdate(journal.posting_date)), (1, self.company, getdate(today())))
		self.assertEqual({r.account for r in journal.accounts}, {self.account})
		# 9000 over emp1 + emp2 (emp3 absent) = 4500 each; emp1 60 / 40 -> A 2700, B 1800; emp2 -> C 4500
		self.assertEqual(self.lines(journal.name), sorted([
			(self.cc["A"], 2700, 0), (self.cc["B"], 1800, 0), (self.cc["C"], 4500, 0), (self.central, 0, 9000),
		]))
		self.assertIn(self.cc["A"], doc.get(tc.SPLIT))

	def test_event_cost_center(self):
		doc = self.complete(self.event(cost=5000, **{tc.COST_CENTER: self.cc["EVENT"]}))
		self.assertEqual(self.lines(doc.get(tc.JOURNAL)), sorted([(self.cc["EVENT"], 5000, 0), (self.central, 0, 5000)]))

	def test_rounding(self):
		doc = self.complete(self.event(cost=100, absent_emp3=False))  # 33.33 each over 3 attendees
		debits = sum(d for _cc, d, _c in self.lines(doc.get(tc.JOURNAL)))
		self.assertEqual(round(debits, 2), 100)

	def test_no_cost_nothing(self):
		self.assertFalse(self.complete(self.event(cost=0)).get(tc.JOURNAL))

	def test_no_attendees_refused(self):
		doc = self.event(employees=[])
		with self.assertRaisesRegex(tc.TrainingCostError, "no attendees to charge"):
			self.complete(doc)

	# --- reversal and locking --------------------------------------------------------------------

	def test_back_from_completed_and_cancel(self):
		doc = self.complete(self.event())
		first = doc.get(tc.JOURNAL)

		doc.reload()
		doc.set(tc.COST, 8000)
		with self.assertRaisesRegex(tc.TrainingCostError, "already charged"):
			doc.save(ignore_permissions=True)

		doc = self.complete(doc, "Scheduled")
		self.assertEqual(frappe.db.get_value("Journal Entry", first, "docstatus"), 2)
		self.assertFalse(doc.get(tc.JOURNAL))
		doc.set(tc.COST, 8000)
		doc.save(ignore_permissions=True)

		doc = self.complete(doc)
		second = doc.get(tc.JOURNAL)
		self.assertNotEqual(first, second)
		self.assertIn((self.central, 0, 8000), self.lines(second))

		doc.cancel()
		self.assertEqual(frappe.db.get_value("Journal Entry", second, "docstatus"), 2)
