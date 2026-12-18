"""Once: user and Sales Person for each member of the CRM access team (Sales Engineer role).

Source: CRM access team list. Existing Users and Sales Persons are left as they are, so re-runs are safe.
Phone numbers are not stored: the User and Sales Person doctypes here have no field that takes them without a country code.
"""

import frappe

TEAM = [
	("Anu Suresh", "info@alantech.in"),
	("Akshaya Siju", "proposals1@alantech.in"),
	("Sajeev Kumar", "pumpsales@alantech.in"),
	("Niramaya VP", "proposals@alantech.in"),
	("Ramees T P", "ramees@alantechme.com"),
	("Sahil Anwar", "sahil@alantechme.com"),
	("Sheeja Udayakumar", "contact@alantech.in"),
	("Gopikrishna M S", "pumpservice@alantech.in"),
	("Alantech BLR", "blr@alantech.in"),
	("Alantech HYD", "hyd@alantech.in"),
]
ROLE = "Sales Engineer"
SALES_PERSON_ROOT = "Sales Team"


def execute():
	created_users, created_people, errors = [], [], []
	for name, email in TEAM:
		sp = "crm_access_team"
		frappe.db.savepoint(sp)
		try:
			if not frappe.db.exists("User", email):
				user = frappe.get_doc({
					"doctype": "User",
					"email": email,
					"first_name": name,
					"enabled": 1,
					"user_type": "System User",
					"send_welcome_email": 0,
					"roles": [{"role": ROLE}],
				})
				user.insert(ignore_permissions=True)
				created_users.append(email)
			else:
				user = frappe.get_doc("User", email)
				if not any(r.role == ROLE for r in user.roles):
					user.append("roles", {"role": ROLE})
					user.save(ignore_permissions=True)

			if not frappe.db.exists("Sales Person", name):
				frappe.get_doc({
					"doctype": "Sales Person",
					"sales_person_name": name,
					"parent_sales_person": SALES_PERSON_ROOT,
					"is_group": 0,
				}).insert(ignore_permissions=True)
				created_people.append(name)
			frappe.db.release_savepoint(sp)
		except Exception as exc:
			frappe.db.rollback(save_point=sp)
			errors.append({"name": name, "email": email, "error": str(exc)[:300]})

	if errors:
		frappe.log_error(title="CRM access team patch", message=frappe.as_json(errors))
	print(f"CRM access team: {len(created_users)} users created, {len(created_people)} sales persons created, {len(errors)} errors")
	print("CRM access team errors:", errors)
