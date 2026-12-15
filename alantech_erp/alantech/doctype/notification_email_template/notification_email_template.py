# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Notification Email Template: the subject and message of each notification AlanTech ERP sends
(bell and email), edited on the form instead of in code.

NOTIFICATIONS lists every notification with its default wording (Jinja, the wording the app always
had) and the variables the code fills in. The call site builds the variables and calls
render_notification(); the template only decides the wording. Without a saved template, or with it
disabled, the default is used. ensure_templates (after_migrate) creates a template for each
notification that has none yet; it never changes a template that exists.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html
from frappe.utils.jinja import validate_template

MANAGER_ROLES = ("System Manager", "HR Manager")

from alantech_erp.alantech.email_design import card as _branded_card


NOTIFICATIONS = {
	"uniform_reissue_request": {
		"label": "Uniform reissue request: sent to HR for approval",
		"subject": "Uniform reissue request from {{ employee }}: {{ item }}",
		"message": _branded_card(
			"A uniform reissue request is waiting for your approval.",
			[
				("Employee", "{{ employee|e }}"),
				("Uniform", "{{ item|e }}"),
				("Quantity", "{{ qty|e }}"),
				("Reason", "{{ reason|e }}{% if reason_detail %}<br>{{ reason_detail }}{% endif %}"),
			],
			'<p style="margin:20px 0 0;font-size:14px">{{ link }}</p>'
			'<p style="margin:12px 0 0;color:#6b6b6b;font-size:13px">Open the request to approve or reject it.</p>',
		),
		"variables": {
			"employee": ("Employee name and ID", "Anu Anu (HR-EMP-00106)"),
			"item": ("Uniform item", "Uniform"),
			"qty": ("Quantity", "1"),
			"reason": ("Reason", "Torn"),
			"reason_detail": ("Reason in detail (may be empty)", "uniform Torn issue, please Issue new one"),
			"link": ("Link to the request (HTML)", "URR-2026-00001"),
		},
	},
	"uniform_reissue_approved": {
		"label": "Uniform reissue approved: sent to the employee",
		"subject": "Uniform reissue approved: {{ item }}",
		"message": _branded_card(
			"Your uniform reissue request has been approved. Collect the new uniform from the store.",
			[("Uniform", "{{ item|e }}"), ("Request", "{{ link }}")],
		),
		"variables": {
			"item": ("Uniform item", "Uniform"),
			"link": ("Link to the request (HTML)", "URR-2026-00001"),
		},
	},
	"uniform_reissue_rejected": {
		"label": "Uniform reissue rejected: sent to the employee",
		"subject": "Uniform reissue rejected: {{ item }}",
		"message": _branded_card(
			"Your uniform reissue request has been rejected.",
			[("Uniform", "{{ item|e }}"), ("Request", "{{ link }}"), ("Reason", "{{ reason|e }}")],
		),
		"variables": {
			"item": ("Uniform item", "Uniform"),
			"link": ("Link to the request (HTML)", "URR-2026-00001"),
			"reason": ("Rejection reason", "Size does not fit"),
		},
	},
	"asset_not_returned": {
		"label": "Assets not returned (relieved or resigned employee)",
		"subject": "Assets not returned: {{ who }} {{ when }} and still holds {{ count }} asset(s)",
		"message": (
			"{{ who }} {{ when }}. These assets are still issued to the employee:<br>{{ asset_lines }}<br><br>"
			"Receive them with an Employee Asset Handover (Type: Receipt) before the Full and Final Statement. "
			"An asset that is not returned can be recovered from salary with an Asset Salary Deduction (Reason: Missing)."
		),
		"variables": {
			"who": ("Employee name and ID", "Anjali Menon (HR-EMP-00099)"),
			"when": ("Relieving status, e.g. was relieved on 07/12/2026", "was relieved on 07/12/2026"),
			"count": ("Number of assets still held", 3),
			"asset_lines": ("Bulleted list of the assets with links (HTML)", "&bull; Laptop L06<br>&bull; Samsung Galaxy A35"),
		},
	},
	"asset_missing_deduction": {
		"label": "Asset missing: salary deduction created",
		"subject": "Asset missing: {{ amount }} will be deducted from the salary of {{ who }}",
		"message": (
			"{{ who }} did not return asset {{ asset }}{{ units }}. {{ amount }} will be deducted from the salary "
			"on {{ payroll_date }} (Asset Salary Deduction {{ deduction }})."
			"{% if remarks %}<br><br>{{ remarks }}{% endif %}"
		),
		"variables": {
			"who": ("Employee name and ID", "Anjali Menon (HR-EMP-00099)"),
			"amount": ("Deduction amount with currency", "AED 1,250.00"),
			"asset": ("Asset link and name (HTML)", "ACC-ASS-2026-00007 Laptop L06"),
			"units": ("Quantity, when more than one (HTML)", ""),
			"payroll_date": ("Payroll date", "31/12/2026"),
			"deduction": ("Asset Salary Deduction link (HTML)", "ASD-2026-00001"),
			"remarks": ("Remarks of the deduction (empty when none)", ""),
		},
	},
	"probation_ending": {
		"label": "Probation ending (confirmation due)",
		"subject": "Probation ending: {{ who }} on {{ end_date }}",
		"message": (
			"The probation of {{ who|e }} ends {{ when }}."
			"<table style='margin:8px 0'>{{ details_rows }}</table>"
			"Please start the confirmation process: review the employee's performance and confirm, extend the "
			"probation, or end the employment before the Confirmation Date."
		),
		"variables": {
			"who": ("Employee name and ID", "Anjali Menon (HR-EMP-00099)"),
			"end_date": ("Probation end / confirmation date", "31/01/2027"),
			"when": ("Timing, e.g. in 7 day(s)", "in 7 day(s)"),
			"details_rows": ("Table rows with the employee details (HTML)", "<tr><td>Department</td><td><b>Sales</b></td></tr>"),
		},
	},
	"disciplinary_overdue": {
		"label": "Disciplinary case overdue or escalated",
		"subject": "Disciplinary Case {{ case }} overdue: {{ status }}",
		"message": (
			"{{ headline }}<table style='margin:8px 0'>{{ details_rows }}</table>"
			"Please follow it up so the case moves to its next step."
		),
		"variables": {
			"case": ("Disciplinary Case name", "DC-2026-00001"),
			"status": ("Case status", "Investigation"),
			"headline": ("Escalated or reminder sentence", "This disciplinary case has passed its due date and is escalated to you."),
			"details_rows": ("Table rows with the case details (HTML)", "<tr><td>Employee</td><td><b>Anjali Menon</b></td></tr>"),
		},
	},
	"disciplinary_update": {
		"label": "Disciplinary case: status change (committee, approval, closed, appeal)",
		"subject": "{{ subject_text }}",
		"message": (
			"<p>{{ status_text }}</p><table style='margin:8px 0'>"
			"<tr><td style='padding:2px 12px 2px 0;color:#6b7280'>Employee</td><td><b>{{ who }}</b></td></tr>"
			"<tr><td style='padding:2px 12px 2px 0;color:#6b7280'>Status</td><td><b>{{ status }}</b></td></tr>"
			"</table>"
		),
		"variables": {
			"subject_text": ("Subject for this status change (set by the case status)", "Decision approved: Disciplinary Case DC-2026-00001"),
			"status_text": ("Sentence for this status change (set by the case status)", "The decision Warning is approved. Next: Apply Action."),
			"who": ("Employee name and ID", "Anjali Menon (HR-EMP-00099)"),
			"status": ("Case status", "Approved"),
		},
	},
	"uniform_deduction_confirm": {
		"label": "Uniform deduction to confirm (resignation)",
		"subject": "Confirm uniform deduction: {{ amount }} for {{ employee }}",
		"message": (
			"{{ employee }} resigned on {{ resignation_date }}, within {{ years }} year(s) of these uniform issues:"
			"<br>{{ lines }}<br><br>"
			"Uniform deduction ({{ rule }}): {{ amount }}. Open {{ link }} to Confirm or Skip it. "
			"Nothing is deducted unless an HR Manager confirms."
		),
		"variables": {
			"amount": ("Deduction amount with currency", "AED 500.00"),
			"employee": ("Employee name and ID", "Anjali Menon (HR-EMP-00099)"),
			"resignation_date": ("Resignation date", "07/12/2026"),
			"years": ("Years of the uniform rule", 1),
			"lines": ("Bulleted list of the uniform issues (HTML)", "&bull; Uniform issue 1"),
			"rule": ("Deduction rule", "Within 1 year"),
			"link": ("Link to the Employee Uniform Deduction request (HTML)", "UD-2026-00001"),
		},
	},
	"document_needs_approval": {
		"label": "Document needs approval (new upload)",
		"subject": "{{ doc_name }} needs approval: {{ document_type }} for {{ reference }}",
		"message": (
			"{{ uploader }} uploaded or changed a {{ document_type }} document for {{ reference }}. "
			"Please review and approve or reject it."
		),
		"variables": {
			"doc_name": ("Document name", "DOC-2026-00001"),
			"document_type": ("Document type", "Passport"),
			"reference": ("Employee or reference the document is for", "Anjali Menon"),
			"uploader": ("Full name of the user who uploaded it", "Aadith"),
		},
	},
	"document_updated_needs_approval": {
		"label": "Document needs approval (updated)",
		"subject": "{{ doc_name }} updated, needs approval: {{ document_type }} for {{ reference }}",
		"message": (
			"{{ uploader }} updated the {{ document_type }} document for {{ reference }} that is waiting for approval. "
			"Please review the latest version and approve or reject it."
		),
		"variables": {
			"doc_name": ("Document name", "DOC-2026-00001"),
			"document_type": ("Document type", "Passport"),
			"reference": ("Employee or reference the document is for", "Anjali Menon"),
			"uploader": ("Full name of the user who updated it", "Aadith"),
		},
	},
	"document_approved": {
		"label": "Document approved (to the employee)",
		"subject": "Your {{ document_type }} document has been approved",
		"message": "{{ approver }} approved your {{ document_type }} document ({{ doc_name }}).",
		"variables": {
			"document_type": ("Document type", "Passport"),
			"approver": ("Full name of the approver", "Aadith"),
			"doc_name": ("Document name", "DOC-2026-00001"),
		},
	},
	"document_rejected": {
		"label": "Document rejected (to the employee)",
		"subject": "Your {{ document_type }} document has been rejected",
		"message": (
			"{{ approver }} rejected your {{ document_type }} document ({{ doc_name }}). "
			"Reason: {{ reason }}. Please correct it and save to resubmit."
		),
		"variables": {
			"document_type": ("Document type", "Passport"),
			"approver": ("Full name of the approver", "Aadith"),
			"doc_name": ("Document name", "DOC-2026-00001"),
			"reason": ("Rejection reason", "Scan is not readable"),
		},
	},
	"document_expiry_hr": {
		"label": "Document expiry alert (to HR Managers)",
		"subject": "{{ document_type }} of {{ reference }} {{ expiry_text }} - Please update",
		"message": (
			"{{ document_type }} ({{ number }}) of {{ reference }} expires on {{ expiry_on }}. "
			"Please make sure the employee renews it and uploads the new document."
		),
		"variables": {
			"document_type": ("Document type", "Driving License"),
			"reference": ("Employee the document is for", "Anjali Menon"),
			"expiry_text": ("When it expires: expires today, expires tomorrow or expires in N days", "expires in 30 days"),
			"number": ("Document number", "DL-123456"),
			"expiry_on": ("Expiry date", "10/01/2027"),
		},
	},
	"document_expiry_employee": {
		"label": "Document expiry alert (to the employee)",
		"subject": "Your {{ document_type }} {{ expiry_text }} - Please update",
		"message": (
			"Your {{ document_type }} ({{ number }}) expires on {{ expiry_on }}. "
			"Please renew it and upload the new document."
		),
		"variables": {
			"document_type": ("Document type", "Driving License"),
			"expiry_text": ("When it expires: expires today, expires tomorrow or expires in N days", "expires in 30 days"),
			"number": ("Document number", "DL-123456"),
			"expiry_on": ("Expiry date", "10/01/2027"),
		},
	},
}


# ---------------------------------------------------------------------- workflows
# Frappe sends a workflow's "Next Action" email with the Email Template linked to the state
# (Workflow Document State.next_action_email_template). Each active workflow that sends that email has
# one template here, key "workflow:<Workflow name>". Its wording is copied to the Email Template
# "<Workflow name> - Next Action" on every save, and that Email Template is linked to each state of the
# workflow. Variables are the fields of the document (e.g. {{ name }}, {{ workflow_state }}).
WORKFLOW_PREFIX = "workflow:"
WORKFLOW_SUBJECT = "Action needed: {{ doctype }} {{ name }}"
WORKFLOW_MESSAGE = (
	"{{ doctype }} {{ name }} is waiting for your action (status: {{ workflow_state }}). "
	"Open it to review, then approve or reject."
)
WORKFLOW_MESSAGE_DESIGNED = _branded_card(
	"{{ doctype|e }} {{ name|e }} is waiting for your action.",
	[("Document", "{{ doctype|e }} {{ name|e }}"), ("Status", "{{ workflow_state|e }}")],
	'<p style="margin:20px 0 0;color:#6b6b6b;font-size:13px">Open it to review, then approve or reject.</p>',
)
WORKFLOW_VARIABLES = {
	"doctype": ("Document type", "Leave Application"),
	"name": ("Document name", "HR-LAP-2026-00001"),
	"workflow_state": ("Current workflow state", "Pending Approval"),
}

# Quotation approval: the party, the amount and an AlanTech-branded HTML layout (brand blue #258db6).
QUOTATION_WORKFLOW = "ALT Quotation Approval"
QUOTATION_SUBJECT = "Approval needed: Quotation {{ name }} for {{ customer_name or party_name|e }}"
QUOTATION_MESSAGE = _branded_card(
	"A quotation is waiting for your approval.",
	[
		("Party", "{{ customer_name or party_name|e }}"),
		("Amount", "{{ fmt_money(grand_total, currency=currency) }}"),
		("Quotation", "{{ name|e }}"),
		("Status", "{{ workflow_state|e }}"),
	],
	'<p style="margin:20px 0 0;color:#6b6b6b;font-size:13px">Open the quotation in AlanTech ERP to review, then approve or reject.</p>',
)
QUOTATION_VARIABLES = {
	"name": ("Quotation number", "SAL-QTN-2026-00004"),
	"customer_name": ("Customer name (party)", "Diploma"),
	"party_name": ("Party name, used when there is no customer name", "Diploma"),
	"grand_total": ("Grand total", 900000000),
	"currency": ("Currency", "INR"),
	"workflow_state": ("Current workflow state", "Pending Managing Director Approval"),
}


def workflow_name_of(key):
	"""The Workflow name of a workflow template key, else None."""
	return key[len(WORKFLOW_PREFIX):] if key.startswith(WORKFLOW_PREFIX) else None


# Workflows made by AlanTech: "ALT <doctype> Approval" (setup/approval_workflow.py) and the named ones.
# Other apps' workflows on the same site keep Frappe's own Next Action email.
ALANTECH_WORKFLOWS = (
	"Leave Approval", "Disciplinary Case", "Merit Bonus Approval", "Long Service Award",
	"Development Plan Approval", "Salary Adjustment Approval", "Appraisal Review", "Goal Approval",
	"Loan Application Workflow", "Loan Lead Workflow",
)


def is_alantech_workflow(name):
	return name.startswith("ALT ") or name in ALANTECH_WORKFLOWS


def workflow_emails():
	"""Active AlanTech workflows that send their Next Action email (Workflow.send_email_alert)."""
	names = frappe.get_all("Workflow", filters={"is_active": 1, "send_email_alert": 1}, pluck="name")
	return [name for name in names if is_alantech_workflow(name)]


def email_template_name(workflow):
	return f"{workflow} - Next Action"


def meta_for(key):
	"""Label, default subject and message, and variables of a notification key (None when unknown)."""
	if key in NOTIFICATIONS:
		return NOTIFICATIONS[key]
	workflow = workflow_name_of(key)
	if workflow == QUOTATION_WORKFLOW and frappe.db.exists("Workflow", workflow):
		return {
			"label": f"Workflow email: {workflow}",
			"subject": QUOTATION_SUBJECT,
			"message": QUOTATION_MESSAGE,
			"variables": QUOTATION_VARIABLES,
		}
	if workflow and is_alantech_workflow(workflow) and frappe.db.exists("Workflow", workflow):
		return {
			"label": f"Workflow email: {workflow}",
			"subject": WORKFLOW_SUBJECT,
			"message": WORKFLOW_MESSAGE_DESIGNED,
			"variables": WORKFLOW_VARIABLES,
		}
	return None


def sync_email_template(key):
	"""Copy the wording of workflow template `key` to its Email Template and link that to every state."""
	workflow = workflow_name_of(key)
	subject, message = get_template(key)
	name = email_template_name(workflow)
	if frappe.db.exists("Email Template", name):
		template = frappe.get_doc("Email Template", name)
	else:
		template = frappe.new_doc("Email Template")
		template.name = name
	template.update({
		"subject": subject,
		"use_html": 1,
		"response_html": message,
		"reference_doctype": frappe.db.get_value("Workflow", workflow, "document_type"),
	})
	template.save(ignore_permissions=True)
	for state in frappe.get_all("Workflow Document State", filters={"parent": workflow}, pluck="state"):
		frappe.db.set_value(
			"Workflow Document State",
			{"parent": workflow, "state": state},
			"next_action_email_template",
			name,
			update_modified=False,
		)


class NotificationEmailTemplate(Document):
	def validate(self):
		meta = meta_for(self.key)
		if not meta:
			frappe.throw(_("{0} is not a notification of AlanTech ERP.").format(self.key))
		self.label = meta["label"]
		for field in ("subject", "message"):
			if self.get(field):
				try:
					validate_template(self.get(field))
				except frappe.ValidationError:
					frappe.clear_last_message()
					frappe.throw(
						_("{0} has a template error.").format(_(self.meta.get_label(field)))
						+ " "
						+ _("Check that every {{ }} and {% %} tag is complete."),
						title=_("Invalid Template"),
					)

	def onload(self):
		self.set_onload("variables_help", variables_help(self.key))

	def on_update(self):
		if workflow_name_of(self.key):
			sync_email_template(self.key)


def render(text, context):
	return frappe.render_template(_(text), context)


def get_template(key):
	"""(subject, message) to send for `key`: the saved template when enabled, else the default."""
	row = frappe.db.get_value(
		"Notification Email Template", key, ["subject", "message", "enabled"], as_dict=True
	)
	if row and row.enabled and row.subject and row.message:
		return row.subject, row.message
	meta = meta_for(key)
	return meta["subject"], meta["message"]


def render_notification(key, context):
	"""(subject, message) of notification `key`, filled in with `context` (the variables it lists)."""
	subject, message = get_template(key)
	try:
		return render(subject, context), render(message, context)
	except Exception:
		# a broken saved template must not stop the notification: send the default wording
		frappe.log_error(title=_("Notification template {0} failed").format(key))
		default = meta_for(key)
		return render(default["subject"], context), render(default["message"], context)


def sample_context(key):
	return {name: sample for name, (_description, sample) in meta_for(key)["variables"].items()}


def variables_help(key):
	meta = meta_for(key)
	rows = "".join(
		f"<tr><td style='padding:2px 12px 2px 0'><code>{{{{ {escape_html(name)} }}}}</code></td>"
		f"<td>{escape_html(description)}</td></tr>"
		for name, (description, _sample) in meta["variables"].items()
	)
	note = (
		_("Any field of the document can be used too, for example {{ employee_name }}.")
		if workflow_name_of(key) else _("Message is HTML. Use {{ name|e }} to escape a value.")
	)
	return (
		f"<p>{_('Use {{ name }} for a value. The variables that this notification fills in:')}</p>"
		f"<table>{rows}</table>"
		f"<p>{note}</p>"
	)


def ensure_templates():
	"""after_migrate: a template for each notification and workflow email that has none yet (created with
	the default wording), and the Email Template of each workflow linked to its states. Saved wording is
	never changed here."""
	for key, meta in NOTIFICATIONS.items():
		if not frappe.db.exists("Notification Email Template", key):
			frappe.get_doc({
				"doctype": "Notification Email Template",
				"key": key,
				"label": meta["label"],
				"enabled": 1,
				"subject": meta["subject"],
				"message": meta["message"],
			}).insert(ignore_permissions=True)
	for workflow in workflow_emails():
		key = WORKFLOW_PREFIX + workflow
		if frappe.db.exists("Notification Email Template", key):
			# a saved workflow email still on the plain default gets the AlanTech design (and Quotation wording)
			if frappe.db.get_value("Notification Email Template", key, "message") == WORKFLOW_MESSAGE:
				is_quotation = workflow == QUOTATION_WORKFLOW
				frappe.db.set_value(
					"Notification Email Template",
					key,
					{
						"subject": QUOTATION_SUBJECT if is_quotation else WORKFLOW_SUBJECT,
						"message": QUOTATION_MESSAGE if is_quotation else WORKFLOW_MESSAGE_DESIGNED,
					},
					update_modified=False,
				)
			sync_email_template(key)
		else:
			frappe.get_doc({
				"doctype": "Notification Email Template",
				"key": key,
				"enabled": 1,
				"subject": WORKFLOW_SUBJECT,
				"message": WORKFLOW_MESSAGE_DESIGNED,
			}).insert(ignore_permissions=True)  # on_update copies it to the Email Template


def _known_key(key):
	if not meta_for(key):
		frappe.throw(_("Unknown notification: {0}").format(key))


@frappe.whitelist()
def get_defaults(key):
	frappe.only_for(MANAGER_ROLES)
	_known_key(key)
	meta = meta_for(key)
	return {"subject": meta["subject"], "message": meta["message"]}


@frappe.whitelist()
def preview(key, subject, message):
	"""Render the subject and message with sample values, as they would be sent."""
	frappe.only_for(MANAGER_ROLES)
	_known_key(key)
	context = sample_context(key)
	return {"subject": render(subject, context), "message": render(message, context)}
