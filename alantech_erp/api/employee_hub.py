import frappe

GROUPS = {
    "Attendance": ["Attendance", "Attendance Request", "Employee Checkin"],
    "Leave": ["Leave Application", "Leave Allocation", "Leave Policy Assignment", "Compensatory Leave Request"],
    "Shift": ["Shift Request", "Shift Assignment"],
    "Payroll": ["Salary Structure Assignment", "Salary Slip", "Additional Salary", "Retention Bonus",
                "Employee Tax Exemption Declaration", "Employee Tax Exemption Proof Submission", "Employee Incentive"],
    "Benefit": ["Employee Benefit Application", "Employee Benefit Claim"],
    "Expense": ["Expense Claim", "Travel Request", "Employee Advance"],
    "Lifecycle": ["Employee Onboarding", "Employee Transfer", "Employee Promotion",
                  "Employee Grievance", "Appraisal", "Employee Skill Map"],
    "Training": ["Training Event", "Training Result", "Training Feedback"],
    "Employee Exit": ["Employee Separation", "Full and Final Statement", "Exit Interview"],
}
ORDER = list(GROUPS)
DOC_TO_GROUP = {dt: g for g, dts in GROUPS.items() for dt in dts}
# doctypes that reach Employee through a child table
CHILD_LINKED = {"Training Event": "Training Event Employee", "Training Result": "Training Result Employee"}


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
    if emp.reports_to:
        emp["reports_to_name"] = frappe.db.get_value("Employee", emp.reports_to, "employee_name")

    rows = []
    for dt, field in _linked_doctypes().items():
        meta = frappe.get_meta(dt)
        if meta.istable or meta.issingle or meta.is_virtual or not frappe.has_permission(dt, "read"):
            continue
        rows.append({"doctype": dt, "field": field, "count": frappe.db.count(dt, {field: employee})})

    seen = {r["doctype"] for r in rows}
    for dt, child in CHILD_LINKED.items():
        if dt in seen or not frappe.db.exists("DocType", dt) or not frappe.has_permission(dt, "read"):
            continue
        names = list(set(frappe.get_all(child, filters={"employee": employee, "parenttype": dt}, pluck="parent")))
        rows.append({"doctype": dt, "field": "name", "count": len(names), "names": names, "child": 1})

    domains = {}
    for r in rows:
        g = DOC_TO_GROUP.get(r["doctype"], "Other")
        domains.setdefault(g, {"domain": g, "items": [], "count": 0})
        domains[g]["items"].append(r)
        domains[g]["count"] += r["count"]

    def pos(r):
        g = DOC_TO_GROUP.get(r["doctype"])
        return GROUPS[g].index(r["doctype"]) if g else 0

    for g in domains.values():
        g["items"].sort(key=lambda r: (pos(r), r["doctype"]))
    out = sorted(domains.values(), key=lambda g: ORDER.index(g["domain"]) if g["domain"] in ORDER else 99)
    return {"employee": emp, "domains": out, "total": sum(g["count"] for g in out)}