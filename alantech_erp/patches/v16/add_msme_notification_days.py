import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    custom_fields = {
        "Accounts Settings": [
            {
                "fieldname": "alt_msme_notification_days",
                "label": "MSME Notification Days",
                "fieldtype": "Int",
                "default": "30",
                "reqd": 1,
                "insert_after": "payments_tab",
                "description": (
                    "Number of days after the invoice posting date "
                    "to notify about outstanding MSME invoices."
                ),
            }
        ]
    }

    create_custom_fields(custom_fields, update=True)

    if not frappe.db.get_single_value(
        "Accounts Settings", "alt_msme_notification_days"
    ):
        frappe.db.set_single_value(
            "Accounts Settings",
            "alt_msme_notification_days",
            30
        )