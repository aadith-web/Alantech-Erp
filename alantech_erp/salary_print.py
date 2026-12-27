import frappe
from frappe.utils import add_months, get_first_day, getdate, today
from hrms.payroll.doctype.salary_structure.salary_structure import make_salary_slip


def get_salary_breakup(employee):
    ssa = frappe.get_all("Salary Structure Assignment",
        filters={"employee": employee, "docstatus": 1},
        fields=["salary_structure", "from_date"],
        order_by="from_date desc", limit=1)
    if not ssa:
        return {}

    joining = frappe.db.get_value("Employee", employee, "date_of_joining")
    start = max(getdate(ssa[0].from_date), getdate(joining or today()))
    # use the start month itself if it begins on the 1st, else the next full month
    month = start if start.day == 1 else add_months(start, 1)
    slip = make_salary_slip(ssa[0].salary_structure, employee=employee,
        posting_date=get_first_day(month), for_preview=1)

    return {r.salary_component: r.amount for r in slip.earnings + slip.deductions}