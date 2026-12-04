import frappe


def execute():
	"""The Employee Hub page was removed from the app; drop its Page record from existing sites."""
	if frappe.db.exists("Page", "employee-hub"):
		frappe.delete_doc("Page", "employee-hub", force=True, ignore_permissions=True)
