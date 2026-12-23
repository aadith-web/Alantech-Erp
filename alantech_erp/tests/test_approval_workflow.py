# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Band and transition generation from the workflow's approval steps (setup/approval_workflow.py).

Pure logic, no database. Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_approval_workflow
"""

import unittest

from alantech_erp.setup.approval_workflow import band_of, build, segments

PO_ROWS = [
	{"step_no": 1, "band_from": 0, "band_to": 0, "workflow_state": "Pending Operations Approval",
	 "approver_role": "Operations Manager Approver", "picked_field": "alt_ops_manager", "acting_field": "alt_level_1_user"},
	{"step_no": 2, "band_from": 10000, "band_to": 0, "workflow_state": "Pending Finance Approval",
	 "approver_role": "Finance Manager Approver", "picked_field": None, "acting_field": None},
	{"step_no": 3, "band_from": 150000, "band_to": 0, "workflow_state": "Pending Managing Director Approval",
	 "approver_role": "Managing Director Approver", "picked_field": None, "acting_field": None},
]


class TestApprovalBands(unittest.TestCase):
	def test_bands_follow_the_limits(self):
		self.assertEqual(segments(PO_ROWS), [(0.0, 10000.0), (10000.0, 150000.0), (150000.0, None)])

	def test_amount_edges(self):
		self.assertEqual(band_of(PO_ROWS, 0), 1)
		self.assertEqual(band_of(PO_ROWS, 10000), 1)  # exactly 10,000 is band 1
		self.assertEqual(band_of(PO_ROWS, 10001), 2)
		self.assertEqual(band_of(PO_ROWS, 150000), 2)  # exactly 1,50,000 is band 2
		self.assertEqual(band_of(PO_ROWS, 150001), 3)


class TestGeneratedWorkflow(unittest.TestCase):
	def setUp(self):
		self.states, self.transitions = build(PO_ROWS, "Purchase User")

	def _find(self, state, action, next_state):
		return [t for t in self.transitions if t["state"] == state and t["action"] == action and t["next_state"] == next_state]

	def test_submit_goes_to_first_step(self):
		[submit] = [t for t in self.transitions if t["action"] == "Submit for Approval"]
		self.assertEqual(submit["next_state"], "Pending Operations Approval")
		self.assertEqual(submit["allowed"], "Purchase User")

	def test_operations_approve_by_band(self):
		[to_approved] = self._find("Pending Operations Approval", "Approve", "Approved")
		[to_finance] = self._find("Pending Operations Approval", "Approve", "Pending Finance Approval")
		self.assertIn("doc.alt_approval_band == 1", to_approved["condition"])
		self.assertIn("doc.alt_approval_band in (2, 3)", to_finance["condition"])
		self.assertIn("frappe.session.user == doc.alt_level_1_user", to_approved["condition"])

	def test_finance_then_managing_director_above_band_two(self):
		[to_approved] = self._find("Pending Finance Approval", "Approve", "Approved")
		[to_md] = self._find("Pending Finance Approval", "Approve", "Pending Managing Director Approval")
		self.assertIn("doc.alt_approval_band == 2", to_approved["condition"])
		self.assertIn("doc.alt_approval_band == 3", to_md["condition"])

	def test_reject_and_resubmit(self):
		self.assertTrue(self._find("Pending Finance Approval", "Reject", "Rejected"))
		[resubmit] = self._find("Rejected", "Resubmit", "Pending Operations Approval")
		self.assertEqual(resubmit["allowed"], "Purchase User")

	def test_approved_submits_the_document(self):
		approved = [s for s in self.states if s[0] == "Approved"]
		self.assertEqual(approved[0][1], "1")


if __name__ == "__main__":
	unittest.main()


class TestAllLevelsRole(unittest.TestCase):
	def test_empty_role_changes_nothing(self):
		self.assertEqual(build(PO_ROWS, "Purchase User"), build(PO_ROWS, "Purchase User", full_role=None))

	def test_approves_from_every_pending_state(self):
		_states, transitions = build(PO_ROWS, "Purchase User", full_role="General Manager")
		mine = [t for t in transitions if t["allowed"] == "General Manager"]
		pending = {r["workflow_state"] for r in PO_ROWS}
		self.assertEqual({t["state"] for t in mine if t["action"] == "Approve All Levels"}, pending)
		self.assertEqual({t["next_state"] for t in mine if t["action"] == "Approve All Levels"}, {"Approved"})
		self.assertEqual({t["state"] for t in mine if t["action"] == "Reject"}, pending)
		self.assertFalse(any(t["self_approval"] for t in mine))
