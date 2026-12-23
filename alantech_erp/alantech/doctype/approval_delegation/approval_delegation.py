# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""An approver hands their approvals to another user for a period (Effective From / To).

On those dates a document sent to the approver goes to the delegate instead, and pending ones move to
the delegate; when the period ends they go back (sales/approval_routing.py). Any approver sets up
their own; System Manager can do it for anyone.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, formatdate, getdate

from alantech_erp.sales.approval_routing import flows, sync_covers

DOCTYPE = "Approval Delegation"


def scope_roles(document_type=None, approver_role=None):
	"""Approver roles covered by a delegation with this document type and role (blank = all)."""
	roles = {
		step["role"]
		for doctype, states in flows().items()
		if not document_type or doctype == document_type
		for step in states.values()
	}
	return roles & {approver_role} if approver_role else roles


class ApprovalDelegation(Document):
	def before_validate(self):
		if not self.manager:
			self.manager = frappe.session.user

	def validate(self):
		if self.manager != frappe.session.user and not _is_admin():
			frappe.throw(
				_("You can delegate only your own approvals."), frappe.PermissionError, title=_("Not Allowed")
			)
		if self.to_date and getdate(self.from_date) > getdate(self.to_date):
			frappe.throw(_("Effective From cannot be after Effective To."), title=_("Invalid Dates"))
		if self.manager == self.delegate:
			frappe.throw(_("Pick someone else to delegate to."), title=_("Invalid Delegate"))
		self.check_roles()
		self.check_overlap()

	def check_roles(self):
		"""The delegate must hold the approver role(s) in scope: the workflow needs them to approve."""
		manager_roles = set(frappe.get_roles(self.manager)) & scope_roles(self.document_type, self.approver_role)
		if not manager_roles:
			frappe.throw(
				_("{0} is not an approver for this scope.").format(frappe.bold(self.manager)),
				title=_("Not an Approver"),
			)
		if not frappe.db.get_value("User", self.delegate, "enabled"):
			frappe.throw(_("{0} is disabled and cannot approve.").format(frappe.bold(self.delegate)), title=_("Not Active"))
		missing = manager_roles - set(frappe.get_roles(self.delegate))
		if missing:
			frappe.throw(
				_("{0} needs the role {1} to take these approvals.").format(
					frappe.bold(self.delegate), frappe.bold(_(sorted(missing)[0]))
				),
				title=_("Delegate Needs Same Role"),
			)

	def check_overlap(self):
		"""One delegate at a time for the same approver and scope."""
		if not self.enabled:
			return
		for row in frappe.get_all(
			DOCTYPE,
			filters={"manager": self.manager, "enabled": 1, "name": ["!=", self.name or ""]},
			fields=["delegate", "document_type", "approver_role", "from_date", "to_date"],
		):
			same_scope = (row.document_type or "") == (self.document_type or "") and (row.approver_role or "") == (
				self.approver_role or ""
			)
			starts_before_other_ends = not row.to_date or getdate(self.from_date) <= getdate(row.to_date)
			ends_after_other_starts = not self.to_date or getdate(self.to_date) >= getdate(row.from_date)
			if same_scope and starts_before_other_ends and ends_after_other_starts:
				frappe.throw(
					_("These approvals are already delegated to {0} from {1} to {2}. Change or disable that delegation first.").format(
						frappe.bold(frappe.utils.get_fullname(row.delegate)),
						formatdate(row.from_date),
						formatdate(row.to_date) if row.to_date else _("further notice"),
					),
					title=_("Already Delegated"),
				)

	def on_update(self):
		sync_covers()  # pending documents follow the delegation at once

	def after_delete(self):
		sync_covers()  # delegation removed: the approvals go back to the approver


# --------------------------------------------------------------------------- permissions (hooks.py)
def _is_admin(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or "System Manager" in frappe.get_roles(user)


def get_permission_query_conditions(user=None):
	"""Own delegations, and those given to the user."""
	user = user or frappe.session.user
	if _is_admin(user):
		return ""
	value = frappe.db.escape(user)
	return f"(`tabApproval Delegation`.manager = {value} or `tabApproval Delegation`.delegate = {value})"


def has_permission(doc, ptype=None, user=None):
	"""The approver manages their own delegations; the delegate can read them."""
	user = user or frappe.session.user
	if _is_admin(user) or doc.is_new():
		return True
	# the saved values, not the ones being saved: nobody takes over a delegation by changing the approver
	saved = frappe.db.get_value(DOCTYPE, doc.name, ["manager", "delegate"], as_dict=True)
	if not saved or saved.manager == user:
		return True
	return saved.delegate == user and ptype in ("read", "select", "print", "report")


# --------------------------------------------------------------------------- link queries
@frappe.whitelist()
def user_query(doctype, txt, searchfield, start, page_len, filters=None):
	"""Without `manager`: users who approve something. With `manager`: users who hold every approver
	role the manager has in this scope, so the delegate picker offers only people who can approve."""
	filters = frappe._dict(filters or {})
	roles = scope_roles(filters.document_type, filters.approver_role)
	needed = 1
	if filters.manager:
		roles &= set(frappe.get_roles(filters.manager))
		needed = len(roles)
	if not roles:
		return []
	return frappe.db.sql(
		"""
		select u.name, concat_ws(' ', u.first_name, u.last_name)
		from `tabUser` u
		where u.enabled = 1
			and u.user_type = 'System User'
			and u.name not in ('Administrator', 'Guest', %(manager)s)
			and (select count(distinct hr.role) from `tabHas Role` hr
				where hr.parent = u.name and hr.parenttype = 'User' and hr.role in %(roles)s) >= %(needed)s
			and (u.name like %(txt)s or concat_ws(' ', u.first_name, u.last_name) like %(txt)s)
		order by u.first_name, u.last_name
		limit %(start)s, %(page_len)s
		""",
		{
			"manager": cstr(filters.manager),
			"roles": tuple(roles),
			"needed": needed,
			"txt": f"%{cstr(txt)}%",
			"start": cint(start),
			"page_len": cint(page_len) or 20,
		},
	)


@frappe.whitelist()
def document_types():
	"""Document types with approval steps, for the Document Type picker."""
	return sorted(flows())
