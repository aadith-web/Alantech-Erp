# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Merit Bonus Rule (ClickUp 14yr2e58rx9): per Appraisal Cycle, the minimum Overall Rating for a merit
bonus and the bonus % of Basic for each rating. Used by Merit Bonus (merit_bonus.py)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from alantech_erp.setup.year_end_appraisal import RATING_BANDS

# best first: Outstanding = 0
RANK = {rating: i for i, (_lowest, rating) in enumerate(RATING_BANDS)}


def meets(rating, minimum):
	return rating in RANK and minimum in RANK and RANK[rating] <= RANK[minimum]


class MeritBonusRule(Document):
	def validate(self):
		seen = set()
		for row in self.rates:
			if row.rating in seen:
				frappe.throw(_("Row {0}: rating {1} is listed more than once.").format(row.idx, frappe.bold(row.rating)),
					title=_("Duplicate Rating"))
			seen.add(row.rating)
			if not 0 < flt(row.bonus_percent) <= 100:
				frappe.throw(_("Row {0}: Bonus % must be more than 0 and at most 100.").format(row.idx), title=_("Invalid Bonus %"))
			if not meets(row.rating, self.minimum_rating):
				frappe.throw(_("Row {0}: {1} is below the Minimum Rating {2}, so it gets no bonus.").format(
					row.idx, frappe.bold(row.rating), frappe.bold(self.minimum_rating)
				), title=_("Below Minimum Rating"))
		missing = [r for r in RANK if meets(r, self.minimum_rating) and r not in seen]
		if missing:
			frappe.throw(_("Add the Bonus % for {0}: every rating from {1} up is eligible.").format(
				", ".join(frappe.bold(m) for m in missing), frappe.bold(self.minimum_rating)
			), title=_("Bonus % Missing"))
		if frappe.db.get_value("Salary Component", self.salary_component, "type") != "Earning":
			frappe.throw(_("Salary Component {0} must be an Earning.").format(frappe.bold(self.salary_component)))

	def bonus_percent(self, rating):
		return next((flt(r.bonus_percent) for r in self.rates if r.rating == rating), 0)
