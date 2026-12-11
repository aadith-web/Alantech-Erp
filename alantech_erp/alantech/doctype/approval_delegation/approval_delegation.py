# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from alantech_erp.sales.approval_routing import flows, sync_covers


class ApprovalDelegation(Document):
	def validate(self):
		if self.to_date and getdate(self.from_date) > getdate(self.to_date):
			frappe.throw(_("From Date cannot be after To Date."), title=_("Invalid Dates"))
		if self.manager == self.delegate:
			frappe.throw(_("Pick someone else to cover the approvals."), title=_("Invalid Cover"))

		# the cover person must hold the approver role(s) in scope
		roles = self._scope_roles()
		manager_roles = set(frappe.get_roles(self.manager)) & roles
		if not manager_roles:
			frappe.throw(
				_("{0} is not an approver for this scope.").format(frappe.bold(self.manager)),
				title=_("Not an Approver"),
			)
		missing = manager_roles - set(frappe.get_roles(self.delegate))
		if missing:
			frappe.throw(
				_("{0} needs the role {1} to cover these approvals.").format(
					frappe.bold(self.delegate), frappe.bold(_(sorted(missing)[0]))
				),
				title=_("Cover Needs Same Role"),
			)

		if "System Manager" not in frappe.get_roles() and self.manager != frappe.session.user:
			frappe.throw(
				_("You can set up leave cover only for yourself."),
				frappe.PermissionError,
				title=_("Not Allowed"),
			)

	def _scope_roles(self):
		if self.approver_role:
			return {self.approver_role}
		return {
			step["role"]
			for doctype, states in flows().items()
			if not self.document_type or doctype == self.document_type
			for step in states.values()
		}

	def on_update(self):
		sync_covers()  # pending documents follow the new cover at once

	def after_delete(self):
		sync_covers()  # cover removed: the approvals go back to the approver
