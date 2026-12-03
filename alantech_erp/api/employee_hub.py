import frappe

GROUPS = {
    "Attendance": ["Attendance", "Employee Checkin", "Attendance Request"],
    "Leave": ["Leave Application", "Leave Allocation", "Leave Encashment", "Compensatory Leave Request"],
    "Shift": ["Shift Assignment", "Shift Request"],
    "Payroll": ["Salary Slip", "Salary Structure Assignment", "Additional Salary", "Employee Incentive"],
    "Expense": ["Expense Claim", "Employee Advance"],
    "Lifecycle": ["Employee Promotion", "Employee Transfer", "Employee Separation", "Employee Onboarding"],
    "Training": ["Training Event", "Training Result", "Training Feedback"],
}
DOC_TO_GROUP = {dt: g for g, dts in GROUPS.items() for dt in dts}


def _linked_doctypes():
    out = {}
    for r in frappe.get_all("DocField", filters={"fieldtype": "Link", "options": "Employee"},
                            fields=["parent", "fieldname"]):
        out.setdefault(r.parent, r.fieldname)
    for r in frappe.get_all("Custom Field", filters={"fieldtype": "Link", "options": "Employee"},
                            fields=["dt as parent", "fieldname"]):
        out.setdefault(r.parent, r.fieldname)
    out.pop("Employee", None)
    return out


@frappe.whitelist()
def get_employee_hub(employee):
    frappe.has_permission("Employee", "read", employee, throw=True)
    emp = frappe.db.get_value(
        "Employee", employee,
        ["name", "employee_name", "status", "designation", "department", "branch", "reports_to", "image"],
        as_dict=True,
    )
    domains = {}
    total = 0
    for dt, field in _linked_doctypes().items():
        meta = frappe.get_meta(dt)
        if meta.istable or meta.issingle or meta.is_virtual:
            continue
        if not frappe.has_permission(dt, "read"):
            continue
        count = frappe.db.count(dt, {field: employee})
        g = domains.setdefault(DOC_TO_GROUP.get(dt, "Other"), {"domain": DOC_TO_GROUP.get(dt, "Other"), "items": [], "count": 0})
        g["items"].append({"doctype": dt, "field": field, "count": count})
        g["count"] += count
        total += count
    return {"employee": emp, "domains": list(domains.values()), "total": total}