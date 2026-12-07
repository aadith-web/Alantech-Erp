# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Balanced Scorecard perspectives and objectives (ClickUp 14yr2e58rx2).

Covered: default perspectives; HR Manager creates a scorecard with perspectives and objectives;
company from the cycle; one scorecard per cycle; perspective / objective rules (unknown or
duplicate perspective, duplicate objective, weights 100% or none); every objective row kept as a
Scorecard Objective (created, updated, deleted with its row or with the scorecard; not taken over
by a copied scorecard); HR Manager only edits, HR User / Employee read; Goal > Scorecard Objective
link (objective must be of the goal's cycle) and an objective in use cannot be removed.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_balanced_scorecard

Nothing is kept: each test runs in a savepoint rolled back after it.
"""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, today

from alantech_erp.setup import balanced_scorecard as setup
from alantech_erp.tests.test_employee_notice_period import make_user


class UnitTestHooks(UnitTestCase):
	def test_hooks(self):
		self.assertEqual(frappe.get_hooks("doctype_js").get("Goal"), ["public/js/goal.js"])
		self.assertIn("alantech_erp.setup.balanced_scorecard.execute", frappe.get_hooks("after_migrate"))
		self.assertIn(
			"alantech_erp.setup.balanced_scorecard.validate_goal",
			frappe.get_hooks("doc_events").get("Goal", {}).get("validate", []),
		)


class IntegrationTestBalancedScorecard(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("bsc_test")
		self.addCleanup(frappe.db.rollback, save_point="bsc_test")
		self.addCleanup(frappe.set_user, "Administrator")
		setup.execute()
		self.company = frappe.db.get_value("Company", {}, "name")
		self.cycle = self.make_cycle()

	def make_cycle(self):
		return frappe.get_doc({
			"doctype": "Appraisal Cycle",
			"cycle_name": f"_Test BSC Cycle {frappe.generate_hash(length=6)}",
			"company": self.company,
			"start_date": today(),
			"end_date": add_days(today(), 364),
			"kra_evaluation_method": "Manual Rating",
		}).insert(ignore_permissions=True).name

	def make_scorecard(self, cycle=None, **changes):
		doc = frappe.get_doc({
			"doctype": "Balanced Scorecard",
			"scorecard_name": f"_Test BSC {frappe.generate_hash(length=6)}",
			"appraisal_cycle": cycle or self.cycle,
			"perspectives": [
				{"perspective": "Financial", "weight": 40},
				{"perspective": "Customer", "weight": 30},
				{"perspective": "Internal Process", "weight": 20},
				{"perspective": "Learning & Growth", "weight": 10},
			],
			"objectives": [
				{"perspective": "Financial", "objective": "Grow revenue"},
				{"perspective": "Financial", "objective": "Reduce cost"},
				{"perspective": "Customer", "objective": "Improve satisfaction"},
				{"perspective": "Learning & Growth", "objective": "Train staff"},
			],
		})
		doc.update(changes)
		return doc

	def objectives_of(self, scorecard):
		return frappe.get_all(
			"Scorecard Objective", filters={"balanced_scorecard": scorecard},
			fields=["name", "objective", "perspective", "appraisal_cycle", "company"], order_by="objective",
		)

	# --- setup -----------------------------------------------------------------------------------

	def test_default_perspectives(self):
		for name in setup.DEFAULT_PERSPECTIVES:
			self.assertTrue(frappe.db.exists("Scorecard Perspective", name))
		self.assertTrue(frappe.get_meta("Goal").has_field("alt_scorecard_objective"))

	# --- create ----------------------------------------------------------------------------------

	def test_hr_manager_creates_scorecard_and_objectives(self):
		frappe.set_user(make_user("_test-bsc-hrm@example.com", ["HR Manager"]))
		doc = self.make_scorecard().insert()
		self.assertEqual(doc.company, self.company)  # from the cycle

		objectives = self.objectives_of(doc.name)
		self.assertEqual(
			[(o.objective, o.perspective) for o in objectives],
			[("Grow revenue", "Financial"), ("Improve satisfaction", "Customer"),
			 ("Reduce cost", "Financial"), ("Train staff", "Learning & Growth")],
		)
		self.assertTrue(all(o.appraisal_cycle == self.cycle and o.company == self.company for o in objectives))
		doc.reload()
		self.assertEqual({r.scorecard_objective for r in doc.objectives}, {o.name for o in objectives})

	def test_one_scorecard_per_cycle(self):
		self.make_scorecard().insert()
		with self.assertRaisesRegex(frappe.ValidationError, "already has a Balanced Scorecard"):
			self.make_scorecard().insert()

	# --- rules -----------------------------------------------------------------------------------

	def test_objective_perspective_must_be_listed(self):
		doc = self.make_scorecard()
		doc.append("objectives", {"perspective": "Internal Process", "objective": "x"})
		doc.perspectives = [p for p in doc.perspectives if p.perspective != "Internal Process"]
		for p in doc.perspectives:
			p.weight = 0
		with self.assertRaisesRegex(frappe.ValidationError, "not in the Perspectives table"):
			doc.insert()

	def test_duplicate_perspective_or_objective(self):
		doc = self.make_scorecard()
		doc.append("perspectives", {"perspective": "Customer"})
		with self.assertRaisesRegex(frappe.ValidationError, "listed more than once"):
			doc.insert()

		doc = self.make_scorecard()
		doc.append("objectives", {"perspective": "Financial", "objective": " grow REVENUE "})
		with self.assertRaisesRegex(frappe.ValidationError, "listed more than once under"):
			doc.insert()

		# the same objective under another perspective is fine
		doc = self.make_scorecard()
		doc.append("objectives", {"perspective": "Customer", "objective": "Reduce cost"})
		doc.insert()

	def test_perspectives_required(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_scorecard(perspectives=[], objectives=[]).insert()

	def test_weights_100_or_none(self):
		doc = self.make_scorecard()
		doc.perspectives[0].weight = 50
		with self.assertRaisesRegex(frappe.ValidationError, "must add up to 100"):
			doc.insert()

		doc = self.make_scorecard()
		for p in doc.perspectives:
			p.weight = 0
		doc.insert()

	# --- sync ------------------------------------------------------------------------------------

	def test_edit_and_remove_rows_sync_objectives(self):
		doc = self.make_scorecard().insert()
		grow = next(r for r in doc.objectives if r.objective == "Grow revenue")
		grow_name = grow.scorecard_objective
		grow.objective = "Grow revenue by 10%"
		doc.objectives = [r for r in doc.objectives if r.objective != "Train staff"]
		doc.append("objectives", {"perspective": "Internal Process", "objective": "On-time delivery"})
		doc.save()

		names = {o.objective: o.name for o in self.objectives_of(doc.name)}
		self.assertEqual(set(names), {"Grow revenue by 10%", "Reduce cost", "Improve satisfaction", "On-time delivery"})
		self.assertEqual(names["Grow revenue by 10%"], grow_name)  # same record, renamed objective

	def test_delete_scorecard_deletes_objectives(self):
		doc = self.make_scorecard().insert()
		doc.delete()
		self.assertFalse(self.objectives_of(doc.name))

	def test_copy_does_not_take_over_objectives(self):
		doc = self.make_scorecard().insert()
		copy = frappe.copy_doc(doc)
		for row in copy.objectives:  # as if no_copy were ignored
			row.scorecard_objective = doc.objectives[0].scorecard_objective
		copy.scorecard_name = "_Test BSC copy"
		copy.appraisal_cycle = self.make_cycle()
		copy.insert()
		self.assertEqual(len(self.objectives_of(doc.name)), 4)
		self.assertEqual(len(self.objectives_of(copy.name)), 4)

	# --- permissions -----------------------------------------------------------------------------

	def test_only_hr_manager_edits(self):
		doc = self.make_scorecard().insert()
		objective = doc.objectives[0].scorecard_objective
		# HRMS drops the Employee role from a user with no Employee record
		employee = frappe.db.get_value("Employee", {"status": "Active", "user_id": ("is", "not set")}, "name")
		for role in ("HR User", "Employee"):
			frappe.set_user(make_user(
				f"_test-bsc-{role.split()[0].lower()}@example.com", [role],
				employee=employee if role == "Employee" else None,
			))
			for doctype, name in (("Balanced Scorecard", doc.name), ("Scorecard Perspective", "Financial"),
								  ("Scorecard Objective", objective)):
				self.assertTrue(frappe.has_permission(doctype, "read", name), (role, doctype))
				self.assertFalse(frappe.has_permission(doctype, "write", name), (role, doctype))
				self.assertFalse(frappe.has_permission(doctype, "create"), (role, doctype))
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc("Balanced Scorecard", doc.name).save()

		frappe.set_user(make_user("_test-bsc-hrm@example.com", ["HR Manager"]))
		self.assertTrue(frappe.has_permission("Balanced Scorecard", "write", doc.name))
		self.assertTrue(frappe.has_permission("Scorecard Perspective", "create"))
		self.assertFalse(frappe.has_permission("Scorecard Objective", "write", objective))  # edited via the scorecard

	# --- Goal link -------------------------------------------------------------------------------

	def make_goal(self, objective, cycle=None):
		employee = frappe.db.get_value("Employee", {"status": "Active", "company": self.company}, "name")
		return frappe.get_doc({
			"doctype": "Goal",
			"goal_name": "_Test BSC goal",
			"employee": employee,
			"appraisal_cycle": cycle or self.cycle,
			"start_date": today(),
			"alt_scorecard_objective": objective,
			"alt_target": "Revenue 5 M",  # required since ClickUp 14yr2e58rx3
			"alt_weight": 50,
		})

	def test_goal_links_objective_of_its_cycle(self):
		doc = self.make_scorecard().insert()
		objective = doc.objectives[0].scorecard_objective
		goal = self.make_goal(objective).insert(ignore_permissions=True)
		self.assertEqual(goal.alt_scorecard_objective, objective)

		with self.assertRaisesRegex(frappe.ValidationError, "belongs to Appraisal Cycle"):
			self.make_goal(objective, cycle=self.make_cycle()).insert(ignore_permissions=True)

	def test_objective_in_use_cannot_be_removed(self):
		doc = self.make_scorecard().insert()
		self.make_goal(doc.objectives[0].scorecard_objective).insert(ignore_permissions=True)
		doc.reload()
		doc.objectives = doc.objectives[1:]
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be removed"):
			doc.save()
