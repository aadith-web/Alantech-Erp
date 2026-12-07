# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Balanced Scorecard: the perspectives (Financial, Customer, Internal Process, Learning & Growth ...)
and the objectives under each one, for an Appraisal Cycle (ClickUp 14yr2e58rx2, parent 14yr2e58rx1).

* Frappe has no child table inside a child table, so the form has two tables: Perspectives, and
  Objectives where each row names one of those perspectives.
* Every objective row is kept as a Scorecard Objective record (created / updated / deleted on save),
  because a Link field cannot point at a child row. Goal > Scorecard Objective links to it
  (setup/balanced_scorecard.py); the KPI weights and targets come in ClickUp 14yr2e58rx3.
* One scorecard per Appraisal Cycle; Company comes from the cycle.
* Only HR Manager (and System Manager) create or edit; HR User and Employee read.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class BalancedScorecard(Document):
	def validate(self):
		self.validate_one_per_cycle()
		self.validate_perspectives()
		self.validate_objectives()

	def on_update(self):
		self.sync_objectives()

	def on_trash(self):
		# before Frappe's link check on this scorecard: its objectives link back to it. Unlink this
		# scorecard's own rows first, so only Goals / KRAs using an objective block the delete.
		frappe.db.set_value(
			"Balanced Scorecard Objective", {"parent": self.name, "parenttype": self.doctype},
			"scorecard_objective", None, update_modified=False,
		)
		for name in frappe.get_all("Scorecard Objective", filters={"balanced_scorecard": self.name}, pluck="name"):
			delete_objective(name)

	def validate_one_per_cycle(self):
		other = frappe.db.get_value(
			"Balanced Scorecard", {"appraisal_cycle": self.appraisal_cycle, "name": ("!=", self.name)}
		)
		if other:
			frappe.throw(
				_("Appraisal Cycle {0} already has a Balanced Scorecard: {1}.").format(
					frappe.bold(self.appraisal_cycle), frappe.bold(other)
				),
				title=_("Duplicate Scorecard"),
			)

	def validate_perspectives(self):
		if not self.perspectives:
			frappe.throw(_("Add at least one perspective."), title=_("Perspectives Missing"))

		seen = set()
		for row in self.perspectives:
			if row.perspective in seen:
				frappe.throw(
					_("Row {0}: perspective {1} is listed more than once.").format(row.idx, frappe.bold(row.perspective)),
					title=_("Duplicate Perspective"),
				)
			seen.add(row.perspective)
			if flt(row.weight) < 0:
				frappe.throw(_("Row {0}: weight cannot be negative.").format(row.idx), title=_("Invalid Weight"))

		total = sum(flt(row.weight) for row in self.perspectives)
		if total and abs(total - 100) > 0.001:
			frappe.throw(
				_("Perspective weights add up to {0}%. They must add up to 100% (or leave all of them empty).").format(
					flt(total, 2)
				),
				title=_("Invalid Weights"),
			)

	def validate_objectives(self):
		perspectives = {row.perspective for row in self.perspectives}
		seen = set()
		for row in self.objectives:
			row.objective = (row.objective or "").strip()
			if row.perspective not in perspectives:
				frappe.throw(
					_("Objectives row {0}: perspective {1} is not in the Perspectives table.").format(
						row.idx, frappe.bold(row.perspective)
					),
					title=_("Unknown Perspective"),
				)
			key = (row.perspective, row.objective.casefold())
			if key in seen:
				frappe.throw(
					_("Objectives row {0}: {1} is listed more than once under {2}.").format(
						row.idx, frappe.bold(row.objective), frappe.bold(row.perspective)
					),
					title=_("Duplicate Objective"),
				)
			seen.add(key)
			# a copied scorecard (or a hand-edited row) must not take over another scorecard's objective
			if row.scorecard_objective and (
				frappe.db.get_value("Scorecard Objective", row.scorecard_objective, "balanced_scorecard") != self.name
			):
				row.scorecard_objective = None

	def sync_objectives(self):
		"""Create / update a Scorecard Objective for every objective row; delete the ones whose row
		was removed (refused while a Goal or KRA still links to it)."""
		keep = set()
		for row in self.objectives:
			values = {
				"objective": row.objective,
				"perspective": row.perspective,
				"description": row.description,
				"balanced_scorecard": self.name,
				"appraisal_cycle": self.appraisal_cycle,
				"company": self.company,
			}
			if row.scorecard_objective:
				objective = frappe.get_doc("Scorecard Objective", row.scorecard_objective)
				objective.update(values)
				objective.save(ignore_permissions=True)
			else:
				objective = frappe.get_doc({"doctype": "Scorecard Objective", **values})
				objective.insert(ignore_permissions=True)
				row.db_set("scorecard_objective", objective.name, update_modified=False)
			keep.add(objective.name)

		for name in frappe.get_all(
			"Scorecard Objective", filters={"balanced_scorecard": self.name, "name": ("not in", list(keep) or [""])},
			pluck="name",
		):
			delete_objective(name)


def delete_objective(name):
	try:
		frappe.delete_doc("Scorecard Objective", name, ignore_permissions=True)
	except frappe.LinkExistsError:
		frappe.clear_last_message()
		objective = frappe.db.get_value("Scorecard Objective", name, "objective")
		frappe.throw(
			_("Objective {0} cannot be removed: a Goal or KRA is linked to it. Remove that link first.").format(
				frappe.bold(objective)
			),
			title=_("Objective In Use"),
		)
