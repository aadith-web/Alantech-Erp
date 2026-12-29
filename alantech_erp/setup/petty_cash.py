import frappe


def create_petty_cash_account():
    """Create a 'Petty Cash' ledger under 'Cash In Hand' for every company."""
    for company in frappe.get_all("Company", pluck="name"):
        # skip if it already exists (like the one you created manually)
        if frappe.db.exists("Account", {"account_name": "Petty Cash", "company": company}):
            continue

        parent = frappe.db.get_value(
            "Account",
            {"account_name": "Cash In Hand", "company": company, "is_group": 1},
        )
        if not parent:
            print(f"Petty Cash not created: 'Cash In Hand' group not found for {company}")
            continue

        frappe.get_doc({
            "doctype": "Account",
            "account_name": "Petty Cash",
            "parent_account": parent,
            "company": company,
            "account_type": "Cash",
            "is_group": 0,
        }).insert(ignore_permissions=True)