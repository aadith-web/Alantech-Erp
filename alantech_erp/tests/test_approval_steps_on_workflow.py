# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Approval Steps table on the Workflow (setup/approval_workflow.py): saving the workflow rebuilds its
states and transitions, migrate keeps the steps, and the routing reads them.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_approval_steps_on_workflow
"""

import json

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

from alantech_erp.sales.approval_routing import default_steps, flows
from alantech_erp.setup.approval_workflow import STEPS_FIELD, SUBMITTER_FIELD, band_of, flow_rows, sync_workflow

NAME = "ALT Purchase Order Approval"


class TestApprovalStepsOnWorkflow(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.workflow = frappe.get_doc("Workflow", NAME)
		submitter, rows = default_steps("Purchase Order")
		self.workflow.set(SUBMITTER_FIELD, submitter)
		self.workflow.set(STEPS_FIELD, rows)
		self.workflow.save()

	def tearDown(self):
		frappe.db.rollback()

	def _next_states(self, state):
		return {t.next_state for t in self.workflow.transitions if t.state == state and t.action == "Approve"}

	def test_removed_step_leaves_the_workflow_and_the_routing(self):
		self.assertIn("Pending Managing Director Approval", self._next_states("Pending Finance Approval"))
		self.workflow.set(STEPS_FIELD, self.workflow.get(STEPS_FIELD)[:2])
		self.workflow.save()
		self.assertEqual(self._next_states("Pending Finance Approval"), {"Approved"})
		self.assertNotIn("Pending Managing Director Approval", [s.state for s in self.workflow.states])
		self.assertNotIn("Pending Managing Director Approval", flows()["Purchase Order"])

	def test_changed_limit_applies_and_survives_migrate(self):
		self.workflow.get(STEPS_FIELD)[1].band_from = 25000
		self.workflow.save()
		sync_workflow("Purchase Order")
		self.assertEqual(band_of(flow_rows("Purchase Order"), 20000), 1)
		self.assertEqual(band_of(flow_rows("Purchase Order"), 25001), 2)

	def test_state_settings_are_kept(self):
		self.workflow.states[1].message = "Check the supplier"
		self.workflow.save()
		self.workflow.reload()
		self.assertEqual(self.workflow.states[1].message, "Check the supplier")

	def test_wrong_steps_are_refused(self):
		self.workflow.get(STEPS_FIELD)[1].band_to = 5000  # below Above (10,000)
		self.assertRaises(frappe.ValidationError, self.workflow.save)
		self.workflow.reload()
		self.workflow.set(STEPS_FIELD, [])
		self.assertRaises(frappe.ValidationError, self.workflow.save)

	def test_switched_off_workflow_stays_off(self):
		self.workflow.is_active = 0
		self.workflow.save()
		sync_workflow("Purchase Order")
		self.assertFalse(frappe.db.get_value("Workflow", NAME, "is_active"))
		self.assertNotIn("Purchase Order", flows())

	def test_generated_workflows_are_not_fixtures(self):
		with open(frappe.get_app_path("alantech_erp", "fixtures", "workflow.json")) as f:
			names = [w["name"] for w in json.load(f)]
		self.assertFalse([n for n in names if n.startswith("ALT ")])
