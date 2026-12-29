import frappe


def create_location_dimension():
    if frappe.db.exists("Accounting Dimension", {"document_type": "Location"}):
        return

    frappe.get_doc({
        "doctype": "Accounting Dimension",
        "document_type": "Location",
    }).insert(ignore_permissions=True)