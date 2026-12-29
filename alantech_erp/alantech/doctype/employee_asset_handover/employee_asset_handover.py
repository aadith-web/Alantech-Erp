"""Employee Asset Handover: one simple form for HR to issue assets to an employee or take them back.

On submit it creates and submits the standard ERPNext Asset Movement (Issue / Receipt), so the
Asset's Custodian and Location stay correct and the Full and Final Statement sees the right
assets. On a Receipt, assets marked Damaged during inspection get an Asset Repair (Pending),
which is where damage is tracked and reported (Responsible Employee is a custom field on it).

Quantity (ClickUp 14yr2e58hbm): each row has a Quantity, and the asset picker and the row show the
Available Qty.
- Single asset (Asset Quantity 1): as above (Custodian, Asset Movement); Quantity is always 1.
- Grouped asset (Asset Quantity above 1, e.g. 5 Mobiles in one Asset record): ERPNext allows one
  Custodian per Asset, so the quantities are tracked by the submitted handovers instead (agreed with
  HR; no Split Asset, no accounting entries). Available = Asset Quantity - issued and not returned;
  an employee holds Issue qty - Receipt qty. No Asset Movement for these rows; cancelling a handover
  gives the quantity back (refused when that would make a holding negative).
- Issue: Quantity up to the Available Qty; Receipt: up to what the employee holds.
- The employee's assets (Receipt, Employee form, exit alerts, Employee Asset Holdings) include the
  grouped holdings with their quantity.

Return To Location per asset (ClickUp 14yr2e58hwg): on a Receipt each row has its own Return To
Location (filled with the asset's Current Location when the asset is picked, editable), so assets of
one receipt can go to different locations; required for every row of a Receipt, cleared on an Issue.
The Asset Movement moves each single asset to its row's location. Replaces the form-level field
(patches/v16/handover_return_location_per_row.py copied it to the rows of existing receipts).

Condition per asset (ClickUp 14yr2e58jx0): every row of every handover has a Condition, Good or
Damaged (default Good), not only a Receipt with "Inspect Assets on Return" ticked. Damaged needs the
Damage Details. Issue: the condition the asset was handed over in (recorded only). Receipt: a Damaged
asset gets an Asset Repair (Pending) on submit, with or without the inspection tick; the tick only adds
Inspected By / Date / Remarks.

Total Assets (ClickUp 14yr2e58jwz): the number of assets (rows with an asset), kept on the form and
shown as a column in the list (patches/v16/handover_total_assets_count.py filled it on existing handovers).

Warranty (ClickUp 14yr2e58k7e): each row shows the Asset's Warranty and Warranty Expiry (custom fields
on Asset, setup/asset_handover.py) as soon as the asset is picked; issuing an asset whose warranty
has expired is allowed but warned. The handover's Date is labelled Handover Date.

Assets table on a new form (ClickUp 14yr2e58jwx): not marked mandatory (an empty mandatory table has a
red border that looks like an error); a new Issue starts with one empty row to fill; saving without
an asset is refused on the server: "Add at least one asset in the Assets table."

Return requests (ClickUp 14yr2e58th7): an approved Asset Request (Return) is received with a Receipt
made from it (Asset Request field), carrying HR's inspection; see setup/asset_request_return.py.

Salary deduction for damage (ClickUp 14yr2e58x82): a Damaged row of a Receipt has Recover From Salary
(ticked by default) and Deduction Amount (filled with the asset's value after depreciation, editable;
above zero). On submit, after the Asset Repair, each ticked row gets an Asset Salary Deduction
(Damaged), created and submitted (agreed: automatic, not a draft), which creates the Additional Salary.
Cancelling the Receipt cancels them, refused once a submitted Salary Slip has deducted one. Other rows
keep neither field. See asset_salary_deduction.py (also for Missing assets).

Left / relieved employees (ClickUp 14yr2e595dm, https://app.clickup.com/t/1300450000005275/14yr2e595dm):
an Issue is refused once the Relieving Date has come, even before the status is Left. A Receipt always
goes through: a relieved employee's deduction is dated on the Relieving Date while their final salary
slip is unprocessed, else on the next unprocessed payroll date, even years after they left (ClickUp
14yr2e595ga); when payroll cannot take it at all (no Salary Structure Assignment...), the return and its
Asset Repair still happen, the deduction is left out and HR is told to recover the amount in the Full
and Final Statement.

ClickUp 14yr2e595ga: no Issue until the employee's payroll fields and Salary Structure Assignment are in
place ("Cannot issue - Payroll / Salary Structure not completed", setup/issue_payroll_check.py).

Employees (user request 2026-12-28): an employee can add a handover for themselves. It stays a draft,
HR is notified, and HR checks and submits it. The inspection and the salary deduction are HR's.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, escape_html, flt, formatdate, get_datetime, get_link_to_form, getdate, nowdate

from hrms.hr.utils import notify_hr

from alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction import (
	asset_value,
	check_not_deducted,
	make_from_handover,
)
from alantech_erp.setup.asset_request_return import repair_of_request, request_repair
from alantech_erp.setup.issue_payroll_check import check_payroll_completed
from alantech_erp.setup.asset_request_return import validate_handover as validate_asset_request

ISSUE, RECEIPT = "Issue", "Receipt"
GOOD, DAMAGED = "Good", "Damaged"
CLOSED_ASSET_STATUSES = ("Sold", "Scrapped")
DOCTYPE = "Employee Asset Handover"
HANDOVER_ROLES = {"System Manager", "HR Manager", "HR User"}


def warranty_expired(expiry, on=None):
	return bool(expiry) and getdate(expiry) < getdate(on or nowdate())


def total_assets(rows):
	return sum(1 for r in rows or [] if r.get("asset"))


def check_can_receive_asset(employee, date=None, employee_name=None):
	"""Refuse an asset Issue to an employee who has left: status not Active, or a Relieving Date that has
	come (or is before the Issue date). Used by the handover, the Asset Request (Issue) and every Asset
	Movement of purpose Issue, so no path can hand out an asset to a Left employee (ClickUp 14yr2e595dm)."""
	emp = frappe.db.get_value("Employee", employee, ["status", "relieving_date"], as_dict=True) or {}
	who = frappe.bold(employee_name or employee)
	# a Relieving Date that has come (or is before this Issue) counts as Left even while the status is
	# still Active (the hourly exit job has not run yet)
	on = max(getdate(nowdate()), getdate(date or nowdate()))
	if emp.get("relieving_date") and getdate(emp.relieving_date) <= on:
		frappe.throw(_("Cannot assign asset to Left / Relieved Employee: {0} was relieved on {1}.").format(
			who, formatdate(emp.relieving_date)), title=_("Employee Relieved"))
	if emp.get("status") == "Left":
		frappe.throw(_("Cannot assign asset to a Left employee: {0} has left.").format(who), title=_("Employee Relieved"))
	if emp.get("status") != "Active":
		frappe.throw(_("Cannot assign asset to a {0} employee: {1} is {0}.").format(_(emp.get("status")), who),
			title=_("Employee Not Active"))


class EmployeeAssetHandover(Document):
	def validate(self):
		self.restrict_self_service()
		self.validate_employee()
		self.clear_fields_for_type()
		self.validate_items()
		self.validate_inspection()
		validate_asset_request(self)
		self.total_assets = total_assets(self.items)

	def after_insert(self):
		if self.is_self_service():
			notify_hr(self, _("{0} added an asset handover ({1}) for HR to submit").format(
				escape_html(self.employee_name or self.employee), _(self.transaction_type)))

	def on_submit(self):
		self.make_asset_movement()
		if self.transaction_type == RECEIPT:
			self.make_asset_repairs()
			self.make_salary_deductions()

	def before_cancel(self):
		self.check_later_movements()
		self.check_grouped_cancel()
		for doc in self.salary_deductions():
			check_not_deducted(doc)
		# a repair opened by the return request's approval belongs to the request, not to this handover
		submitted = [r.asset_repair for r in self.items
		             if r.asset_repair and not request_repair(r.asset_repair)
		             and frappe.db.get_value("Asset Repair", r.asset_repair, "docstatus") == 1]
		if submitted:
			frappe.throw(_("Cancel the submitted Asset Repair {0} first.").format(
				", ".join(get_link_to_form("Asset Repair", n) for n in submitted)))

	def on_cancel(self):
		# the Asset Movement / Asset Repair created here are removed below, so they must not block the cancel
		self.ignore_linked_doctypes = ("Asset Movement", "Asset Repair", "Asset Salary Deduction")
		self.cancel_salary_deductions()   # before the repairs: a deduction links its repair
		self.remove_draft_repairs()
		self.cancel_asset_movement()

	# --- validation ------------------------------------------------------
	def is_self_service(self):
		"""Saved by an employee, not by HR or by code acting for HR."""
		return not self.flags.ignore_permissions and not _sees_all(frappe.session.user)

	def restrict_self_service(self):
		"""An employee's draft is for themselves, and HR's fields are not taken from the browser."""
		if not self.is_self_service():
			return
		employee = _own_employee(frappe.session.user)
		if not employee or self.employee != employee:
			frappe.throw(_("You can add an asset handover only for yourself."), frappe.PermissionError)
		# employees only return assets. An Issue draft they saved before this rule can still be saved
		if self.transaction_type == ISSUE and (self.is_new() or self.has_value_changed("transaction_type")):
			frappe.throw(_("Only HR can issue assets. Set Type to Receipt to return an asset."), frappe.PermissionError)
		self.asset_request = self.asset_movement = None
		self.inspection_required = 0
		for row in self.items:
			row.asset_repair = row.asset_salary_deduction = None
			row.deduction_amount = 0
			row.recover_from_salary = 0
			if row.asset and self.transaction_type == RECEIPT and row.condition == DAMAGED:
				# as on HR's own form: ticked, with the asset's value; HR can change it before submitting
				row.deduction_amount = flt(asset_value(row.asset, cint(row.qty) or 1))
				row.recover_from_salary = 1 if row.deduction_amount > 0 else 0

	def validate_employee(self):
		if self.transaction_type != ISSUE:
			return
		check_can_receive_asset(self.employee, self.transaction_date, self.employee_name)
		# a damaged asset is deducted from salary, so payroll must be set up first (ClickUp 14yr2e595ga)
		check_payroll_completed(self.employee, self.transaction_date)

	def clear_fields_for_type(self):
		if self.transaction_type == ISSUE:
			self.inspection_required = 0
			for row in self.items:
				row.return_location = None
		if not self.inspection_required:
			self.inspected_by = self.inspection_date = self.inspection_remarks = None
		for row in self.items:
			if not row.asset:
				continue  # an empty row is dropped in validate_items
			# blank until an asset is picked in the form (ClickUp 14yr2e58p0u); filled for API / Data Import rows
			row.condition = row.condition or GOOD
			if not cint(row.qty) and not is_grouped_asset(row.asset):
				row.qty = 1
			if row.condition != DAMAGED:
				row.issue_description = None
			self.set_deduction_fields(row)

	def set_deduction_fields(self, row):
		"""Recover From Salary / Deduction Amount only on a Damaged row of a Receipt (ClickUp 14yr2e58x82)."""
		if self.transaction_type != RECEIPT or row.condition != DAMAGED:
			row.recover_from_salary = 0
		if not cint(row.recover_from_salary):
			row.deduction_amount = 0
		elif not flt(row.deduction_amount):
			row.deduction_amount = asset_value(row.asset, cint(row.qty) or 1)

	def validate_items(self):
		# an empty row left over (e.g. the first row a new Issue starts with) is dropped
		self.set("items", [r for r in self.items if r.asset])
		for idx, row in enumerate(self.items, 1):
			row.idx = idx
		if not self.items:
			frappe.throw(_("Add at least one asset in the Assets table."), title=_("No Assets"))

		seen = set()
		for row in self.items:
			if row.asset in seen:
				frappe.throw(_("Row {0}: Asset {1} is added more than once.").format(row.idx, row.asset))
			seen.add(row.asset)

			asset = frappe.db.get_value("Asset", row.asset,
			                            ["asset_name", "company", "location", "custodian", "status", "docstatus",
			                             "asset_quantity", "alt_warranty", "alt_warranty_expiry_date"],
			                            as_dict=True)
			if not asset:
				frappe.throw(_("Row {0}: Asset {1} does not exist.").format(row.idx, row.asset))
			row.asset_name = asset.asset_name
			row.current_location = asset.location
			row.warranty = asset.alt_warranty
			row.warranty_expiry_date = asset.alt_warranty_expiry_date
			label = f"{row.asset} ({asset.asset_name})"
			if self.transaction_type == ISSUE and warranty_expired(asset.alt_warranty_expiry_date, self.transaction_date):
				frappe.msgprint(_("Row {0}: the warranty of asset {1} expired on {2}.").format(
					row.idx, label, formatdate(asset.alt_warranty_expiry_date)),
					title=_("Warranty Expired"), indicator="orange")
			if self.transaction_type == RECEIPT and not row.return_location:
				frappe.throw(_("Row {0}: select the Return To Location for asset {1}.").format(row.idx, label),
					title=_("Return To Location Missing"))

			if asset.docstatus != 1:
				frappe.throw(_("Row {0}: Asset {1} is not submitted yet.").format(row.idx, label))
			if asset.company != self.company:
				frappe.throw(_("Row {0}: Asset {1} belongs to {2}, but the employee belongs to {3}.").format(
					row.idx, label, asset.company, self.company))
			if asset.status in CLOSED_ASSET_STATUSES:
				frappe.throw(_("Row {0}: Asset {1} is {2}.").format(row.idx, label, _(asset.status)))
			if self.transaction_type == ISSUE and asset.status == "Out of Order":
				frappe.throw(_("Row {0}: Asset {1} is Out of Order (under repair) and cannot be issued.").format(
					row.idx, label))
			repair = unrepaired([row.asset]).get(row.asset) if self.transaction_type == ISSUE else None
			if repair:
				frappe.throw(_("Row {0}: Asset {1} can be issued once its Asset Repair {2} is Completed (Repair Status: {3}).").format(
					row.idx, label, get_link_to_form("Asset Repair", repair.name), _(repair.repair_status)),
					title=_("Repair Not Completed"))

			if is_grouped(asset):
				self.validate_grouped_row(row, asset, label)
				continue

			if cint(row.qty) != 1:
				frappe.throw(_("Row {0}: Asset {1} is a single asset; its Quantity must be 1.").format(row.idx, label))
			row.available_qty = available_qty(row.asset, self.transaction_type, self.employee, asset)
			if self.transaction_type == ISSUE:
				if asset.custodian == self.employee:
					frappe.throw(_("Row {0}: Asset {1} is already with {2}.").format(
						row.idx, label, self.employee_name or self.employee))
				if asset.custodian:
					holder = frappe.db.get_value("Employee", asset.custodian, "employee_name") or asset.custodian
					frappe.throw(_("Row {0}: Asset {1} is currently issued to {2} ({3}). Receive it back first.").format(
						row.idx, label, holder, asset.custodian))
			elif asset.custodian != self.employee:
				frappe.throw(_("Row {0}: Asset {1} is not issued to {2}.").format(
					row.idx, label, self.employee_name or self.employee))

			self.validate_after_last_movement(row, label)

	def validate_grouped_row(self, row, asset, label):
		"""Quantity of a grouped asset against what is available (Issue) or held (Receipt)."""
		qty = cint(row.qty)
		if qty <= 0:
			frappe.throw(_("Row {0}: enter a Quantity above 0 for asset {1}.").format(row.idx, label))
		row.available_qty = available_qty(row.asset, self.transaction_type, self.employee, asset)
		if self.transaction_type == ISSUE:
			if qty > row.available_qty:
				frappe.throw(_("Row {0}: only {1} of asset {2} available (Asset Quantity {3}); you entered {4}.").format(
					row.idx, row.available_qty, label, cint(asset.asset_quantity), qty),
					title=_("Quantity Not Available"))
		elif row.available_qty <= 0:
			frappe.throw(_("Row {0}: Asset {1} is not issued to {2}.").format(
				row.idx, label, self.employee_name or self.employee))
		elif qty > row.available_qty:
			frappe.throw(_("Row {0}: {1} holds only {2} of asset {3}; you entered {4}.").format(
				row.idx, self.employee_name or self.employee, row.available_qty, label, qty),
				title=_("Quantity Not Available"))

	def validate_after_last_movement(self, row, label):
		"""Asset Movement rejects a date earlier than the asset's last movement; say so in plain words."""
		last = frappe.db.get_value(
			"Asset Movement",
			[["Asset Movement Item", "asset", "=", row.asset], ["docstatus", "=", 1]],
			"transaction_date", order_by="transaction_date desc")
		if last and get_datetime(last) > get_datetime(self.transaction_date):
			frappe.throw(_("Row {0}: Asset {1} was last moved on {2}. The Date cannot be earlier than that.").format(
				row.idx, label, frappe.format(last, "Datetime")))

	def validate_inspection(self):
		for row in self.items:
			if row.condition not in (GOOD, DAMAGED):
				frappe.throw(_("Row {0}: select the Condition of asset {1} (Good or Damaged).").format(row.idx, row.asset))
			if row.condition == DAMAGED and not (row.issue_description or "").strip():
				frappe.throw(_("Row {0}: describe the damage of asset {1} in Damage Details.").format(row.idx, row.asset),
					title=_("Damage Details Missing"))
			if cint(row.recover_from_salary) and flt(row.deduction_amount) <= 0:
				frappe.throw(_("Row {0}: enter a Deduction Amount above zero for asset {1}, or untick Recover From Salary.").format(
					row.idx, row.asset), title=_("Deduction Amount Missing"))
		if self.transaction_type == RECEIPT and self.inspection_required:
			self.inspected_by = self.inspected_by or frappe.session.user
			self.inspection_date = self.inspection_date or nowdate()

	# --- submit ----------------------------------------------------------
	def make_asset_movement(self):
		rows = [r for r in self.items if not is_grouped_asset(r.asset)]
		if not rows:  # grouped assets only: tracked by this handover's quantities
			return
		movement = frappe.new_doc("Asset Movement")
		movement.update({
			"company": self.company,
			"purpose": self.transaction_type,
			"transaction_date": self.transaction_date,
			"reference_doctype": self.doctype,
			"reference_name": self.name,
		})
		for row in rows:
			item = {"asset": row.asset, "asset_name": row.asset_name, "company": self.company,
			        "source_location": row.current_location}
			if self.transaction_type == ISSUE:
				item["to_employee"] = self.employee
			else:
				item["from_employee"] = self.employee
				item["target_location"] = row.return_location
			movement.append("assets", item)

		# HR may not have rights on Asset Movement; the handover itself is the permission check
		movement.flags.ignore_permissions = True
		movement.insert()
		movement.submit()
		self.db_set("asset_movement", movement.name)

	def make_asset_repairs(self):
		created = []
		for row in self.items:
			if row.condition != DAMAGED:
				continue
			# approving the return request opened the repair already (ClickUp 14yr2e58th7): link it
			existing = repair_of_request(self.asset_request, row.asset) if self.asset_request else None
			if existing:
				frappe.db.set_value("Asset Repair", existing, "alt_employee_asset_handover", self.name)
				row.db_set("asset_repair", existing)
				continue
			repair = frappe.new_doc("Asset Repair")
			repair.update({
				"asset": row.asset,
				"company": self.company,
				"failure_date": self.transaction_date,
				"repair_status": "Pending",
				"description": _("Reported on return by {0} ({1}) in {2}.").format(
					self.employee_name, self.employee, self.name) + "\n\n" + row.issue_description.strip(),
				"alt_responsible_employee": self.employee,
				"alt_employee_asset_handover": self.name,
			})
			repair.flags.ignore_permissions = True
			repair.insert()   # stays Draft / Pending: the Asset shows as Out of Order until repaired
			row.db_set("asset_repair", repair.name)
			created.append(repair.name)
		if created:
			frappe.msgprint(
				_("Asset Repair created for the damaged assets: {0}").format(
					", ".join(get_link_to_form("Asset Repair", n) for n in created)),
				title=_("Damage Reported"), indicator="orange")

	def make_salary_deductions(self):
		"""Damaged rows with Recover From Salary: Asset Salary Deduction, submitted (ClickUp 14yr2e58x82)."""
		created, skipped = [], []
		for row in self.items:
			if row.condition != DAMAGED or not cint(row.recover_from_salary) or row.asset_salary_deduction:
				continue
			# ClickUp 14yr2e595dm: payroll must never block the return itself. When payroll cannot
			# take the amount (relieved employee whose last payroll is done, no Salary Structure...),
			# the asset is still received and sent to repair; only the deduction is left out.
			frappe.db.savepoint("alt_handover_deduction")
			try:
				doc = make_from_handover(self, row)
			except Exception as e:
				# any payroll failure, not only a ValidationError, must leave the return itself intact: the
				# savepoint undoes only this deduction; the Asset Repair above stays
				frappe.db.rollback(save_point="alt_handover_deduction")
				frappe.clear_last_message()
				if not isinstance(e, frappe.ValidationError):
					frappe.log_error(title=_("Asset Salary Deduction not made"), message=frappe.get_traceback())
				skipped.append((row.asset_name or row.asset, frappe.utils.strip_html(str(e)) or _("payroll error")))
				continue
			row.db_set("asset_salary_deduction", doc.name)
			created.append(doc.name)
		if skipped:
			frappe.msgprint(
				_("The assets are received and sent to Asset Repair, but no salary deduction was made for: {0}. "
				  "Recover the amount in the employee's Full and Final Statement.").format(
					"".join(f"<br>&bull; {frappe.bold(a)}: {r}" for a, r in skipped)),
				title=_("Salary Deduction Not Made"), indicator="orange")
		if created:
			frappe.msgprint(
				_("Salary deduction created for the damaged assets: {0}").format(
					", ".join(get_link_to_form("Asset Salary Deduction", n) for n in created)),
				title=_("Salary Deduction"), indicator="orange")

	# --- cancel ----------------------------------------------------------
	def salary_deductions(self):
		"""This Receipt's deductions that are not cancelled yet."""
		names = [r.asset_salary_deduction for r in self.items if r.asset_salary_deduction]
		if not names:
			return []
		return [frappe.get_doc("Asset Salary Deduction", n)
		        for n in frappe.get_all("Asset Salary Deduction",
		                                filters={"name": ["in", names], "docstatus": ["<", 2]}, pluck="name")]

	def cancel_salary_deductions(self):
		for doc in self.salary_deductions():
			doc.flags.ignore_permissions = True
			doc.flags.ignore_links = True
			if doc.docstatus == 1:
				doc.cancel()   # cancels its Additional Salary
			else:
				frappe.delete_doc(doc.doctype, doc.name, ignore_permissions=True, force=True)

	def check_later_movements(self):
		"""Cancelling an older movement while a newer one exists would put the wrong custodian on the asset."""
		if not self.asset_movement:
			return
		this_date = frappe.db.get_value("Asset Movement", self.asset_movement, "transaction_date")
		for row in self.items:
			if is_grouped_asset(row.asset):
				continue
			later = frappe.db.get_value(
				"Asset Movement",
				[["Asset Movement Item", "asset", "=", row.asset], ["docstatus", "=", 1],
				 ["name", "!=", self.asset_movement], ["transaction_date", ">=", this_date]],
				"name")
			if later:
				frappe.throw(_("Asset {0} has a later movement {1}. Cancel that first.").format(
					row.asset, get_link_to_form("Asset Movement", later)))

	def check_grouped_cancel(self):
		"""Cancelling must not leave a negative holding: an Issue whose units were already received
		back, or a Receipt whose units were issued again."""
		for row in self.items:
			if not is_grouped_asset(row.asset):
				continue
			label = f"{row.asset} ({row.asset_name})"
			qty = cint(row.qty) or 1
			if self.transaction_type == ISSUE:
				held = held_qty(row.asset).get(self.employee, 0)
				if held < qty:
					frappe.throw(_("Asset {0}: {1} of the {2} issued here were already received back. Cancel that Receipt first.").format(
						label, qty - held, qty))
			else:
				free = available_qty(row.asset, ISSUE)
				if free < qty:
					frappe.throw(_("Asset {0}: {1} of the {2} received here were issued again. Cancel that Issue first.").format(
						label, qty - free, qty))

	def remove_draft_repairs(self):
		for row in self.items:
			if row.asset_repair and request_repair(row.asset_repair):
				# the return request's repair stays; only this handover's link goes
				frappe.db.set_value("Asset Repair", row.asset_repair, "alt_employee_asset_handover", None)
				row.db_set("asset_repair", None)
				continue
			if row.asset_repair and frappe.db.get_value("Asset Repair", row.asset_repair, "docstatus") == 0:
				name = row.asset_repair
				row.db_set("asset_repair", None)   # unlink first, or delete_doc refuses
				frappe.delete_doc("Asset Repair", name, ignore_permissions=True)   # resets the Asset status

	def cancel_asset_movement(self):
		if self.asset_movement and frappe.db.get_value("Asset Movement", self.asset_movement, "docstatus") == 1:
			movement = frappe.get_doc("Asset Movement", self.asset_movement)
			movement.flags.ignore_permissions = True
			movement.flags.ignore_links = True
			movement.cancel()   # restores the previous custodian and location on the Asset


# --- quantities (ClickUp 14yr2e58hbm) ---------------------------------------------------
def is_grouped(asset):
	return cint(asset.get("asset_quantity")) > 1


def is_grouped_asset(name):
	return cint(frappe.db.get_value("Asset", name, "asset_quantity")) > 1


def held_qty(asset_names, employee=None):
	"""Grouped assets: quantity held per employee from submitted handovers (Issue - Receipt).
	One asset name -> {employee: qty}; a list -> {(asset, employee): qty}. Only quantities above 0."""
	single = isinstance(asset_names, str)
	names = [asset_names] if single else list(asset_names)
	if not names:
		return {}
	conditions = "and h.employee = %(employee)s" if employee else ""
	rows = frappe.db.sql(
		f"""
		select i.asset, h.employee,
			sum(case when h.transaction_type = 'Issue' then ifnull(nullif(i.qty, 0), 1)
				else -ifnull(nullif(i.qty, 0), 1) end) as qty
		from `tabEmployee Asset Handover Item` i
		join `tabEmployee Asset Handover` h on h.name = i.parent
		where h.docstatus = 1 and i.parenttype = 'Employee Asset Handover' and i.asset in %(names)s {conditions}
		group by i.asset, h.employee
		""",
		{"names": names, "employee": employee},
		as_dict=True,
	)
	if single:
		return {r.employee: cint(r.qty) for r in rows if cint(r.qty) > 0}
	return {(r.asset, r.employee): cint(r.qty) for r in rows if cint(r.qty) > 0}


def unrepaired(names):
	"""{asset: its latest Asset Repair} for the assets whose latest repair (draft or submitted) is not
	Completed: Pending, or Cancelled (the repair was called off, the asset is still damaged). Such an
	asset is not issued until a repair is Completed (user request on ClickUp 14yr2e58th7, 2026-12-01).
	ERPNext's Out of Order covers Pending only."""
	names = [n for n in names or [] if n]
	if not names:
		return {}
	latest = {}
	for r in frappe.get_all("Asset Repair", filters={"asset": ["in", names], "docstatus": ["<", 2]},
	                        fields=["name", "asset", "repair_status"], order_by="creation asc"):
		latest[r.asset] = r
	return {asset: r for asset, r in latest.items() if r.repair_status != "Completed"}


def available_qty(name, transaction_type=ISSUE, employee=None, asset=None):
	"""Issue: quantity not issued to anyone. Receipt: quantity `employee` holds."""
	asset = asset or frappe.db.get_value("Asset", name, ["asset_quantity", "custodian", "status"], as_dict=True)
	if not asset:
		return 0
	if transaction_type == ISSUE and unrepaired([name]):
		return 0
	if is_grouped(asset):
		held = held_qty(name)
		if transaction_type == RECEIPT:
			return held.get(employee, 0)
		return max(cint(asset.asset_quantity) - sum(held.values()), 0)
	if transaction_type == RECEIPT:
		return 1 if employee and asset.custodian == employee else 0
	return 0 if asset.custodian or asset.status == "Out of Order" else 1


@frappe.whitelist()
def get_asset_details(asset, transaction_type=ISSUE, employee=None):
	"""For the row as soon as an asset is picked: name, location, Available Qty, grouped or not."""
	check_own_or_handover_access(employee)
	details = frappe.db.get_value("Asset", asset, ["asset_name", "location", "asset_quantity", "custodian", "status",
	                                               "alt_warranty", "alt_warranty_expiry_date"], as_dict=True)
	if not details:
		return {}
	return {
		"asset_name": details.asset_name,
		"current_location": details.location,
		"asset_quantity": cint(details.asset_quantity) or 1,
		"grouped": is_grouped(details),
		"available_qty": available_qty(asset, transaction_type, employee, details),
		"warranty": details.alt_warranty,
		"warranty_expiry_date": details.alt_warranty_expiry_date,
		"warranty_expired": warranty_expired(details.alt_warranty_expiry_date),
	}


# --- helpers used by the form, the Employee form, the report and the exit alerts ---------
def check_handover_access():
	if not (HANDOVER_ROLES & set(frappe.get_roles())) and frappe.session.user != "Administrator":
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def check_own_or_handover_access(employee=None):
	"""HR: any employee. Someone who may add their own handover: only themselves."""
	if HANDOVER_ROLES & set(frappe.get_roles()) or frappe.session.user == "Administrator":
		return
	own = _own_employee(frappe.session.user)
	if not own or (employee and employee != own) or not frappe.has_permission(DOCTYPE, "create"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def get_assets_held(employee):
	"""Assets whose Custodian is this employee (what the Full and Final Statement will list), with
	qty 1, plus the grouped assets the employee holds with their quantity (ClickUp 14yr2e58hbm)."""
	assets = frappe.get_all(
		"Asset",
		filters={"custodian": employee, "docstatus": 1, "status": ["not in", CLOSED_ASSET_STATUSES],
		         "asset_quantity": ["<=", 1]},
		fields=["name as asset", "asset_name", "location", "status", "alt_warranty as warranty",
		        "alt_warranty_expiry_date as warranty_expiry_date"],
	)
	for a in assets:
		a.qty = 1
	grouped = frappe.get_all(
		"Asset", filters={"docstatus": 1, "status": ["not in", CLOSED_ASSET_STATUSES], "asset_quantity": [">", 1]},
		fields=["name as asset", "asset_name", "location", "status", "alt_warranty as warranty",
		        "alt_warranty_expiry_date as warranty_expiry_date"],
	)
	held = held_qty([g.asset for g in grouped], employee)
	for g in grouped:
		qty = held.get((g.asset, employee), 0)
		if qty > 0:
			g.qty = qty
			assets.append(g)
	assets.sort(key=lambda a: (a.asset_name or "", a.asset))
	return assets


@frappe.whitelist()
def get_employee_assets(employee):
	check_own_or_handover_access(employee)
	return get_assets_held(employee)


def pickable_assets(filters, txt=""):
	"""Assets that can go on a handover row: free assets for Issue, the employee's assets for Receipt,
	with the quantity available / held (ClickUp 14yr2e58hbm); grouped assets while any quantity is
	available / held. Used by the Asset picker of a row and by Add Asset."""
	filters = frappe._dict(filters or {})
	receipt = filters.transaction_type == RECEIPT
	conditions = {"docstatus": 1, "status": ["not in", CLOSED_ASSET_STATUSES]}
	if not receipt:
		conditions["status"] = ["not in", (*CLOSED_ASSET_STATUSES, "Out of Order")]
	if filters.company:
		conditions["company"] = filters.company
	or_filters = None
	if txt:
		# escape LIKE wildcards so a literal % or _ typed by the user matches itself
		txt = txt.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
		txt = f"%{txt}%"
		or_filters = [["name", "like", txt], ["asset_name", "like", txt], ["item_code", "like", txt]]
	assets = frappe.get_all(
		"Asset", filters=conditions, or_filters=or_filters,
		fields=["name", "asset_name", "asset_category", "item_code", "item_name", "location", "asset_quantity",
		        "custodian", "status", "alt_warranty as warranty", "alt_warranty_expiry_date as warranty_expiry_date"],
		order_by="asset_name asc, name asc",
	)
	grouped = [a.name for a in assets if is_grouped(a)]
	held = held_qty(grouped) if grouped else {}
	# Issue: an asset is listed again only once its repair is Completed
	repairing = {} if receipt else unrepaired([a.name for a in assets])
	result = []
	for a in assets:
		if a.name in repairing:
			continue
		if is_grouped(a):
			holdings = {emp: q for (name, emp), q in held.items() if name == a.name}
			qty = holdings.get(filters.employee, 0) if receipt else cint(a.asset_quantity) - sum(holdings.values())
		elif receipt:
			qty = 1 if filters.employee and a.custodian == filters.employee else 0
		else:
			qty = 0 if a.custodian else 1
		if qty <= 0:
			continue
		a.qty = qty
		a.warranty_expired = warranty_expired(a.warranty_expiry_date)
		result.append(a)
	return result


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def asset_query(doctype, txt, searchfield, start, page_len, filters):
	"""Asset picker of a row: each asset with its Asset ID, Asset Name and Available Qty. Works for HR
	users who have no read access on Asset."""
	check_own_or_handover_access(frappe._dict(filters or {}).employee)
	receipt = frappe._dict(filters or {}).transaction_type == RECEIPT
	label = _("Held: {0}") if receipt else _("Available: {0}")
	result = [[a.name, a.asset_name, label.format(a.qty), a.location] for a in pickable_assets(filters, txt or "")]
	start, page_len = cint(start), cint(page_len) or 20
	return result[start:start + page_len]


@frappe.whitelist()
def get_pickable_assets(transaction_type=ISSUE, employee=None, company=None):
	"""Add Asset (the stacked cards of the drawer): every asset that can be picked, with its
	category, location, item and quantity, for the dialog to filter in the browser."""
	check_own_or_handover_access(employee)
	return [
		{
			"asset": a.name, "asset_name": a.asset_name, "asset_category": a.asset_category,
			"item_name": a.item_name if a.item_name and a.item_name != a.asset_name else None,
			"location": a.location, "qty": a.qty, "warranty": a.warranty,
			"warranty_expiry_date": a.warranty_expiry_date, "warranty_expired": a.warranty_expired,
		}
		for a in pickable_assets({"transaction_type": transaction_type, "employee": employee, "company": company})
	]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def location_query(doctype, txt, searchfield, start, page_len, filters):
	check_handover_access()
	return frappe.get_all(
		"Location", filters={"name": ["like", f"%{txt}%"]},
		fields=["name"], order_by="name asc",
		limit_start=start, limit_page_length=page_len, as_list=True,
	)


# --- who sees and changes what --------------------------------------------------------------
# HR and the other roles given the DocType: every record. An employee: their own records, and only a
# draft they made themselves can be changed. HR submits it (the Employee role has no submit right),
# because submitting moves the asset.
def _sees_all(user):
	if user == "Administrator":
		return True
	roles = set(frappe.get_roles(user))
	return any(
		p.role in roles and p.role != "Employee" and p.read and not p.permlevel
		for p in frappe.get_meta(DOCTYPE).permissions
	)


def _own_employee(user):
	return frappe.db.get_value("Employee", {"user_id": user}, "name")


def get_permission_query_conditions(user=None):
	user = user or frappe.session.user
	if _sees_all(user):
		return ""
	employee = _own_employee(user)
	if not employee:
		return "1=0"
	return f"`tabEmployee Asset Handover`.employee = {frappe.db.escape(employee)}"


def has_permission(doc, ptype=None, user=None):
	user = user or frappe.session.user
	if _sees_all(user):
		return True
	employee = _own_employee(user)
	if not employee:
		return False
	# the saved values decide, not the ones sent by the browser
	saved = frappe.db.get_value(DOCTYPE, doc.get("name"), ["employee", "owner", "docstatus"], as_dict=True) \
		if doc.get("name") else None
	if not saved:  # a new handover, before or after the employee is filled
		return not doc.get("employee") or doc.get("employee") == employee
	if saved.employee != employee:
		return False
	if ptype in ("write", "delete", "submit", "cancel", "amend"):
		return saved.owner == user and saved.docstatus == 0
	return True
