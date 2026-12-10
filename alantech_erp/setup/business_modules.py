"""HR & Payroll and Sales & CRM business modules (ClickUp 14yr2e597br).

The two sidebars ship as files (hr_and_payroll/sidebar, sales_and_crm/sidebar), built from the
"Alantech_Sidebar_As_Prototype" workbook. Each sidebar section opens its own dashboard first;
the ones ERPNext / HRMS / Lending do not ship are created here with their number cards and
charts:

  HR & Payroll: Leave, Documents and Policies, Performance, Separation, Assets and Uniform,
                Disciplinary and Grievance (Employee Lifecycle, Attendance, Payroll,
                Loan Dashboard and Expense Claims are reused).
  Sales & CRM:  Lead Enquiry, Leads and Customers, Costing and Estimation, Quotation and
                Approval, Deals and Sales Orders, Sales Activities, Campaigns, Forecast and
                Commission.

Dashboards, cards and charts are create-only: once they exist the admin owns them. The home
page's HR & Payroll and CRM cards are pointed at the new sidebars when they still carry the old
default target.

Runs on every `bench migrate` (after_migrate in hooks.py); safe to re-run.
"""

import json

import frappe

HR_MODULE = "HR and Payroll"
CRM_MODULE = "Sales and CRM"

# Home page (alantech_branding "Alantech Home Settings") card -> (old default, new target).
# The HR workspace sits in the HR & Payroll shell. The CRM home is the CRM dashboard, which
# names the shell in its URL so the Sales & CRM sidebar stays on screen.
HOME_CARDS = {
	"HR & Payroll": (("Workspace", "hr"), ("Workspace", "HR & Payroll")),
	"CRM": (("Workspace", "crm"), ("URL", "/desk/sales-and-crm/dashboard-view/CRM")),
}


# ---------------------------------------------------------------------------
# Spec helpers: plain dicts, turned into documents by _ensure_* below
# ---------------------------------------------------------------------------
def card(label, doctype, filters=None, function="Count", field=None):
	return {"label": label, "document_type": doctype, "filters": filters or [], "function": function, "field": field}


def trend(name, doctype, based_on, filters=None, value_field=None, kind="Bar"):
	"""Monthly chart over the last 12 months: a count, or the sum of `value_field`."""
	return {
		"chart_name": name, "document_type": doctype, "filters": filters or [], "type": kind,
		"chart_type": "Sum" if value_field else "Count", "based_on": based_on, "value_based_on": value_field,
		"timeseries": 1, "timespan": "Last Year", "time_interval": "Monthly",
	}


def split(name, doctype, group_by, filters=None, value_field=None, kind="Donut"):
	"""Records grouped by `group_by`: a count, or the sum of `value_field` per group."""
	return {
		"chart_name": name, "document_type": doctype, "filters": filters or [], "type": kind,
		"chart_type": "Group By", "group_by_based_on": group_by,
		"group_by_type": "Sum" if value_field else "Count", "aggregate_function_based_on": value_field,
		"number_of_groups": 8,
	}


SUBMITTED = [["docstatus", "=", 1]]
DRAFT = [["docstatus", "=", 0]]
NOT_CANCELLED = [["docstatus", "!=", 2]]


def this(field, span="this month"):
	return [field, "Timespan", span]


DASHBOARDS = {
	# ------------------------------------------------------------------ HR & Payroll
	"Leave": (HR_MODULE, [
		card("Open Leave Applications", "Leave Application", [["status", "=", "Open"], *DRAFT]),
		card("Approved Leave (This Month)", "Leave Application", [["status", "=", "Approved"], *SUBMITTED, this("from_date")]),
		card("Leave Allocations (This Year)", "Leave Allocation", [*SUBMITTED, this("from_date", "this year")]),
		card("Pending Compensatory Leave Requests", "Compensatory Leave Request", DRAFT),
	], [
		trend("Leave Applications by Month", "Leave Application", "from_date", NOT_CANCELLED),
		split("Leave Applications by Leave Type", "Leave Application", "leave_type", NOT_CANCELLED),
		split("Leave Applications by Status", "Leave Application", "status", NOT_CANCELLED, kind="Pie"),
		split("Leave Applications by Department", "Leave Application", "department", NOT_CANCELLED, kind="Bar"),
	]),
	"Documents and Policies": (HR_MODULE, [
		card("Employee Documents", "Document"),
		card("Documents Pending Approval", "Document", [["approval_status", "=", "Pending Approval"]]),
		card("Documents Expiring This Month", "Document", [this("expiry_date")]),
		card("Documents Expiring Next Month", "Document", [this("expiry_date", "next month")]),
		card("Published Company Policies", "Company Policy", [["status", "=", "Published"]]),
	], [
		split("Documents by Type", "Document", "document_type"),
		split("Documents by Approval Status", "Document", "approval_status", kind="Pie"),
		split("Company Policies by Category", "Company Policy", "category", kind="Bar"),
		split("Company Policies by Status", "Company Policy", "status", kind="Pie"),
	]),
	"Performance": (HR_MODULE, [
		card("Appraisals In Progress", "Appraisal", DRAFT),
		card("Completed Appraisals", "Appraisal", SUBMITTED),
		card("Average Appraisal Score", "Appraisal", SUBMITTED, "Average", "final_score"),
		card("Development Plans", "Development Plan", NOT_CANCELLED),
	], [
		split("Appraisals by Overall Rating", "Appraisal", "alt_overall_rating", NOT_CANCELLED, kind="Bar"),
		split("Appraisals by Recommendation", "Appraisal", "alt_recommendation", NOT_CANCELLED, kind="Pie"),
		split("Appraisals by Department", "Appraisal", "department", NOT_CANCELLED, kind="Bar"),
		split("Appraisals by Cycle", "Appraisal", "appraisal_cycle", NOT_CANCELLED),
	]),
	"Separation": (HR_MODULE, [
		card("Separations In Progress", "Employee Separation", [["boarding_status", "in", ["Pending", "In Process"]], *NOT_CANCELLED]),
		card("Separations Completed (This Year)", "Employee Separation", [["boarding_status", "=", "Completed"], *NOT_CANCELLED, this("resignation_letter_date", "this year")]),
		card("Unpaid Full and Final Statements", "Full and Final Statement", [["status", "=", "Unpaid"], *SUBMITTED]),
		card("Gratuity Payable", "Gratuity", [["status", "=", "Unpaid"], *SUBMITTED], "Sum", "amount"),
	], [
		trend("Separations by Month", "Employee Separation", "resignation_letter_date", NOT_CANCELLED),
		split("Separations by Department", "Employee Separation", "department", NOT_CANCELLED, kind="Bar"),
		split("Separations by Status", "Employee Separation", "boarding_status", NOT_CANCELLED, kind="Pie"),
		split("Full and Final Statements by Status", "Full and Final Statement", "status", NOT_CANCELLED, kind="Pie"),
	]),
	"Assets and Uniform": (HR_MODULE, [
		card("Assets Issued (This Month)", "Employee Asset Handover", [["transaction_type", "=", "Issue"], *SUBMITTED, this("transaction_date")]),
		card("Assets Returned (This Month)", "Employee Asset Handover", [["transaction_type", "=", "Receipt"], *SUBMITTED, this("transaction_date")]),
		card("Uniform Issues (This Month)", "Employee Uniform Issue", [*SUBMITTED, this("issue_date")]),
		card("Pending Asset Repairs", "Asset Repair", [["repair_status", "=", "Pending"], *NOT_CANCELLED]),
	], [
		trend("Asset Handovers by Month", "Employee Asset Handover", "transaction_date", SUBMITTED),
		split("Asset Handovers by Type", "Employee Asset Handover", "transaction_type", SUBMITTED, kind="Pie"),
		trend("Uniform Issue Value by Month", "Employee Uniform Issue", "issue_date", SUBMITTED, value_field="total_amount"),
		split("Uniform Issues by Department", "Employee Uniform Issue", "department", SUBMITTED, kind="Bar"),
	]),
	"Disciplinary and Grievance": (HR_MODULE, [
		card("Open Disciplinary Cases", "Disciplinary Case", [["status", "not in", ["Action Applied", "Closed"]]]),
		card("Suspended Employees", "Disciplinary Case", [["status", "=", "Suspended"]]),
		card("Open Grievances", "Employee Grievance", [["status", "=", "Open"], *NOT_CANCELLED]),
		card("Disciplinary Letters (This Month)", "Disciplinary Letter Log", [this("date_issued")]),
	], [
		trend("Disciplinary Cases by Month", "Disciplinary Case", "incident_date"),
		split("Disciplinary Cases by Status", "Disciplinary Case", "status", kind="Pie"),
		split("Disciplinary Cases by Decision", "Disciplinary Case", "decision", kind="Bar"),
		split("Grievances by Status", "Employee Grievance", "status", NOT_CANCELLED, kind="Pie"),
	]),
	# ------------------------------------------------------------------ Sales & CRM
	"Lead Enquiry": (CRM_MODULE, [
		card("New Leads (This Month)", "Lead", [this("creation")]),
		card("Open Leads", "Lead", [["status", "in", ["Lead", "Open", "Replied", "Interested"]]]),
		card("Unqualified Leads", "Lead", [["qualification_status", "=", "Unqualified"]]),
		card("Lead Assignment Rules", "Assignment Rule", [["document_type", "=", "Lead"], ["disabled", "=", 0]]),
	], [
		trend("Leads by Month", "Lead", "creation", kind="Line"),
		split("Leads by Source", "Lead", "utm_source"),
		split("Leads by Request Type", "Lead", "request_type", kind="Pie"),
		split("Leads by Owner", "Lead", "lead_owner", kind="Bar"),
	]),
	"Leads and Customers": (CRM_MODULE, [
		card("Total Leads", "Lead"),
		card("Converted Leads", "Lead", [["status", "=", "Converted"]]),
		card("Active Customers", "Customer", [["disabled", "=", 0]]),
		card("New Customers (This Month)", "Customer", [this("creation")]),
	], [
		split("Leads by Status", "Lead", "status", kind="Pie"),
		trend("New Customers by Month", "Customer", "creation"),
		split("Customers by Group", "Customer", "customer_group"),
		split("Customers by Territory", "Customer", "territory", kind="Bar"),
	]),
	"Costing and Estimation": (CRM_MODULE, [
		card("Draft Estimations", "Estimation", DRAFT),
		card("Estimations (This Month)", "Estimation", [*SUBMITTED, this("estimation_date")]),
		card("Estimated Value (This Month)", "Estimation", [*SUBMITTED, this("estimation_date")], "Sum", "grand_selling_price"),
		card("Technical Offers (This Month)", "Technical Offer", [*SUBMITTED, this("offer_date")]),
	], [
		trend("Estimations by Month", "Estimation", "estimation_date", NOT_CANCELLED),
		trend("Estimated Value by Month", "Estimation", "estimation_date", SUBMITTED, value_field="grand_selling_price", kind="Line"),
		split("Estimations by Plant Assembly", "Estimation", "plant_assembly", NOT_CANCELLED, kind="Bar"),
		trend("Technical Offers by Month", "Technical Offer", "offer_date", NOT_CANCELLED),
	]),
	"Quotation and Approval": (CRM_MODULE, [
		card("Draft Quotations", "Quotation", DRAFT),
		card("Open Quotations", "Quotation", [["status", "=", "Open"], *SUBMITTED]),
		card("Quotations Expiring This Week", "Quotation", [["status", "=", "Open"], *SUBMITTED, this("valid_till", "this week")]),
		card("Quoted Value (This Month)", "Quotation", [*SUBMITTED, this("transaction_date")], "Sum", "base_grand_total"),
	], [
		trend("Quotations by Month", "Quotation", "transaction_date", NOT_CANCELLED),
		trend("Quoted Value by Month", "Quotation", "transaction_date", SUBMITTED, value_field="base_grand_total", kind="Line"),
		split("Quotations by Status", "Quotation", "status", NOT_CANCELLED, kind="Pie"),
		split("Quotations by Approval State", "Quotation", "workflow_state", NOT_CANCELLED),
	]),
	"Deals and Sales Orders": (CRM_MODULE, [
		card("Open Deals", "Opportunity", [["status", "=", "Open"]]),
		card("Deals Won (This Month)", "Opportunity", [this("alt_won_date")]),
		card("Sales Orders to Deliver", "Sales Order", [["status", "in", ["To Deliver and Bill", "To Deliver"]], *SUBMITTED]),
		card("Order Value (This Month)", "Sales Order", [*SUBMITTED, this("transaction_date")], "Sum", "base_grand_total"),
	], [
		split("Deals by Sales Stage", "Opportunity", "sales_stage", kind="Bar"),
		split("Pipeline by Forecast Category", "Opportunity", "alt_forecast_category", [["status", "=", "Open"]], value_field="base_opportunity_amount"),
		trend("Sales Orders by Month", "Sales Order", "transaction_date", SUBMITTED),
		trend("Sales Order Value by Month", "Sales Order", "transaction_date", SUBMITTED, value_field="base_grand_total", kind="Line"),
	]),
	"Sales Activities": (CRM_MODULE, [
		card("Open Activities", "Sales Activity", [["status", "=", "Open"]]),
		card("Follow-ups Due This Week", "Sales Activity", [["follow_up_done", "=", 0], this("follow_up_date", "this week")]),
		card("Activities Completed (This Month)", "Sales Activity", [["status", "=", "Completed"], this("completed_on")]),
		card("Appointments This Week", "Appointment", [["status", "=", "Open"], this("scheduled_time", "this week")]),
	], [
		trend("Sales Activities by Month", "Sales Activity", "activity_date"),
		split("Sales Activities by Type", "Sales Activity", "activity_type"),
		split("Sales Activities by Owner", "Sales Activity", "activity_owner", kind="Bar"),
		split("Call Results", "Sales Activity", "call_result", [["activity_type", "=", "Call"]], kind="Pie"),
	]),
	"Campaigns": (CRM_MODULE, [
		card("Active Campaigns", "Campaign", [["alt_status", "=", "Active"]]),
		card("Planned Campaigns", "Campaign", [["alt_status", "=", "Planned"]]),
		card("Active Campaign Budget", "Campaign", [["alt_status", "=", "Active"]], "Sum", "alt_budget"),
		card("Campaign Income", "Campaign", [["alt_status", "in", ["Active", "Completed"]]], "Sum", "alt_income"),
	], [
		split("Campaigns by Status", "Campaign", "alt_status", kind="Pie"),
		split("Campaigns by Type", "Campaign", "alt_campaign_type"),
		split("Leads by Campaign", "Lead", "utm_campaign", kind="Bar"),
		trend("Campaign Spend by Month", "Campaign", "alt_start_date", value_field="alt_actual_cost"),
	]),
	"Forecast and Commission": (CRM_MODULE, [
		card("Forecast (This Quarter)", "Sales Forecast", [*SUBMITTED, this("period_start", "this quarter")], "Sum", "total_forecast"),
		card("Closed Won (This Quarter)", "Sales Forecast", [*SUBMITTED, this("period_start", "this quarter")], "Sum", "total_closed_won"),
		card("Commission Earned (This Month)", "Commission Ledger Entry", [["reversed", "=", 0], this("posting_date")], "Sum", "base_amount"),
		card("Commission Paid (This Year)", "Commission Payout", [*SUBMITTED, this("posting_date", "this year")], "Sum", "total_payable"),
	], [
		split("Forecast by Sales Person", "Sales Forecast", "sales_person", SUBMITTED, value_field="total_forecast", kind="Bar"),
		trend("Closed Won by Month", "Sales Forecast", "period_start", SUBMITTED, value_field="total_closed_won", kind="Line"),
		split("Commission by Sales Person", "Commission Ledger Entry", "sales_person", [["reversed", "=", 0]], value_field="base_amount", kind="Bar"),
		trend("Commission by Month", "Commission Ledger Entry", "posting_date", [["reversed", "=", 0]], value_field="base_amount"),
	]),
}


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------
def _filters_json(doctype, filters):
	return json.dumps([[doctype, *f] for f in filters])


def _ensure_card(spec, module):
	name = spec["label"]
	if frappe.db.exists("Number Card", name):
		return name
	doc = frappe.get_doc({
		"doctype": "Number Card",
		"name": name,
		"label": name,
		"type": "Document Type",
		"document_type": spec["document_type"],
		"function": spec["function"],
		"aggregate_function_based_on": spec["field"],
		"filters_json": _filters_json(spec["document_type"], spec["filters"]),
		"is_public": 1,
		"is_standard": 0,
		"module": module,
	})
	doc.insert(ignore_permissions=True)
	return doc.name


def _ensure_chart(spec, module):
	name = spec["chart_name"]
	if frappe.db.exists("Dashboard Chart", name):
		return name
	values = {k: v for k, v in spec.items() if k != "filters" and v is not None}
	doc = frappe.get_doc({
		"doctype": "Dashboard Chart",
		**values,
		"filters_json": _filters_json(spec["document_type"], spec["filters"]),
		"is_public": 1,
		"is_standard": 0,
		"module": module,
	})
	doc.insert(ignore_permissions=True)
	return doc.name


def _usable(doctype, *fields):
	"""Skip a card or chart whose DocType or field is not on this site (an app not installed)."""
	if not frappe.db.exists("DocType", doctype):
		return False
	meta = frappe.get_meta(doctype)
	return all(not f or f in frappe.model.default_fields or meta.has_field(f) for f in fields)


def ensure_dashboards():
	for dashboard, (module, cards, charts) in DASHBOARDS.items():
		existing = frappe.get_doc("Dashboard", dashboard) if frappe.db.exists("Dashboard", dashboard) else None
		# the admin's once it has content; an empty one (e.g. an earlier run skipped it) is filled
		if existing and (existing.cards or existing.charts):
			continue
		card_names = [
			_ensure_card(c, module) for c in cards
			if _usable(c["document_type"], c["field"], *(f[0] for f in c["filters"]))
		]
		chart_names = [
			_ensure_chart(c, module) for c in charts
			if _usable(c["document_type"], c.get("based_on"), c.get("value_based_on"),
				c.get("group_by_based_on"), c.get("aggregate_function_based_on"), *(f[0] for f in c["filters"]))
		]
		doc = existing or frappe.get_doc({"doctype": "Dashboard", "dashboard_name": dashboard, "module": module, "is_standard": 0})
		doc.set("cards", [{"card": name} for name in card_names])
		doc.set("charts", [{"chart": name, "width": "Half"} for name in chart_names])
		doc.save(ignore_permissions=True)


def point_home_cards():
	"""HR & Payroll / CRM home cards still on the old default: open the new sidebars instead."""
	if not frappe.db.exists("DocType", "Alantech Home Link"):
		return
	for label, ((old_type, old_target), (new_type, new_target)) in HOME_CARDS.items():
		frappe.db.set_value(
			"Alantech Home Link",
			{"parentfield": "modules", "label": label, "link_type": old_type, "target": old_target},
			{"link_type": new_type, "target": new_target},
			update_modified=False,
		)


def execute():
	# no commit here: migrate commits after its hooks, and tests roll back
	ensure_dashboards()
	point_home_cards()
