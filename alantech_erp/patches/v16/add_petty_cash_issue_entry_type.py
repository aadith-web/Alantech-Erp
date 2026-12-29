import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def execute():
    meta = frappe.get_meta("Journal Entry")
    field = meta.get_field("voucher_type")

    options = (field.options or "").splitlines()

    if "Petty Cash Issue" not in options:
        options.append("Petty Cash Issue")

        make_property_setter(
            "Journal Entry",
            "voucher_type",
            "options",
            "\n".join(options),
            "Text"
        )

        frappe.clear_cache(doctype="Journal Entry")