"""Enquiry Description: typed on the Lead (list column too) and shown there only.

The Customer, Deal (Opportunity) and Quotation that come from that Lead keep a copy, hidden on their forms (for
reports; nothing typed before is lost). It is copied when they are validated. A Customer made from a Lead takes it from Customer.lead_name; a Deal or Quotation
takes it from its Lead (party) or, for a Customer, from that Customer's Lead. A later change on the
Lead reaches a Customer or Quotation when it is next saved; a Deal keeps the text it was given.

Mandatory on the Lead for whoever saves one (form, API); not for a Lead made in the background, e.g.
from an email, an appointment or the Zoho import, which has no such text (lead_validate).

Runs after migrate (hooks.py after_migrate) and creates the fields on each run.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cstr

from alantech_erp.setup.saved_by_user import saved_by_user

FIELD = "enquiry_description"

CUSTOM_FIELDS = {
    "Lead": [
        {
            "fieldname": FIELD,
            "label": "Enquiry Description",
            "fieldtype": "Small Text",
            "insert_after": "lead_name",
            "in_list_view": 1,
            # the form's red asterisk and check; the server's check is lead_validate
            "mandatory_depends_on": "eval:1",
        },
    ],
    "Customer": [
        {
            "fieldname": FIELD,
            "label": "Enquiry Description",
            "fieldtype": "Small Text",
            "hidden": 1,
            "print_hide": 1,
            "insert_after": "customer_name",
            "read_only": 1,
        },
    ],
    "Opportunity": [
        {
            "fieldname": FIELD,
            "label": "Enquiry Description",
            "fieldtype": "Small Text",
            "hidden": 1,
            "print_hide": 1,
            "insert_after": "party_name",
        },
    ],
    "Quotation": [
        {
            "fieldname": FIELD,
            "label": "Enquiry Description",
            "fieldtype": "Small Text",
            "hidden": 1,
            "print_hide": 1,
            "insert_after": "party_name",
            "read_only": 1,
        },
    ],
}


def execute():
    """after_migrate: the field on the Lead, Customer, Deal and Quotation."""
    create_custom_fields(CUSTOM_FIELDS, update=True)
    # create_custom_fields does not change read_only on a field that already exists: a Deal's text is editable
    name = "Opportunity-" + FIELD
    if frappe.db.exists("Custom Field", name) and frappe.db.get_value("Custom Field", name, "read_only"):
        frappe.db.set_value("Custom Field", name, "read_only", 0)
        frappe.clear_cache(doctype="Opportunity")


def lead_validate(doc, method=None):
    """Lead validate: Enquiry Description is mandatory when a person saves the Lead."""
    if not cstr(doc.get(FIELD)).strip() and saved_by_user("Lead"):
        frappe.throw(
            _("Enter the {0} of the lead.").format(frappe.bold(_("Enquiry Description"))),
            frappe.MandatoryError,
            title=_("Enquiry Description Required"),
        )


def sync(doc, method=None):
    """Customer / Opportunity / Quotation validate: the Lead's Enquiry Description.

    A Deal's text can be edited, so it is filled from the Lead only while it is empty and then kept as typed.
    """
    if not doc.meta.has_field(FIELD):
        return
    if doc.doctype == "Opportunity" and doc.get(FIELD):
        return
    lead = _source_lead(doc)
    text = frappe.db.get_value("Lead", lead, FIELD) if lead else None
    if (doc.get(FIELD) or None) != (text or None):
        doc.set(FIELD, text)


def _source_lead(doc):
    if doc.doctype == "Customer":
        return doc.get("lead_name")
    if doc.doctype == "Opportunity":
        party_type, party = doc.get("opportunity_from"), doc.get("party_name")
    elif doc.doctype == "Quotation":
        party_type, party = doc.get("quotation_to"), doc.get("party_name")
    else:
        return None
    if party_type == "Lead":
        return party
    if party_type == "Customer" and party:
        return frappe.db.get_value("Customer", party, "lead_name")
    return None
