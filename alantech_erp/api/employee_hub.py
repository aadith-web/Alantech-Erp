import frappe

# doctypes that reach Employee only through a child table
CHILD_LINKED = {"Training Event": "Training Event Employee", "Training Result": "Training Result Employee"}
# Company Policy statuses that must not count (adjust to your Status options)
HIDDEN_POLICY_STATUS = ["Draft"]


def _applicable_policies(emp):
    dt = "Company Policy"
    meta = frappe.get_meta(dt)
    names = set(frappe.get_all(dt, filters={"applies_to_all": 1}, pluck="name"))
    rules = {
        "applicable_departments": emp.department,
        "applicable_designations": emp.designation,
        "applicable_branches": emp.branch,
    }
    for table, value in rules.items():
        if not value or not meta.get_field(table):
            continue
        child = meta.get_field(table).options
        link = next((f.fieldname for f in frappe.get_meta(child).fields if f.fieldtype == "Link"), None)
        if link:
            names |= set(frappe.get_all(
                child, filters={"parenttype": dt, "parentfield": table, link: value}, pluck="parent"))
    hidden = frappe.get_all(dt, filters={"status": ["in", HIDDEN_POLICY_STATUS]}, pluck="name")
    return list(names - set(hidden))

def _connections():
    """Doctypes on the Employee form's Connections tab: (group label, doctype, link field, extra filters)."""
    dash = frappe.get_meta("Employee").get_dashboard_data()
    default = dash.get("fieldname") or "employee"
    non_std = dash.get("non_standard_fieldnames") or {}
    dyn = dash.get("dynamic_links") or {}
    out = []
    for g in dash.get("transactions") or []:
        for dt in g.get("items") or []:
            field = non_std.get(dt, default)
            extra = {}
            if field in dyn:
                value, type_field = dyn[field]
                extra = {type_field: value}
            out.append((g.get("label") or "Other", dt, field, extra))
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

    domains = {}
    for label, dt, field, extra in _connections():
        if not frappe.db.exists("DocType", dt) or not frappe.has_permission(dt, "read"):
            continue
        if dt == "Company Policy":
            names = _applicable_policies(emp)
            row = {"doctype": dt, "field": "name", "count": len(names), "names": names, "child": 1}
        elif dt in CHILD_LINKED:
            names = list(set(frappe.get_all(
                CHILD_LINKED[dt], filters={"employee": employee, "parenttype": dt}, pluck="parent")))
            row = {"doctype": dt, "field": "name", "count": len(names), "names": names, "child": 1}
        elif frappe.get_meta(dt).has_field(field):
            row = {"doctype": dt, "field": field, "filters": extra,
                   "count": frappe.db.count(dt, {field: employee, **extra})}
        else:
            continue
        g = domains.setdefault(label, {"domain": label, "items": [], "count": 0})
        g["items"].append(row)
        g["count"] += row["count"]

    out = list(domains.values())
    return {"employee": emp, "domains": out, "total": sum(g["count"] for g in out)}