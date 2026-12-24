# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Quotation and Sales Order: the email form for the client.

"Send to Client" opens the email form, filled in: To (the contact's email), subject, message and the
quotation's PDF (public/js/quotation.js). Send submits the quotation (Sent to Client) and hands over the
email in one step (send_to_client): if either fails, neither happens and the quotation stays Approved.
The "Email to Client" button opens the same form for a quotation that was sent before.

The form opens only when the site has an outgoing Email Account.

A submitted Sales Order has the "Email to Client" button too; it changes no status.

The wording is in the Email Templates "Quotation to Client" and "Sales Order to Client": customer, number,
dates, and the amount in digits and in words. They are made once and can be changed on the site; Jinja
with the document's fields.

"Use template" in the email form of these two lists only the Email Templates with that Reference DocType
(get_email_templates).
"""

import inspect

import frappe
from frappe import _
from frappe.utils import cstr, formatdate, get_link_to_form, strip_html

from alantech_erp.sales import SENT_TO_CLIENT

TEMPLATE = "Quotation to Client"
ORDER_TEMPLATE = "Sales Order to Client"
SEND_ACTION = "Send to Client"

# The total the client pays, as printed: in digits, and in words (the document's own In Words)
_AMOUNT = """<b>Amount:</b> {{ frappe.utils.fmt_money(rounded_total or grand_total, currency=currency) }}<br>
<b>Amount in words:</b> {{ in_words or frappe.utils.money_in_words(rounded_total or grand_total, currency) }}</p>"""
_REGARDS = "<p>Regards,<br>{{ frappe.utils.get_fullname(frappe.session.user) }}<br>{{ company }}</p>"

# {DocType: (Email Template, subject, message)}
TEMPLATES = {
	"Quotation": (
		TEMPLATE,
		"Quotation from {{ company }} (#{{ name }})",
		"""<p>Dear {{ contact_display or customer_name }},</p>
<p>Thank you for your enquiry. Please find our quotation attached.</p>
<p><b>Customer:</b> {{ customer_name }}<br>
<b>Quotation No:</b> {{ name }}<br>
<b>Date:</b> {{ frappe.utils.formatdate(transaction_date) }}<br>
{% if valid_till %}<b>Valid until:</b> {{ frappe.utils.formatdate(valid_till) }}<br>
{% endif %}"""
		+ _AMOUNT
		+ """
<p>Please let us know if you have any questions or need any changes.</p>
"""
		+ _REGARDS,
	),
	"Sales Order": (
		ORDER_TEMPLATE,
		"Sales Order from {{ company }} (#{{ name }})",
		"""<p>Dear {{ contact_display or customer_name }},</p>
<p>Thank you for your order. Please find our sales order attached.</p>
<p><b>Customer:</b> {{ customer_name }}<br>
<b>Sales Order No:</b> {{ name }}<br>
{% if po_no %}<b>Your LPO No:</b> {{ po_no }}<br>
{% endif %}<b>Date:</b> {{ frappe.utils.formatdate(transaction_date) }}<br>
{% if delivery_date %}<b>Delivery date:</b> {{ frappe.utils.formatdate(delivery_date) }}<br>
{% endif %}"""
		+ _AMOUNT
		+ """
<p>Please let us know if you have any questions.</p>
"""
		+ _REGARDS,
	),
}
# no space at the start of a line, and an empty line between the parts, as the email form shows them
TEMPLATES = {
	doctype: (name, subject, message.replace("<br>\n", "<br>").replace("</p>\n<p>", "</p><p><br></p><p>"))
	for doctype, (name, subject, message) in TEMPLATES.items()
}
# the first wording of TEMPLATE (22-Dec-2026): without the amount
_OLD_MESSAGE = """<p>Dear {{ contact_display or customer_name }},</p>
<p>Thank you for your enquiry. Please find attached our quotation <b>{{ name }}</b>{% if valid_till %}, valid until {{ valid_till_text }}{% endif %}.</p>
<p>Please let us know if you have any questions or need any changes.</p>
<p>Regards,<br>{{ sender_name }}<br>{{ company }}</p>"""


def execute():
	"""after_migrate: the templates, only while they do not exist. Wording changed on the site is kept; a
	template that still has the first wording gets the new one."""

	def words(html):
		return "".join(strip_html(cstr(html)).split())

	for doctype, (name, subject, message) in TEMPLATES.items():
		if frappe.db.exists("Email Template", name):
			if words(frappe.db.get_value("Email Template", name, "response")) == words(_OLD_MESSAGE):
				frappe.db.set_value("Email Template", name, "response", message)
			continue
		doc = frappe.new_doc("Email Template")
		doc.name = name
		doc.update({"subject": subject, "use_html": 0, "response": message, "reference_doctype": doctype})
		doc.insert(ignore_permissions=True)


def client_email(doc):
	"""The document's contact, else the primary contact / email of its customer or lead."""
	if cstr(doc.get("contact_email")).strip():
		return doc.contact_email.strip()
	if doc.get("contact_person"):
		email = frappe.db.get_value("Contact", doc.contact_person, "email_id")
		if email:
			return email
	party_type, party = doc.get("quotation_to") or "Customer", doc.get("party_name") or doc.get("customer")
	if party_type in ("Customer", "Lead") and party:
		return frappe.db.get_value(party_type, party, "email_id") or ""
	return ""


def filled_in(doc):
	"""To, subject and message of the email form, from the document's Email Template."""
	name, subject, message = TEMPLATES[doc.doctype]
	template = frappe.db.get_value("Email Template", name, ["subject", "response", "response_html", "use_html"], as_dict=True)
	if template:
		subject = template.subject or subject
		message = (template.response_html if template.use_html else template.response) or message
	context = {
		**doc.as_dict(),
		# names used by the first wording, for a template changed from it
		"valid_till_text": formatdate(doc.valid_till) if doc.get("valid_till") else "",
		"sender_name": frappe.utils.get_fullname(frappe.session.user),
	}
	return {
		"recipients": client_email(doc),
		"subject": frappe.render_template(subject, context),
		"message": frappe.render_template(message, context),
	}


def outgoing_account(doctype="Quotation", sender=None):
	"""The Email Account this email goes out with; an error when there is none."""
	from frappe.email.doctype.email_account.email_account import EmailAccount

	if frappe.are_emails_muted():
		frappe.throw(_("Sending emails is turned off on this site (mute_emails)."), title=_("Emails Turned Off"))
	account = EmailAccount.find_outgoing(match_by_email=sender or None, match_by_doctype=doctype)
	if not account:
		frappe.throw(
			_("No outgoing Email Account is set up, so {0} cannot be emailed. Ask your administrator to add one: Email Account, with Enable Outgoing and Default Outgoing ticked.").format(
				_("the quotation") if doctype == "Quotation" else _("the sales order")
			),
			title=_("Email Not Set Up"),
		)
	return account


def check_mail_server(account):
	"""Connect and log in, so a wrong password or server is an error now and not after the status has changed."""
	if account.get("service") == "Frappe Mail":
		return  # sent through its API, not SMTP
	account.flags.validate_smtp_connection = True  # 15 seconds at most
	account.get_smtp_server().session  # noqa: B018  raises when it cannot connect


def check_can_send(doc):
	"""What would stop "Send to Client", told before the email is written."""
	from alantech_erp.sales.quotation import before_submit

	if not doc.has_permission("submit"):
		frappe.throw(
			_("You have no permission to submit a Quotation, which Send to Client does. Ask your administrator for the Submit right."),
			frappe.PermissionError,
			title=_("Not Permitted"),
		)
	before_submit(doc)


def called_by_user():
	"""In a web request, not an import, a scheduled job or a script."""
	return bool(getattr(frappe.local, "request", None))


def check_submit(doc, method=None):
	"""Quotation before_submit: by a user, "Sent to Client" is reached only by sending the email (not from the
	list's Actions menu or the API). Imports and scripts are not stopped."""
	if doc.get("workflow_state") != SENT_TO_CLIENT or not called_by_user():
		return
	if frappe.flags.alt_quotation_emailed != doc.name:
		frappe.throw(
			_("Open {0} and use Send to Client there: the status changes when the email is sent.").format(
				get_link_to_form("Quotation", doc.name)
			),
			title=_("Email Not Sent"),
		)


@frappe.whitelist(methods=["POST"])
def send_to_client(name: str, **mail):
	"""The email form's Send for "Send to Client": submit, then the email, both or neither.
	`mail` are the arguments of Frappe's own send (frappe.core.doctype.communication.email.make)."""
	from frappe.core.doctype.communication.email import make
	from frappe.model.workflow import run_workflow_transition

	doc = frappe.get_doc("Quotation", name)
	doc.check_permission("email")
	check_can_send(doc)
	if not any(cstr(mail.get(field)).strip() for field in ("recipients", "cc", "bcc")):
		frappe.throw(_("Enter the client's email address in To."), title=_("No Recipient"))
	if mail.get("send_after"):
		frappe.throw(_("This email cannot be scheduled: the status changes when it is sent."), title=_("Send Now"))
	check_mail_server(outgoing_account(sender=mail.get("sender")))

	frappe.flags.alt_quotation_emailed = doc.name
	try:
		run_workflow_transition(doc, SEND_ACTION)
	finally:
		frappe.flags.alt_quotation_emailed = None
	# after the submit: the PDF is the final one
	known = {k: v for k, v in mail.items() if k in inspect.signature(make).parameters}
	return make(**{**known, "doctype": "Quotation", "name": doc.name, "send_email": 1})


@frappe.whitelist()
def get_client_email(name: str, send_to_client: int | bool = False):
	"""To, subject and message for the email form. Errors here keep the form closed."""
	doc = frappe.get_doc("Quotation", name)
	doc.check_permission("read")
	doc.check_permission("email")
	outgoing_account()
	if frappe.utils.cint(send_to_client):
		check_can_send(doc)
	return filled_in(doc)


@frappe.whitelist()
def get_sales_order_email(name: str):
	"""The same for a Sales Order ("Email to Client", public/js/sales_order.js)."""
	doc = frappe.get_doc("Sales Order", name)
	doc.check_permission("read")
	doc.check_permission("email")
	outgoing_account("Sales Order")
	return filled_in(doc)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_email_templates(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict | str | None = None
):
	"""Frappe's list of templates for the email form (hooks.py override_whitelisted_methods).

	Frappe adds the templates without a Reference DocType (leave, interview...). For a Quotation or Sales Order
	only its own are listed, without the one the approval workflow sends to approvers. Other doctypes: as Frappe."""
	from frappe.email.doctype.email_template import email_template as core

	from alantech_erp.alantech.doctype.notification_email_template.notification_email_template import email_template_name

	reference_doctype = (frappe.parse_json(filters) or {}).get("reference_doctype")
	if reference_doctype not in TEMPLATES:
		return core.get_email_templates(doctype, txt, searchfield, start, page_len, filters)

	# by name too: a workflow state may have lost its link to the template
	internal = [email_template_name(w) for w in frappe.get_all("Workflow", pluck="name")]
	internal += frappe.get_all(
		"Workflow Document State", filters={"next_action_email_template": ["is", "set"]}, pluck="next_action_email_template"
	)
	return frappe.get_list(
		"Email Template",
		filters=[["reference_doctype", "=", reference_doctype], ["name", "like", f"%{txt}%"], ["name", "not in", [*internal, ""]]],
		fields=["name", "reference_doctype"],
		order_by="name asc",
		limit_start=start,
		limit_page_length=page_len,
		as_list=True,
	)
