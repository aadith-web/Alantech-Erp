app_name = "alantech_erp"
app_title = "AlanTech"
app_publisher = "JincyTricta"
app_description = "ERP Platform"
app_email = "jincy@tricta.com"
app_license = "mit"
app_logo_url = "/assets/alantech_erp/images/alantech-logo.png"
# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "AlanTech ERP",
# 		# "logo": "/assets/crm/images/logo.svg",
# 		"title": "AlanTech ERP",
# 		"route": "/core",
# 	}
# ]

website_context = {
	"footer_powered": "AlanTech ERP",
	"favicon": "/assets/alantech_erp/images/alantech-favicon.png",
	"splash_image": "/assets/alantech_erp/images/alantech-logo.png",
	"banner_image": "/assets/alantech_erp/images/alantech-logo.png",
	"navbar_logo": "/assets/alantech_erp/images/alantech-logo.png",
}

# Includes in <head>
# ------------------

# Desk assets are served with Cache-Control max-age=12h and no version in the URL, so after an
# update browsers kept running the old files. ?v=<file modified time> changes the URL whenever a
# file changes (picked up on bench build / clear-cache / restart, which reload hooks).
import os as _os

_PUBLIC = _os.path.join(_os.path.dirname(__file__), "public")


def _versioned(path):
	try:
		mtime = int(_os.path.getmtime(_os.path.join(_PUBLIC, path.split("/assets/alantech_erp/", 1)[1])))
	except (OSError, IndexError):
		return path
	return f"{path}?v={mtime}"


# include js, css files in header of desk.html
app_include_css = [
	_versioned("/assets/alantech_erp/css/alantech_tokens.css"),
	_versioned("/assets/alantech_erp/css/alantech_desk.css"),
        "/assets/alantech_erp/js/alantech_documents.js",
]
# app_include_js = "/assets/alantech_erp/js/alantech_erp.js"
# All desk scripts are concatenated into one file to cut HTTP requests.
# Source files live in public/js; regenerate with scripts/build_desk_bundle.sh after editing them.
# Order inside the bundle matches the original list:
#   csrf_bridge (window.csrf_token), employee_profile_upload, phone_control, name_letters_only
#   (person names: no digits, setup/person_names.py), customer_quick_entry,
#   checkin_reminder (HR-F02), notification_read (ClickUp 14yr2e57yr3), employee_company_policy_list,
#   asset_assign_override, sales_activity (CRM C10), loan_applicant_name, list_actions,
#   list_check_toggle (HRMS list views: Check columns are clickable switches that save the record),
#   modal_stack (a popup opened from another one stacks above it, with its own overlay),
#   employee_profile_assets (request and returned history), asset_assign_override, asset_request_give, sales_activity (CRM C10), loan_applicant_name, list_actions,
#   employee_hub_fallback, naming_series_hidden (Series never shown, setup/naming_series.py),
#   unsaved_guard (no browser "Reload site?" dialog on refresh or leaving the desk),
#   save_confirm (Save on a Draft document asks "Do you want to save the changes?"),
#   form_drawer (new records open in a right-side drawer), link_create_keep_scroll (Link field "Create a new":
#   the form keeps its scroll position after Save), bulk_menus (Bulk Actions > Menus for
#   administrators on saved documents, not lists), country_dropdown (Country fields list every
#   country), drawer_table_cards, grid_row_views (row
#   details view + row editor for child tables), name_field_edit (rename via the name field)
#   unique_banners (the same message is shown once at the top of a form, whoever adds it),
#   ... ess_my_profile (Employee Self Service > My Profile opens the user's own Employee)
#   ess_own_records (Employee Self Service lists show the signed-in user's own records only)
#   ess_appraisal (ESS Appraisal: no Add, no edit, Submit Self Appraisal dialog)
#   ess_announcements (ESS Note shown as Announcements; no Add for Note and Training Event)
#   ess_attendance (ESS Attendance: no Add / Mark Attendance, Check In / Check Out button)
#   sidebar_header_menu (sidebar header menu: no Modules / Edit Sidebar / Help)
#   sidebar_accordion (sidebar: menu groups start closed, one open at a time, active row opened and scrolled into view)
#   connections_button (Salary Structure, Attendance, Leave, Shift, Payroll Period: links as a header Connections dropdown)
#   connections_sidebar (forms without a Connections tab: its cards at the bottom of the right side panel)
#   profile_first_name (Employee profile: "Only <first name> and HR" on the private section)
app_include_js = [
    _versioned("/assets/alantech_erp/js/alantech_desk_bundle.js"),
    # Open Tasks on the Activities tab: status pill and task details popup with Edit (crm_task_details.js)
    _versioned("/assets/alantech_erp/js/crm_task_details.js"),
    # Loading indicator for pages and views (public/js/page_loading.js)
    _versioned("/assets/alantech_erp/js/page_loading.js"),
    # Notification bell beside the user name and role (public/js/notification_bell.js)
    _versioned("/assets/alantech_erp/js/notification_bell.js"),
    # Footer total for Quantity columns in child tables (public/js/grid_quantity_total.js)
    _versioned("/assets/alantech_erp/js/grid_quantity_total.js"),

    # Kanban settings: field pickers show labels, not field names (public/js/kanban_field_labels.js)
    _versioned("/assets/alantech_erp/js/kanban_field_labels.js"),
    # Sidebar: no "Switch to Frappe CRM" banner (public/js/hide_frappe_crm_banner.js)
    _versioned("/assets/alantech_erp/js/hide_frappe_crm_banner.js"),
    # Item discount on a rate typed by hand, every priced document (public/js/item_discount.js)
    _versioned("/assets/alantech_erp/js/item_discount.js"),
    # Customer address / phone problems shown when the customer is picked (public/js/party_check.js)
    _versioned("/assets/alantech_erp/js/party_check.js"),
    _versioned("/assets/alantech_erp/js/leave_pending_reminder.js"),
    _versioned("/assets/alantech_erp/js/msme_notification.js"),

]

# include js, css files in header of web template
# versioned like the desk files: the browser caches /assets for 12 hours, so an edit (e.g. the login
# loading indicator) would otherwise not reach the login page until that cache expires
web_include_css = [
	_versioned("/assets/alantech_erp/css/alantech_tokens.css"),
	_versioned("/assets/alantech_erp/css/alantech_web.css"),
]
web_include_js = [_versioned("/assets/alantech_erp/js/alantech_desk.js")]
# web_include_js = "/assets/alantech_erp/js/alantech_web.js"

# web_include_js = "/assets/alantech_erp/js/alantech_web.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "alantech_erp/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}
doctype_js = {
    # previous From Date refused when picked (setup/backdated_leave.py)
    "Leave Application": "public/js/leave_application.js",
    # Approval Steps fill the States and Transitions (setup/approval_workflow.py)
    "Workflow": "public/js/workflow.js",
    # Income Tax Slab filled as soon as the From Date is set (setup/income_tax_slab.py)
    "Salary Structure Assignment": "public/js/salary_structure_assignment.js",
    # Lead Inactivity: how many leads the chosen days would move (sales/lead_inactivity.py)
    "CRM Settings": "public/js/crm_settings.js",
    # Role Profile roles editor for user managers, not only System Manager (setup/user_management.py)
    "Role Profile": "public/js/role_profile.js",
    # Edit Category Chain button on a Category form: the same dialog as the list (setup/item_category_chain.py)
    "Item Category Master": "public/js/item_category_master_list.js",
    # Raw material items: Category > Sub > Micro picks, the code and attribute inputs (setup/item_classification.py)
    "Item": "public/js/item.js",
    # Publish a classification, its attribute values, copy values (alantech/doctype/item_classification)
    "Item Classification": "public/js/item_classification.js",
    # Disciplinary Case picker on a grievance (ClickUp 14yr2e58rwy)
    "Employee Grievance": "public/js/employee_grievance.js",
    # Grade / Sub Band / Amount on Employee Promotion (ClickUp 14yr2e58nc6)
    "Employee Promotion": "public/js/employee_promotion.js",
    # "Create Promotion" on a submitted Appraisal (ClickUp 14yr2e58nc7)
    "Appraisal": "public/js/appraisal.js",
    # Goal > Scorecard Objective picker, filtered by Appraisal Cycle (ClickUp 14yr2e58rx2);
    # weight total headline, objective from the parent goal (ClickUp 14yr2e58rx3)
    "Goal": "public/js/goal.js",
    # Create As Grouped Asset / Single Asset (ClickUp 14yr2e58hv1)
    "Asset": "public/js/asset.js",
    # Return request: Asset Inspection before approval, received with an Employee Asset Handover
    # (ClickUp 14yr2e58th7)
    "Asset Request": "public/js/asset_request.js",
    "Employee": "public/js/employee.js",
    # Sub Bands table: enabled Sub Bands only (ClickUp 14yr2e586v1)
    "Employee Grade": "public/js/employee_grade.js",
    # Preview Salary Slip in Bulk Actions instead of Actions
    "Salary Structure": "public/js/salary_structure.js",
    # Actions (See CTC Break-up, Preview Salary Slip) inside Bulk Actions
    "Salary Structure Assignment": "public/js/salary_structure_assignment.js",
    # View Ledger and View Leave Balance inside Bulk Actions
    "Leave Allocation": "public/js/leave_allocation.js",
    "Lead": "public/js/lead.js",
    # Address Title is filled automatically from the linked party, so it is not shown (public/js/address.js)
    "Address": "public/js/address.js",
    # Emails and numbers in one table (public/js/contact.js)
    "Contact": "public/js/contact.js",
    "Opportunity": "public/js/opportunity.js",
    "Quotation": "public/js/quotation.js",
    "Purchase Order": "public/js/purchase_order.js",
    # Delivery Date mandatory with the Order Types of sales/order_type.py
    "Sales Order": "public/js/sales_order.js",
    "Customer": "public/js/customer.js",
    # live cost sheet calculation of the Estimation form
    "Estimation": "public/js/estimation_pricing.js",
    # approver lookup without an employee yet (Frappe v16 link validation)
    "Shift Request": "public/js/shift_request.js",
    # view-only Holiday List for employees
    "Holiday List": "public/js/holiday_list.js",
    # compact Condition box in the Taxable Salary Slabs table
    "Income Tax Slab": "public/js/income_tax_slab.js",
    # one summary of the users created by an Employee import
    "Data Import": "public/js/data_import.js",
    # asterisk on collection offset sequences Lending requires when the Company has none
    "Loan Product": "public/js/loan_product.js",
    # Loan Eligibility check list rendered as a table, not raw HTML text
    "Loan Application": "public/js/loan_application.js",
    # hides Create > Loan Disbursement from users who cannot disburse
    "Loan": "public/js/loan.js",
    "Employee Checkin": "public/js/employee_checkin.js",
    # Campaign owner, budget, costs, child campaigns and results (CRM C36)
    "Campaign": "public/js/campaign.js",
    # Pending supplier bills popup on a supplier payment
    "Payment Entry": "public/js/payment_entry.js",
    # Permissions, Password, Create User Email and Impersonate inside Bulk Actions (public/js/user.js)
    "User": "public/js/user.js",
    "BOM": "public/js/bom.js",
}
extend_doctype_class = {
    # a previous date: HR Manager for other employees only (setup/backdated_leave.py)
    "Leave Application": "alantech_erp.setup.backdated_leave.AlantechLeaveApplication",
    # "Create User Automatically" without an email: no user, no error (setup/employee_user.py)
    "Employee": "alantech_erp.setup.employee_user.AlantechEmployee",
    # Order Type list: Export / Project / International / Trading / Service Sales Order (sales/order_type.py)
    # ItemTaxes on every sales and purchase document: the tax lines come from the Tax of each item (sales/item_taxes.py)
    "Sales Order": ["alantech_erp.sales.order_type.AlantechSalesOrder", "alantech_erp.sales.item_taxes.ItemTaxes"],
    "Delivery Note": "alantech_erp.sales.item_taxes.ItemTaxes",
    "Sales Invoice": "alantech_erp.sales.item_taxes.ItemTaxes",
    "Supplier Quotation": "alantech_erp.sales.item_taxes.ItemTaxes",
    "Purchase Order": "alantech_erp.sales.item_taxes.ItemTaxes",
    "Purchase Receipt": "alantech_erp.sales.item_taxes.ItemTaxes",
    "Purchase Invoice": "alantech_erp.sales.item_taxes.ItemTaxes",
    # who changed the status, also when the system did (setup/change_log.py; Lead: sales/lead.py)
    # Deal: also "Revised required" while the quotation is active (sales/deal.py)
    "Opportunity": ["alantech_erp.setup.change_log.StatusTrail", "alantech_erp.sales.deal.RevisionStatus"],
    "Quotation": ["alantech_erp.setup.change_log.StatusTrail", "alantech_erp.sales.item_taxes.ItemTaxes"],
    "Customer": "alantech_erp.setup.change_log.CustomerTrail",
    # milestones without percentages (setup/payment_milestones.py)
    "Payment Terms Template": "alantech_erp.setup.payment_milestones.AlantechPaymentTermsTemplate",
}
# Employee import summary (setup/employee_user.py): Employee.on_update clears the whole cache
persistent_cache_keys = ["alt_employee_import_notes|*"]
doctype_list_js = {
    # Open / Approved / Rejected / Asset Pending instead of Draft / Submitted
    "Asset Request": "public/js/asset_request_list.js",
    # "Create Category Chain": a Category with its Sub and Micro Categories in one save (setup/item_category_chain.py)
    "Item Category Master": "public/js/item_category_master_list.js",
    "Employee": "public/js/employee_list.js",
    # Clear all: marks the user's unread notifications read (public/js/notification_log_list.js)
    "Notification Log": "public/js/notification_log_list.js",
    # Bulk Upload: many policy files at once, each one policy (alantech/doctype/company_policy)
    "Company Policy": "public/js/company_policy_list.js",
    # Search records box also finds Mobile No / WhatsApp (sales lead list)
    "Lead": "public/js/lead_list.js",
    # the Lead list's columns
    "Customer": "public/js/customer_list.js",
    "Opportunity": "public/js/opportunity_list.js",
    "Holiday List Assignment": "public/js/holiday_list_assignment_list.js",
    # Add Loan lists the Approved Loan Applications without a Loan (HR-F05-x)
    "Loan": "public/js/loan_list.js",
    # Add Loan Disbursement lists the Sanctioned loans waiting to be paid out (HR-F05-x)
    "Loan Disbursement": "public/js/loan_disbursement_list.js",
    "Employee Checkin": "public/js/employee_checkin_list.js",
    # enabled roles by default (ClickUp 14yr2e5942j)
    "Role": "public/js/role_list.js",
    # delete icon per row with a confirmation (ClickUp 14yr2e597h6)
    "Employee Grade": "public/js/employee_grade_list.js",
    # Status switch (enable / disable) on each row
    "Gratuity Rule": "public/js/gratuity_rule_list.js",
}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "alantech_erp/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

jinja = {
    # print formats Alantech Technical Offer / Alantech Proposal / Alantech Cost Sheet
    "methods": [
        "alantech_erp.proposal.printing.get_offer_context",
        "alantech_erp.proposal.printing.get_cost_sheet_context",
        # Offer Letter / Appointment Letter
        "alantech_erp.setup.employee_address.employee_letter_address",
        # Appointment Letter salary break-up
        "alantech_erp.salary_print.get_salary_breakup",
    ],
}

# Installation
# ------------

# before_install = "alantech_erp.install.before_install"
# after_install = "alantech_erp.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "alantech_erp.uninstall.before_uninstall"
# after_uninstall = "alantech_erp.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "alantech_erp.utils.before_app_install"
# after_app_install = "alantech_erp.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "alantech_erp.utils.before_app_uninstall"
# after_app_uninstall = "alantech_erp.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "alantech_erp.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["alantech_erp.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# Sales records by the Sales Person tree (alantech_erp/sales/hierarchy.py): engineers see their
# own, managers their team's, the Sales Director everything
_SALES_HIERARCHY = "alantech_erp.sales.hierarchy"
permission_query_conditions = {
	
    # Approval Delegation: the approver's own, and those given to the user
    "Approval Delegation": "alantech_erp.alantech.doctype.approval_delegation.approval_delegation.get_permission_query_conditions",
    # Employee record (Overview tab): own record only, unless HR / MD / Finance / Admin (setup/employee_access.py)
    "Employee": "alantech_erp.setup.employee_access.get_permission_query_conditions",
    # Salary Adjustment: HR and the employee's reporting manager only (ClickUp 14yr2e58rx8)
    "Salary Adjustment": "alantech_erp.alantech.doctype.salary_adjustment.salary_adjustment.get_permission_query_conditions",
    "Document": "alantech_erp.alantech.doctype.document.document.get_permission_query_conditions",
	"Session Log": "alantech_erp.alantech.doctype.session_log.session_log.get_permission_query_conditions",
	"Holiday List": "alantech_erp.setup.shifts.holiday_list_query_conditions",
	"Company Policy": "alantech_erp.alantech.doctype.company_policy.company_policy.get_permission_query_conditions",
	# Employee Loan Rules (LR-09): employees see only their own loan applications and loans
	"Loan Application": "alantech_erp.setup.loan_permissions.loan_application_query_conditions",
	"Loan": "alantech_erp.setup.loan_permissions.loan_query_conditions",
	"Salary Structure Assignment": "alantech_erp.setup.salary_access.salary_structure_assignment_query_conditions",
	"Salary Slip": "alantech_erp.setup.salary_access.salary_slip_query_conditions",
	"Lead": f"{_SALES_HIERARCHY}.lead_query",
	"Customer": f"{_SALES_HIERARCHY}.customer_query",
	"Opportunity": f"{_SALES_HIERARCHY}.opportunity_query",
	"Estimation": f"{_SALES_HIERARCHY}.estimation_query",
	"Technical Offer": f"{_SALES_HIERARCHY}.technical_offer_query",
	"Quotation": f"{_SALES_HIERARCHY}.quotation_query",
	"Sales Order": f"{_SALES_HIERARCHY}.sales_order_query",
	"Sales Activity": f"{_SALES_HIERARCHY}.sales_activity_query",
	# a Sales Engineer / Manager sees the forecasts of their own part of the tree
	"Sales Forecast": "alantech_erp.sales.forecast.sales_forecast_query",
	# HR imports employees: only imports into doctypes the user may import
	"Data Import": "alantech_erp.setup.data_import_permissions.get_permission_query_conditions",
	# employees see only their own notice period
	"Employee Notice Period": "alantech_erp.alantech.doctype.employee_notice_period.employee_notice_period.get_permission_query_conditions",
	# Disciplinary Case: HR and the assigned investigator; the employee only once closed (14yr2e58rwt)
	"Disciplinary Case": "alantech_erp.alantech.doctype.disciplinary_case.disciplinary_case.get_permission_query_conditions",
	# issued letters: whoever can read the case (14yr2e58rwv)
	"Disciplinary Letter Log": "alantech_erp.alantech.doctype.disciplinary_letter_log.disciplinary_letter_log.get_permission_query_conditions",
	# Uniform Reissue Request: HR all; the employee their own; the store Approved / Issued ones (14yr2e590xt)
	"Uniform Reissue Request": "alantech_erp.alantech.doctype.uniform_reissue_request.uniform_reissue_request.get_permission_query_conditions",
	"Employee Asset Handover": "alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover.get_permission_query_conditions",
	"Leave Application": "alantech_erp.setup.leave_validation.leave_query_conditions",
}
has_permission = {

    "Approval Delegation": "alantech_erp.alantech.doctype.approval_delegation.approval_delegation.has_permission",
    # Employee record (Overview tab): own record only, unless HR / MD / Finance / Admin (setup/employee_access.py)
    "Employee": "alantech_erp.setup.employee_access.has_permission",
    "Salary Adjustment": "alantech_erp.alantech.doctype.salary_adjustment.salary_adjustment.has_permission",
	"Document": "alantech_erp.alantech.doctype.document.document.has_permission",
	"Session Log": "alantech_erp.alantech.doctype.session_log.session_log.has_permission",
	"Holiday List": "alantech_erp.setup.shifts.holiday_list_has_permission",
	"Company Policy": "alantech_erp.alantech.doctype.company_policy.company_policy.has_permission",
	"Loan Application": "alantech_erp.setup.loan_permissions.has_permission",
	"Loan": "alantech_erp.setup.loan_permissions.has_permission",
	"Salary Structure Assignment": "alantech_erp.setup.salary_access.has_permission",
	"Salary Slip": "alantech_erp.setup.salary_access.has_permission",
	"Data Import": "alantech_erp.setup.data_import_permissions.has_permission",
	"Employee Notice Period": "alantech_erp.alantech.doctype.employee_notice_period.employee_notice_period.has_permission",
	"Disciplinary Case": "alantech_erp.alantech.doctype.disciplinary_case.disciplinary_case.has_permission",
	"Disciplinary Letter Log": "alantech_erp.alantech.doctype.disciplinary_letter_log.disciplinary_letter_log.has_permission",
	"Uniform Reissue Request": "alantech_erp.alantech.doctype.uniform_reissue_request.uniform_reissue_request.has_permission",
	"Employee Asset Handover": "alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover.has_permission",
	"Leave Application": "alantech_erp.setup.leave_validation.leave_has_permission",
	**{
		doctype: f"{_SALES_HIERARCHY}.has_permission"
		for doctype in (
			"Lead", "Customer", "Opportunity", "Estimation", "Technical Offer", "Quotation", "Sales Order", "Sales Activity",
		)
	},
}
# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }
override_doctype_class = {
    # Raw material items: code and name from the Micro Category (setup/item_classification.py)
    "Item": "alantech_erp.setup.item_classification.AlantechItem",
    # Module-wise bell notifications and duplicate check (setup/notification_routing.py)
    "Notification Log": "alantech_erp.setup.notification_routing.AlantechNotificationLog",
    # Employee import: unused rows of the Series-pre-filled template are skipped (setup/employee_import.py)
    "Data Import": "alantech_erp.setup.employee_import.AlantechDataImport",
    # a grouped asset can be returned by the employee who holds it (ClickUp 14yr2e58t39,
    # setup/employee_profile_assets.py)
    "Asset Request": "alantech_erp.setup.employee_profile_assets.AlantechAssetRequest",
    # year-end KPI / competence ratings in the Goal and Final Score, Overall Rating (ClickUp 14yr2e58rx6,
    # setup/year_end_appraisal.py)
    "Appraisal": "alantech_erp.setup.year_end_appraisal.AlantechAppraisal",
    # no Contact for a Lead without Mobile No or Email ID (sales/lead.py)
    "Lead": "alantech_erp.sales.lead.AlantechLead",
    # uniform / asset recovery deductions of a Left employee, after the Relieving Date (ClickUp 14yr2e595ga,
    # setup/recovery_additional_salary.py)
    "Additional Salary": "alantech_erp.setup.recovery_additional_salary.AlantechAdditionalSalary",
}

# Employee import: every error of the file listed together before importing (ClickUp 14yr2e587b3,
# setup/employee_import_check.py)
data_import_providers = {
    "Employee": "alantech_erp.setup.employee_import_check.EmployeeImportProvider",
}

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

fixtures = [
    {"dt": "Print Format", "filters": [["name", "in", ["Offer Letter", "Appointment Letter"]]]},
    {"dt": "Letter Head", "filters": [["name", "in", ["AlanTech"]]]},
    {"dt": "Dashboard Chart", "filters": [["name", "in", ["Attendance Count"]]]},
    # one Custom Field entry only: every entry of a doctype exports to the same
    # fixtures/custom_field.json, so a second entry overwrites the first
    {"dt": "Custom Field", "or_filters": [
        ["fieldname", "like", "alt\\_%"],
        ["name", "in", [
          "Salary Detail-custom_overtime_hours",
          "Salary Detail-custom_ot_type",
          "Event-custom_call_type",
          "Event-custom_call_purpose",
          "Event-custom_call_result",
          "Event-custom_section_break_i4ir3",
          "Event-custom_section_break_fxv5g",
          "Employee-custom_ref_no",
          "Employee-custom_job_description",
          "Employee-custom_employee_location",
          "Company-custom_hr_signatory_name",
          "Company-custom_hr_email",
          "Company-custom_hr_office_address",
          "Employee Promotion-branch",
          "Employee Promotion-location",
          "Holiday-custom_holiday_type",
        ]],
    ]},
         {"dt": "Property Setter", "or_filters": [
        ["name", "like", "%alt\\_%"],
        ["name", "=", "Event-main-field_order"],
        ["name", "=", "Gender-main-allow_rename"],
        ["name", "=", "Customer-main-quick_entry"],
        ["name", "in", [
            "Contact-main-quick_entry",
            "Address-main-quick_entry",
            "Customer Group-main-quick_entry",
            "Supplier-main-quick_entry",
        ]],
        ["name", "=", "Quotation-main-default_print_format"],
        ["name", "=", "Sales Order-main-default_print_format"],
        ["name", "=", "Salary Slip-main-default_print_format"],
        ["name", "=", "Sales Invoice-main-default_print_format"],
        ["name", "=", "Delivery Note-main-default_print_format"],
        ["name", "=", "Purchase Order-main-default_print_format"],
        ["name", "=", "Purchase Invoice-main-default_print_format"],
        # User form: First / Middle / Last Name on one row, Email after them
        ["name", "=", "User-main-field_order"],
        # Gratuity Rule form: Disable after Minimum Year for Gratuity, not in a section of its own
        ["name", "=", "Gratuity Rule-main-field_order"],
        # Gratuity Rule list: Status switch column (public/js/gratuity_rule_list.js)
        ["name", "=", "Gratuity Rule-disable-in_list_view"],
        ["name", "in", [
            "Employee-employment_type-label",
            "Employee-employee_number-label",
            "Customer-territory-default",
            "Lead-middle_name-hidden",
        ]],
        ["name", "like", "Employee-%-in_standard_filter"],
        ["name", "=", "Attendance-working_hours-in_list_view"],
    ]},
    # not the approval workflows: a fixture replaces the site's record on every migrate, which would
    # reset their Approval Steps (created and rebuilt by setup/approval_workflow.py)
    {"dt": "Workflow", "filters": [["name", "not in", ["ALT Quotation Approval", "ALT Purchase Order Approval"]], ["alt_built_from_steps", "=", 0]]},
    {"dt": "Workflow State"},
    {"dt": "Workflow Action Master"},
    {"dt": "Role", "filters": [["name", "in", ["Proposal Engineer", "Design Engineer", "Quotation Level 2 Approver"]]]},
    # org chart posts only (AIS-MS-TP-01): ERPNext's sample designations are deleted
    # (patches/v16/remove_sample_designations.py) and must not come back with the fixtures
    {"dt": "Designation", "filters": [["name", "not in", [
        "Accountant", "Administrative Assistant", "Administrative Officer", "Analyst", "Associate",
        "Business Analyst", "Business Development Manager", "Chief Executive Officer",
        "Chief Financial Officer", "Chief Operating Officer", "Chief Technology Officer", "Consultant",
        "Customer Service Representative", "Designer", "Engineer", "Executive Assistant",
        "Head of Marketing and Sales", "Manager", "Marketing Specialist", "President", "Product Manager",
        "Project Manager", "Researcher", "Sales Representative", "Secretary", "Software Developer",
        "Vice President",
    ]]]},
    {"dt": "Department", "filters": [["name", "!=", "All Departments"]]},
    {"dt": "Client Script", "filters": [["name", "in", [
    "Notification List Subject Format",
    "Customer - Hide Create Options",
    "Lead - Not Qualified Notes",
    ]]]},
      {"dt": "Shift Type", "filters": [["name", "in", [
        "General Shift",
        "12 Hour Shift",
    ]]]},
    {"dt": "Document Type Master"},
    {
    "dt": "Email Template",
    "filters": [
        ["name", "=", "MSME Payment Reminder"]
    ]
},
    
]

doc_events = {
    # a colour for every industry (setup/industry_colors.py)
    "Industry Type": {"before_insert": "alantech_erp.setup.industry_colors.before_insert"},
    # Tax and the item's tax table are kept the same (setup/item_tax_form.py)
    "Item": {"validate": "alantech_erp.setup.item_tax_form.item_validate"},
    # Approval Request: one log of every approval step (sales/approval_request.py)
    "*": {
        "on_update": "alantech_erp.sales.approval_request.on_update",
        # documents with a workflow built from Approval Steps (setup/approval_steps.py)
        "validate": "alantech_erp.setup.approval_steps.validate",
        "before_submit": "alantech_erp.setup.approval_steps.only_through_workflow",
        "before_cancel": "alantech_erp.setup.approval_steps.only_through_workflow",
    },
    # Employee list Uniform Status & Kit (setup/employee_uniform_status.py)
    "Employee Uniform Issue": {
        "on_submit": "alantech_erp.setup.employee_uniform_status.uniform_issue_on_change",
        "on_cancel": "alantech_erp.setup.employee_uniform_status.uniform_issue_on_change",
    },
    "Uniform Issue Settings": {
        "on_update": "alantech_erp.setup.employee_uniform_status.settings_on_update",
    },
    # Appraisal: self appraisal by the appraisee only; KRAs / feedback by HR or reporting manager
    # Competence objectives: grade, weights 100%, who may change them (ClickUp 14yr2e58rx4)
    "Appraisal": {
        "before_validate": "alantech_erp.setup.appraisal_access.validate",
        "validate": [
            "alantech_erp.setup.appraisal_competence.validate",
            # Recommendation + effective date: manager / HR in review, required to Send to HR (ClickUp 14yr2e58rx7)
            "alantech_erp.setup.appraisal_recommendation.validate",
        ],
        # Appraisal Review workflow: share with the manager, notifications (ClickUp 14yr2e58rx6)
        "on_update": "alantech_erp.setup.year_end_appraisal.on_update",
        "on_submit": "alantech_erp.setup.year_end_appraisal.on_submit",
    },
    "Employee Performance Feedback": {"validate": "alantech_erp.setup.appraisal_access.validate_feedback"},
    # Goal > Scorecard Objective must belong to the goal's Appraisal Cycle (ClickUp 14yr2e58rx2)
    # Goal as KPI: objective / target / weight required, weights 100% before Submit, Goal Approval
    # workflow locks and approver access (ClickUp 14yr2e58rx3)
    "Goal": {
        "validate": [
            "alantech_erp.setup.balanced_scorecard.validate_goal",
            "alantech_erp.setup.goal_kpi.validate",
        ],
        "on_update": "alantech_erp.setup.goal_kpi.on_update",
    },
    # Single Asset: one asset per unit, the rest split off in the background (ClickUp 14yr2e58hv1)
    "Asset": {
        "on_submit": "alantech_erp.setup.asset_creation_mode.on_submit",
        # Warranty as years / months; Warranty Expiry Date = Purchase Date + Warranty (14yr2e58k7e)
        "validate": "alantech_erp.setup.asset_warranty.validate",
        "before_update_after_submit": "alantech_erp.setup.asset_warranty.validate",
    },
    # no asset Issue to a Left / relieved employee, from any document (setup/asset_movement_exit.py)
    "Asset Movement": {
        "validate": "alantech_erp.setup.asset_movement_exit.validate",
        "on_submit": "alantech_erp.setup.asset_movement_exit.on_submit",
    },
    # Return request: Asset Condition recorded by HR before approval (ClickUp 14yr2e58th7)
    # a Damaged return goes to Asset Repair on approval, and the asset is taken back on approval
    # (Receipt handover, ClickUp 14yr2e58tav); its draft repair goes on cancel
    "Asset Request": {
        # an approved request for an asset hands it over at once (setup/asset_request_issue.py)
        "validate": [
            # an employee asks for themselves only, and cannot change the Status
            "alantech_erp.setup.asset_request_employee.validate",
            "alantech_erp.setup.asset_request_return.validate",
            "alantech_erp.setup.asset_request_issue.validate",
        ],
        "on_submit": [
            "alantech_erp.setup.asset_request_return.on_submit",
            "alantech_erp.setup.asset_request_issue.on_submit",
        ],
        "before_cancel": "alantech_erp.setup.asset_request_return.before_cancel",
        "on_cancel": "alantech_erp.setup.asset_request_return.on_cancel",
    },
    # HR's notification for a return request says "asset return request" (ClickUp 14yr2e58t39)
    "Notification Log": {"before_insert": "alantech_erp.setup.employee_profile_assets.notification_before_insert"},
    # Level + Band unique across grades, one row per Sub Band, Gross Amount > 0 (ClickUp 14yr2e586v1)
    "Employee Grade": {
        "validate": "alantech_erp.setup.employee_grade.validate",
        # a new grade is named by its Grade Code, Level-Band
        "before_insert": "alantech_erp.setup.employee_grade.before_insert",
    },
    # Grade / Sub Band / Amount; Amount -> Revised CTC on submit (ClickUp 14yr2e58nc6)
    # Training cost charged to cost centers on Completed: Journal Entry (ClickUp 14yr2e58rxc)
    "Training Event": {
        "validate": "alantech_erp.setup.training_cost.validate",
        "before_update_after_submit": "alantech_erp.setup.training_cost.before_update_after_submit",
        "on_submit": "alantech_erp.setup.training_cost.sync",
        "on_update_after_submit": "alantech_erp.setup.training_cost.sync",
        "on_cancel": "alantech_erp.setup.training_cost.sync",
    },
    "Employee Promotion": {
        "validate": [
            "alantech_erp.setup.promotion_grade.validate",
            # refused unless the grade's Promotion Criteria are met (ClickUp 14yr2e58rxa)
            "alantech_erp.setup.promotion_criteria.validate",
        ],
        "before_submit": "alantech_erp.setup.promotion_grade.before_submit",
    },
    # earnings formulas written from Percentage / Percentage Of (ClickUp 14yr2e586v4)
    "Salary Structure": {
        "validate": "alantech_erp.setup.default_salary_structure.set_percentage_formulas",
        "before_update_after_submit": "alantech_erp.setup.default_salary_structure.set_percentage_formulas",
    },
    "Dashboard Chart": {"validate": "alantech_erp.install.dashboard_chart_validate"},
    # Dashboard "Show in Sidebar": the sidebar row follows the field (setup/sales_crm_dashboard.py)
    "Dashboard": {"on_update": "alantech_erp.setup.sales_crm_dashboard.on_update"},

    # Approval Steps on the Workflow: states and transitions built from them
    "Workflow": {
        "before_validate": "alantech_erp.setup.approval_workflow.generate",
        # the roles picked in an approval workflow get the rights its steps need (setup/role_needs.py)
        "on_update": [
            "alantech_erp.setup.approval_steps.workflow_saved",
            "alantech_erp.setup.role_needs.workflow_saved",
        ],
    },

    # Loan Management flow (HR-F05-x): an HR Manager is also a Loan Manager
    # + only a System Manager gives / removes admin roles (setup/user_management.py, ClickUp 14yr2e5942j)
    "User": {"validate": [
        "alantech_erp.setup.loan_roles.user_validate",
        "alantech_erp.setup.user_management.user_validate",
        # First / Middle / Last Name: letters only (setup/person_names.py)
        "alantech_erp.setup.person_names.validate_person_names",
    ]},
    "Role Profile": {"validate": "alantech_erp.setup.user_management.role_profile_validate"},
    "Role": {"validate": "alantech_erp.setup.user_management.role_validate"},
    # new Loan Products get the employee loan ledgers for accounts left blank (HR-F05-x)
    # new Loan Products get a generated Product Code, LP-0001 ... (setup/loan_product_code.py)
    "Loan Product": {"before_insert": [
        "alantech_erp.setup.loan_product_code.set_product_code",
        "alantech_erp.setup.loan_accounts.loan_product_before_insert",
    ]},
    # a Loan is made only from an Approved Loan Application (HR-F05-x)
    "Loan": {"validate": "alantech_erp.loan_rules.loan.validate"},
    # Employee Loan Rules: match the Loan Rule, run the checks, block / warn / override (LR-03, LR-05)
    "Loan Application": {
        "before_validate": "alantech_erp.loan_rules.loan_application.before_validate",
        "validate": "alantech_erp.loan_rules.loan_application.validate",
        "before_submit": "alantech_erp.loan_rules.loan_application.before_submit",
        "before_update_after_submit": "alantech_erp.loan_rules.loan_application.before_update_after_submit",
        "on_update": "alantech_erp.loan_rules.loan_application.on_update",
        "on_update_after_submit": "alantech_erp.loan_rules.loan_application.on_update_after_submit",
    },
    # a Stock Entry made by an Employee Uniform Issue is cancelled through that issue only
    "Stock Entry": {
        "before_cancel": "alantech_erp.alantech.doctype.employee_uniform_issue.employee_uniform_issue.stock_entry_before_cancel",
    },
    "Employee": {
        "before_validate": [
            "alantech_erp.setup.employee_validation.ignore_mandatory_on_create",
            # status: Active on create, Left once the Relieving Date has come (setup/employee_exit.py)
            "alantech_erp.setup.employee_exit.before_validate",
        ],
        "before_insert": [
            # blank Employee Number (form or Data Import) -> next E### number
            "alantech_erp.setup.employee_validation.set_employee_number",
            "alantech_erp.setup.employee_user.employee_before_insert",
        ],
        "after_insert": "alantech_erp.setup.employee_user.employee_after_insert",
        "validate": [
            "alantech_erp.org_structure.apply_designation_defaults",
            # Reports To: managers only (ClickUp 14yr2e57t0m)
            "alantech_erp.setup.reports_to.validate_reports_to",
            # First Name / Last Name: letters only
            "alantech_erp.setup.employee_validation.validate_employee_name",
            "alantech_erp.setup.employee_validation.validate_unique_employee",
            "alantech_erp.setup.employee_validation.validate_unique_email",
            "alantech_erp.setup.employee_validation.validate_mobile_number",
            # 18 or older on the Date of Joining
            "alantech_erp.setup.employee_validation.validate_minimum_age",
            "alantech_erp.setup.access.employee_validate",
            # after apply_designation_defaults, which may fill Reports To
            "alantech_erp.setup.approvers.employee_validate",
            "alantech_erp.setup.shifts.employee_holiday_list",
            # last: Department / Reports To may be filled from the designation above
            "alantech_erp.setup.employee_validation.validate_required_on_create",
            # Nationality (Citizen) on create, never cleared (ClickUp 14yr2e57r7h)
            "alantech_erp.setup.employee_nationality.validate_nationality",
            # Nationality India: Aadhaar + PAN mandatory; formats (ClickUp 14yr2e57r7k)
            "alantech_erp.setup.employee_nationality.validate_indian_ids",
            # Nationality UAE: Emirates ID mandatory; format, unique (ClickUp 14yr2e5945a)
            "alantech_erp.setup.employee_nationality.validate_uae_ids",
            # Passport Number format (Indian Passport for India), unique; dates (same rules as Passport documents)
            "alantech_erp.setup.employee_nationality.validate_passport",
            # First / Middle / Last Name: letters only (setup/person_names.py)
            "alantech_erp.setup.person_names.validate_person_names",
            # UAN, ESIC, IFSC, MICR, PF, bank A/C, IBAN, names: formats (setup/employee_bank_details.py)
            "alantech_erp.setup.employee_bank_details.validate_bank_details",
            # Offer Date <= Date of Joining < Confirmation Date = Joining + Probation Period
            # (setup/employee_dates.py; also fills a blank Confirmation Date, ClickUp 14yr2e57mhp)
            "alantech_erp.setup.employee_dates.validate_employment_dates",
            # withdrawn resignation: refused when the confirmed uniform deduction is in a salary slip
            "alantech_erp.alantech.doctype.uniform_deduction.uniform_deduction.employee_validate",
        ],
        "on_update": [
            # a save that left out a field failing its check says so (setup/employee_validation.py)
            "alantech_erp.setup.employee_validation.show_skipped_checks",
            "alantech_erp.org_structure.sync_user_role_profile",
            # Department / Reports To / Designation changed: user's role profile and own-record restriction
            "alantech_erp.setup.employee_user.sync_user_access",
            "alantech_erp.setup.access.employee_on_update",
            "alantech_erp.setup.approvers.employee_on_update",
            "alantech_erp.org_structure.fill_vacant_post",
            # alert HR when a resigning / leaving employee still holds assets
            "alantech_erp.alantech.doctype.employee_asset_handover.exit_alerts.employee_on_update",
            # resignation within the Uniform Deduction Period of a uniform issue -> HR confirms a
            # uniform deduction (ClickUp 14yr2e58xa2)
            "alantech_erp.alantech.doctype.uniform_deduction.uniform_deduction.employee_on_update",
            # Sales department employees get a linked Sales Person (alantech_erp.sales.sales_person)
            "alantech_erp.sales.sales_person.employee_on_update",
            "alantech_erp.setup.employee_fields.sync_user_employee_number",
            # changed Aadhaar / PAN -> the employee's Aadhaar / PAN documents (ClickUp 14yr2e57r7k)
            "alantech_erp.alantech.doctype.document.employee_numbers.update_documents",
            # reactivated employee (status back to Active) with expired documents -> warning
            "alantech_erp.alantech.doctype.document.expired_on_reactivation.employee_on_update",
            # new employee -> Employee Notice Period (default 30 days); Notice (days) kept in sync (ClickUp 14yr2e57r71)
            "alantech_erp.alantech.doctype.employee_notice_period.employee_notice_period.employee_on_update",
        ],
        "on_trash": [
            "alantech_erp.sales.sales_person.employee_on_trash",
            "alantech_erp.alantech.doctype.employee_notice_period.employee_notice_period.employee_on_trash",
        ],
    },
    "Employee Separation": {
        "after_insert": "alantech_erp.alantech.doctype.employee_asset_handover.exit_alerts.employee_separation_after_insert",
    },
    "HR Settings": {
        "on_update": [
            "alantech_erp.setup.employee_fields.show_employee_number_in_list",
            # "name by Naming Series" shows Series again: hide it (setup/naming_series.py)
            "alantech_erp.setup.naming_series.hide_all",
        ],
    },
    # Series hidden on every DocType: these settings show it again when saved (setup/naming_series.py)
    # Lead Inactivity days (sales/lead_inactivity.py)
    "CRM Settings": {"validate": "alantech_erp.sales.lead_inactivity.validate_settings"},
    "Selling Settings": {"on_update": "alantech_erp.setup.naming_series.hide_all"},
    "Buying Settings": {"on_update": "alantech_erp.setup.naming_series.hide_all"},
    "Stock Settings": {"on_update": "alantech_erp.setup.naming_series.hide_all"},
    "Salary Slip": {
        "validate": [
            "alantech_erp.overtime_utils.add_overtime_components",
            # hand-made slip: employee payroll fields filled (setup/employee_payroll_fields.py)
            "alantech_erp.setup.employee_payroll_fields.salary_slip_validate",
        ],
    },
    # Employee Mandatory Fields part 2: no payroll for an employee missing payroll fields
    # (setup/employee_payroll_fields.py, ClickUp 14yr2e57mhp)
    "Salary Structure Assignment": {
        # Income Tax Slab in force on the From Date, when empty (ClickUp 14yr2e589ev). before_validate:
        # HRMS's validate refuses an empty slab when the structure has a tax component.
        "before_validate": [
            "alantech_erp.setup.income_tax_slab.set_income_tax_slab",
            # Kerala when empty (setup/employment_state.py)
            "alantech_erp.setup.employment_state.set_employment_state",
        ],
        "before_submit": "alantech_erp.setup.employee_payroll_fields.salary_structure_assignment_before_submit",
        # Employee form Create / View Salary Structure button follows (ClickUp 14yr2e586v5;
        # drafts too, ClickUp 14yr2e59bna)
        "after_insert": "alantech_erp.setup.salary_structure_button.notify_change",
        "on_submit": "alantech_erp.setup.salary_structure_button.notify_change",
        "on_cancel": "alantech_erp.setup.salary_structure_button.notify_change",
        "on_trash": "alantech_erp.setup.salary_structure_button.notify_change",
    },
    "Payroll Entry": {
        "before_submit": "alantech_erp.setup.employee_payroll_fields.payroll_entry_before_submit",
    },
    "Holiday List Assignment": {
        "validate": "alantech_erp.setup.shifts.set_assignment_status",
        "before_cancel": "alantech_erp.setup.shifts.set_assignment_status",
        "on_submit": "alantech_erp.setup.shifts.sync_employee_holiday_lists",
        "on_cancel": "alantech_erp.setup.shifts.sync_employee_holiday_lists",
    },
    "File": {
        # Document files: PDF / JPG / PNG only, at most 5 MB (alantech/doctype/document/document_files.py)
        "validate": "alantech_erp.alantech.doctype.document.document_files.validate_file",
    },
    # Work Mode defaults; Regular Hours Per Day > 0 for Flexible Threshold (setup/shift_ot_fields.py)
    "Shift Type": {
        # 24-hour (End = Start) and overnight shifts; buffers fitted under 24 h (ClickUp 14yr2e58jzh)
        "before_validate": "alantech_erp.setup.shift_times.before_validate",
        "validate": "alantech_erp.setup.shift_ot_fields.validate",
    },
      "Employee Checkin": {
        # IN/OUT must alternate; a missed check-out blocks the next punch (setup/checkin_validation.py)
        "validate": "alantech_erp.setup.checkin_validation.validate",
        "after_insert": [
            "alantech_erp.alantech.doctype.session_log.builder.on_checkin",  # "On Check-out"
            # in-shift check-out: show the Check-in Reminder popup again (api/checkin_reminder.py)
            "alantech_erp.api.checkin_reminder.notify_reentry"
        ],
        # a punch edited later (Log Type set after saving, time / employee corrected) rebuilds too
        "on_update": "alantech_erp.alantech.doctype.session_log.builder.on_checkin_update",
    },
    "Leave Application": {
		"before_validate": "alantech_erp.setup.leave_workflow.leave_application_before_validate",
		"validate": "alantech_erp.setup.leave_validation.validate_leave_application",
		"on_trash": "alantech_erp.setup.leave_read_status.on_application_trash",
		# bell notifications (setup/leave_workflow.py)
		"after_insert": "alantech_erp.setup.leave_workflow.notify_new_request",
		"on_update": "alantech_erp.setup.leave_workflow.notify_status_change",
	},
	"Leave Allocation": {
		"validate": "alantech_erp.setup.leave_validation.validate_leave_allocation",
	},
	"Attendance Request": {
		"before_submit": "alantech_erp.setup.attendance_request.check_approver",  # own Leave Approver or HR
	},
    # CRM-F04 Customer Creation Management
    # Customer Type / Tax Type / lifecycle rules (alantech_erp/sales/customer.py); mobile, email,
    # GSTIN and name duplicates (alantech_erp/sales/customer_unique.py)
    "Customer": {
        "before_validate": [
            # Customer Type Partnership is not used: saved as Company (setup/customer_type.py)
            "alantech_erp.setup.customer_type.before_validate",
            # Campaign of the Lead the customer was made from (CRM C24, sales/campaign.py)
            "alantech_erp.sales.campaign.customer_before_validate",
            "alantech_erp.sales.customer.before_validate",
            "alantech_erp.sales.customer_unique.before_validate",
        ],
        "validate": [
            "alantech_erp.sales.customer_unique.validate",
            "alantech_erp.sales.customer.validate",
            # credit limit fields from the table's row (setup/customer_credit_limit.py)
            "alantech_erp.setup.customer_credit_limit.fill_from_row",
            # names of a person: letters only (setup/person_names.py)
            "alantech_erp.setup.person_names.validate_person_names",
            # Enquiry Description from the Lead (setup/enquiry_description.py)
            "alantech_erp.setup.enquiry_description.sync",
        ],
        "onload": "alantech_erp.sales.customer.onload",
        # mobile, email and company name go to the Lead it was made from (sales/lead.py customer_to_lead)
        "on_update": "alantech_erp.sales.lead.customer_on_update",
        "after_rename": "alantech_erp.sales.lead.customer_after_rename",
        # no rename once the customer has a submitted Sales Invoice
        "before_rename": "alantech_erp.sales.customer.before_rename",
    },
    # a customer's contact cannot take another customer's mobile / email
    "Contact": {
        # First Name, email and phone mandatory, except for contacts made in the background (setup/contact_mandatory.py)
        "before_validate": "alantech_erp.setup.contact_mandatory.before_validate",
        # emails and numbers in one table (setup/contact_rows.py)
        "onload": "alantech_erp.setup.contact_rows.onload",
        "validate": "alantech_erp.sales.customer_unique.contact_validate",
        "on_update": "alantech_erp.sales.customer_unique.contact_on_update",
    },
    # Email ID / Mobile No / Phone edited on a Lead go to its Contact (ERPNext only sets them on insert)
    "Lead": {
        # whether its customer has a quotation: the qualification fields show then (setup/lead_form_layout.py)
        "onload": "alantech_erp.setup.lead_form_layout.onload",
        # Mobile No / WhatsApp: country code + mobile number, as the Employee's Mobile
        "validate": [
            "alantech_erp.sales.lead.validate",
            # First / Middle / Last Name: letters only (setup/person_names.py)
            "alantech_erp.setup.person_names.validate_person_names",
            # Enquiry Description mandatory (setup/enquiry_description.py)
            "alantech_erp.setup.enquiry_description.lead_validate",
            # Industry and Territory mandatory (setup/lead_mandatory.py)
            "alantech_erp.setup.lead_mandatory.lead_validate",
            # when the status last changed (sales/lead_inactivity.py)
            "alantech_erp.sales.lead_inactivity.lead_validate",
        ],
        "on_update": [
            "alantech_erp.sales.lead.on_update",
            # the Lead's address fields make / update its Address (sales/lead.py address_on_update)
            "alantech_erp.sales.lead.address_on_update",
        ],
    },
    # Local customer: billing address in India; Overseas: outside India
    "Address": {
        "validate": "alantech_erp.sales.customer.address_validate",
        "on_update": "alantech_erp.sales.lead.address_to_lead",
    },
    # Deal: no Prospect; Sales Stage follows the quotation (alantech_erp/sales/deal.py)
    "Opportunity": {
        # made after the customer's quotation / estimation: linked to them (sales/deal_flow.py)
        "before_insert": "alantech_erp.sales.deal_flow.deal_before_insert",
        "after_insert": "alantech_erp.sales.deal_flow.deal_after_insert",
        "validate": [
            "alantech_erp.sales.deal.validate_opportunity",
            # Forecast Category / probability from the Sales Stage, Sales Person from the owner
            "alantech_erp.sales.forecast.opportunity_validate",
            # Campaign from the Quotation / party (CRM C24)
            "alantech_erp.sales.campaign.opportunity_validate",
            # Enquiry Description from the Lead (setup/enquiry_description.py)
            "alantech_erp.setup.enquiry_description.sync",
            # Expected Turnover = Amount x Probability (setup/zoho_deal.py)
            "alantech_erp.setup.zoho_deal.set_expected",
        ],
        "onload": "alantech_erp.setup.zoho_deal.set_expected",
        "on_change": "alantech_erp.setup.zoho_deal.on_change",
        # a won Deal credits commission (basis Opportunity); re-opened / lost: reversed
        "on_update": "alantech_erp.sales.forecast.opportunity_on_update",
    },
    # Prospect flow not used (alantech_erp/sales/prospect.py)
    "Prospect": {
        "before_insert": "alantech_erp.sales.prospect.before_insert",
    },
    # Sales flow: Lead -> Customer -> Estimation -> Quotation (manager + client approval) -> Sales Order
    # Purchase Order: picked operations approver (cover aware), see purchase/purchase_order.py
    "Purchase Order": {
        "validate": [
            "alantech_erp.purchase.purchase_order.validate",
            "alantech_erp.purchase.rfq_rule.validate",
        ],
        "before_update_after_submit": "alantech_erp.purchase.rfq_rule.validate", 
        "before_submit": "alantech_erp.sales.workflow_guard.check",
        "before_cancel": "alantech_erp.sales.workflow_guard.check",
    },
    "Quotation": {
        # Subject, Teams and Carrier when they are not given (setup/zoho_quotation.py)
        "before_validate": [
            "alantech_erp.setup.zoho_quotation.before_validate",
            # payment milestones: 100% together, unused ones out (setup/payment_milestones.py)
            "alantech_erp.setup.payment_milestones.before_validate",
        ],
        "validate": [
            "alantech_erp.setup.zoho_quotation.validate",
            "alantech_erp.sales.quotation.validate",
            # Campaign from the Estimation / Deal / Customer (CRM C24)
            "alantech_erp.sales.campaign.quotation_validate",
            # Enquiry Description from the Lead (setup/enquiry_description.py)
            "alantech_erp.setup.enquiry_description.sync",

        ],
        # submitted / cancelled only through its workflow's steps
        "before_cancel": "alantech_erp.sales.workflow_guard.check",
        "before_submit": [
            "alantech_erp.sales.workflow_guard.check",
            "alantech_erp.sales.quotation.before_submit",
            # Sent to Client only together with the email (sales/quotation_email.py)
            "alantech_erp.sales.quotation_email.check_submit",
        ],
        "before_update_after_submit": "alantech_erp.sales.quotation.before_update_after_submit",
        "on_update_after_submit": "alantech_erp.sales.quotation.on_update_after_submit",
        # tell the salesperson when the quotation is approved / rejected
        "on_change": [
            "alantech_erp.sales.quotation.on_change",
            # Quote Stage (sales/quote_stage.py)
            "alantech_erp.sales.quote_stage.on_change",
        ],
    },
    "Sales Order": {
        # made from a Quotation: Order Type to be picked (sales/order_type.py)
        "after_mapping": [
            "alantech_erp.sales.order_type.after_mapping",
            "alantech_erp.setup.payment_milestones.after_mapping",
        ],
        # Quote, Deal, Subject and Carrier from its quotation (setup/zoho_sales_order.py)
        "before_validate": [
            "alantech_erp.setup.zoho_sales_order.before_validate",
            # payment milestones: 100% together, unused ones out (setup/payment_milestones.py)
            "alantech_erp.setup.payment_milestones.before_validate",
        ],
        "on_change": "alantech_erp.sales.order_status.on_change",
        "validate": [
            "alantech_erp.sales.sales_order.validate",
            # empty Sales Team: the quotation's Sales Person at 100% (forecast + commission credit)
            "alantech_erp.sales.commission.fill_sales_team",
            # Campaign from the Quotation / Customer (CRM C24)
            "alantech_erp.sales.campaign.sales_order_validate",
        ],
        "before_submit": "alantech_erp.sales.sales_order.before_submit",
        "on_submit": [
            "alantech_erp.sales.sales_order.on_submit",
            # the campaign's Income / ROI (CRM C36)
            "alantech_erp.sales.campaign.sales_order_changed",
            "alantech_erp.sales.commission.on_sales_order_submit",
            # the order's Deals are won (forecast Closed Won from Opportunity, Deal commission)
            "alantech_erp.sales.forecast.close_deals_won",
            "alantech_erp.sales.quote_stage.sales_order_changed",
        ],
        "on_cancel": [
            "alantech_erp.sales.sales_order.on_cancel",
            "alantech_erp.sales.commission.on_cancel",
            "alantech_erp.sales.forecast.reopen_deals",
            "alantech_erp.sales.quote_stage.sales_order_changed",
            "alantech_erp.sales.campaign.sales_order_changed",
        ],
    },
    # Sales activities (CRM C10, sales/activity.py): emails and comments on a Lead / Customer / Deal
    # are logged as activities; closing an activity's ToDo completes it
    "Communication": {"after_insert": "alantech_erp.sales.activity.communication_after_insert"},
    "Comment": {"after_insert": [
        "alantech_erp.sales.activity.comment_after_insert",
        # a comment on a grievance about a disciplinary case is kept on the case (14yr2e58rwy)
        "alantech_erp.alantech.doctype.disciplinary_case.grievance.comment_after_insert",
    ]},
    # grievance on a disciplinary case: checked, and recorded on the case (ClickUp 14yr2e58rwy)
    "Employee Grievance": {
        "before_validate": "alantech_erp.alantech.doctype.disciplinary_case.grievance.before_validate",
        "validate": "alantech_erp.alantech.doctype.disciplinary_case.grievance.validate",
        "after_insert": "alantech_erp.alantech.doctype.disciplinary_case.grievance.after_insert",
        "on_update": "alantech_erp.alantech.doctype.disciplinary_case.grievance.on_update",
        "on_update_after_submit": "alantech_erp.alantech.doctype.disciplinary_case.grievance.on_update",
    },
    "ToDo": {"on_update": "alantech_erp.sales.activity.todo_on_update"},
    # Campaign: owner / company defaults, child campaign checks, Actual Cost, Income, ROI (CRM C36)
    "Campaign": {
        "validate": "alantech_erp.sales.campaign.campaign_validate",
    },
    # Sales commission (alantech_erp/sales/commission.py): Commission Ledger Entries per Sales Team
    "Delivery Note": {
        # Order Status Delivered (sales/order_status.py)
        "on_submit": "alantech_erp.sales.order_status.delivery_changed",
        "on_cancel": "alantech_erp.sales.order_status.delivery_changed",
    },
    "Sales Invoice": {
        "before_validate": "alantech_erp.setup.payment_milestones.before_validate",
        "validate": [
            "alantech_erp.sales.commission.fill_sales_team",
            # Campaign from the Sales Order / Customer (CRM C24)
            "alantech_erp.sales.campaign.sales_invoice_validate",
        ],
        "on_submit": [
            "alantech_erp.sales.commission.on_sales_invoice_submit",
            # Order Status Delivered (Update Stock)
            "alantech_erp.sales.order_status.delivery_changed",
        ],
        "on_cancel": [
            "alantech_erp.sales.commission.on_cancel",
            # Order Status Delivered (Update Stock)
            "alantech_erp.sales.order_status.delivery_changed",
        ],
    },
    "Payment Entry": {
        "on_submit": "alantech_erp.sales.commission.on_payment_entry_submit",
        "on_cancel": "alantech_erp.sales.commission.on_cancel",
    },
        "BOM": {
        "validate": "alantech_erp.setup.approval_workflow.validate_bom_design",
        "before_update_after_submit": "alantech_erp.setup.approval_workflow.validate_revision_remarks",
    },
}

 

# Scheduled Tasks
# ---------------

scheduler_events = {
    "cron": {
        # hourly (incl. 12:00 AM): add missing check-outs once the shift has ended, night shifts too (setting-gated)
        "0 * * * *": [
            "alantech_erp.setup.auto_checkout.auto_create_missing_checkout",
            # Relieving Date reached -> employee Left; if refused, login disabled + HR told (setup/employee_exit.py)
            "alantech_erp.setup.employee_exit.mark_exited_employees",
            "alantech_erp.purchase.min_qty.create_requests",
        ],
        "0 9 * * *": [
            "alantech_erp.utils.msme_notification.check_msme_invoices",
        ],
    },
    "daily": [
        # leads without tasks or activities -> Inactive (CRM Settings > Lead Inactivity)
        "alantech_erp.sales.lead_inactivity.move_inactive_leads",
        "alantech_erp.alantech.doctype.document.document.send_expiry_alerts",
        "alantech_erp.alantech.doctype.session_log.builder.build_yesterday_logs",  # "Daily Scheduler"
        # no check-in on a working day -> Session Log -> Absent attendance (session_log/absent.py)
        "alantech_erp.alantech.doctype.session_log.absent.mark_absent_without_checkin",
        "alantech_erp.alantech.doctype.employee_asset_handover.exit_alerts.send_daily_reminders",
        # Approvals (all registered workflows) waiting on an approver who is on leave -> their Approval Delegation cover
        "alantech_erp.sales.approval_routing.sweep_leave_reassignments",
        # Employee Uniform Status: Issued -> Due for Reissue
        "alantech_erp.setup.employee_uniform_status.mark_due_for_reissue",
        # sales follow-ups due today / overdue, one notification per owner (CRM C10)
        "alantech_erp.sales.activity.send_follow_up_reminders",
        # probation ending within 30 days: email HR Manager + department head, ToDo (ClickUp 14yr2e58rwp)
        "alantech_erp.hr.probation.send_probation_alerts",
        # overdue disciplinary cases: next authority, email + ToDo (ClickUp 14yr2e58rwy)
        "alantech_erp.alantech.doctype.disciplinary_case.escalation.escalate_overdue_cases",
        # 10 / 15 / 20 / 25 / 30 years of service reached: a Draft Long Service Award each (ClickUp 14yr2e58rxb)
        "alantech_erp.alantech.doctype.long_service_award.long_service_award.create_awards",
    ],
    "monthly": [
        "alantech_erp.setup.shifts.ensure_holiday_lists",
        "alantech_erp.setup.shifts.sync_employee_holiday_lists",
    ],
}

# Testing
# -------

# before_tests = "alantech_erp.install.before_tests"

# Overriding Methods
# ------------------------------
#
override_whitelisted_methods = {
	# the Tax a user picked in an item row is not replaced by the item's own when a price changes (sales/item_taxes.py)
	"erpnext.stock.get_item_details.get_item_tax_template": "alantech_erp.sales.item_taxes.get_item_tax_template",
	"erpnext.stock.get_item_details.get_item_tax_info": "alantech_erp.sales.item_taxes.get_item_tax_info",
	# Delete on a Lead never takes its Customer, Deals or Quotations with it (sales/lead.py)
	"frappe.desk.form.linked_with.delete_all_linked_docs": "alantech_erp.sales.lead.delete_all_linked_docs",
	# Customer made from a Lead outside India: Customer classification Overseas (sales/customer.py)
	"erpnext.crm.doctype.lead.lead.make_customer": "alantech_erp.sales.customer.make_customer_from_lead",
	"erpnext.crm.doctype.opportunity.opportunity.make_customer": "alantech_erp.sales.customer.make_customer_from_opportunity",
	# email form of a Quotation / Sales Order: only its own Email Templates (sales/quotation_email.py)
	"frappe.email.doctype.email_template.email_template.get_email_templates": "alantech_erp.sales.quotation_email.get_email_templates",
	"erpnext.setup.doctype.employee.employee.create_user": "alantech_erp.setup.employee_user.create_user",
	# bell list never cached by the browser: another user's list was shown after a re-login
	# (setup/notifications.py, ClickUp 14yr2e57crv)
	"frappe.desk.doctype.notification_log.notification_log.get_notification_logs": "alantech_erp.setup.notifications.get_notification_logs",
	# blank Employee template with Series pre-filled HR-EMP- (setup/employee_import.py, ClickUp 14yr2e57mja)
	"frappe.core.doctype.data_import.data_import.download_template": "alantech_erp.setup.employee_import.download_template",
	# Employee form "Create Assignments": no Salary Structure permission error for employees
	# (setup/employee_assignments.py)
	"hrms.overrides.employee_master.get_assignable_masters": "alantech_erp.setup.employee_assignments.get_assignable_masters",
	# Employee profile > Documents shows the Document Type Master "Mandatory at Joining" documents too
	# (setup/employee_profile_documents.py wraps HRMS get_profile)
	"hrms.hr.page.employee_profile.employee_profile.get_profile": "alantech_erp.setup.employee_profile_documents.get_profile",
	# Employee profile > Employment "Office": "<Branch> - <Location>" (employee_profile_documents.with_office)
	"hrms.hr.page.employee_profile.employee_profile.save_details": "alantech_erp.setup.employee_profile_documents.save_details",
	# Documents "Ask for it again" on a mandatory type: creates its Employee Document Type first
	# Documents actions answer with the list the page refreshes from, so they keep the mandatory rows too
	"hrms.hr.page.employee_profile.employee_profile.request_document": "alantech_erp.setup.employee_profile_documents.request_document",
	"hrms.hr.page.employee_profile.employee_profile.upload_document": "alantech_erp.setup.employee_profile_documents.upload_document",
	"hrms.hr.page.employee_profile.employee_profile.review_document": "alantech_erp.setup.employee_profile_documents.review_document",
	"hrms.hr.page.employee_profile.employee_profile.remove_document": "alantech_erp.setup.employee_profile_documents.remove_document",
	# approved return request -> Employee Asset Handover (Receipt) with HR's inspection, not a bare
	# Asset Movement; Issue requests unchanged (setup/asset_request_return.py, ClickUp 14yr2e58th7)
	"hrms.hr.doctype.asset_request.asset_request.make_asset_movement": "alantech_erp.setup.asset_request_return.make_asset_movement",
	"hrms.hr.page.employee_profile.employee_profile.review_request": "alantech_erp.setup.asset_request_return.review_request",
	# Employee profile > Assets also lists the grouped assets held, after every profile action too
	# (setup/employee_profile_assets.py, ClickUp 14yr2e58t39)
	"hrms.hr.page.employee_profile.employee_profile.request_asset": "alantech_erp.setup.employee_profile_documents.request_asset",
	"hrms.hr.page.employee_profile.employee_profile.withdraw_request": "alantech_erp.setup.employee_profile_documents.withdraw_request",
	"hrms.hr.page.employee_profile.employee_profile.request_bank_details_change": "alantech_erp.setup.employee_profile_documents.request_bank_details_change",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "alantech_erp.task.get_dashboard_data"
# }


# override_doctype_dashboards = {
# 	"Customer": "alantech_erp.sales.dashboards.customer",
# 	"Lead": "alantech_erp.sales.dashboards.lead",
# 	"Employee": "alantech_erp.alantech.dashboards.employee",
# }

# calls, meetings, tasks and notes on the Lead / Customer / Deal timeline (CRM C10)4

# calls, meetings, tasks and notes on the Lead / Customer / Deal timeline (CRM C10)

additional_timeline_content = {
	doctype: ["alantech_erp.sales.activity.timeline_content"] for doctype in ("Lead", "Customer", "Opportunity")
}
override_doctype_dashboards = {
	"Customer": "alantech_erp.sales.dashboards.customer",
	"Lead": "alantech_erp.sales.dashboards.lead",
	"Opportunity": "alantech_erp.sales.dashboards.opportunity",
	# child campaigns on the Campaign's Connections (CRM C36)
	"Campaign": "alantech_erp.sales.dashboards.campaign",
	"Employee": "alantech_erp.alantech.dashboards.employee",
}

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["alantech_erp.utils.before_request"]
# mobile app API: every answer as {data, message, status_code, success} (api/mobile_response.py)
after_request = ["alantech_erp.api.mobile_response.wrap"]

# Job Events
# ----------
# before_job = ["alantech_erp.utils.before_job"]
# after_job = ["alantech_erp.utils.after_job"]


# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# mobile app access tokens end with a password change or the employee's exit (api/mobile_auth.py)
auth_hooks = ["alantech_erp.api.mobile_auth.check_token"]
# auth_hooks = [
# 	"alantech_erp.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

# Login page branding ("Login to AlanTech" + logo)
after_install = [
    "alantech_erp.install.apply_branding",
    # before the fixtures: a new site has no All Departments yet
    "alantech_erp.install.create_department_root",
    "alantech_erp.setup.accounts_fields.execute",
]
after_migrate = [
    # MSME Notification Days, Petty Cash Issue (new sites: their patches never run there)
    "alantech_erp.setup.accounts_fields.execute",
    # Newest first (Created On, descending) as the default list sort for every DocType (setup/default_list_sort.py)
    "alantech_erp.setup.default_list_sort.apply_default_list_sort",
    # Item code fields on Item (setup/item_classification.py)
    "alantech_erp.setup.item_classification.ensure_item_fields",

    # Track Changes on Lead, Deal, Quotation, Task... : who changed what (setup/change_log.py)
    "alantech_erp.setup.change_log.execute",
    # Employment State of a salary assignment opens as Kerala (setup/employment_state.py)
    "alantech_erp.setup.employment_state.execute",
    # Address: County is not used (setup/address.py)
    "alantech_erp.setup.address.hide_county",
    # Contact and Address: Reference section hidden (setup/contact_address_reference.py)
    "alantech_erp.setup.contact_address_reference.execute",
    # Lead: Qualification section read only (setup/lead_qualification.py)
    "alantech_erp.setup.lead_qualification.execute",
    # Customer: the Portal Users tab is not used (setup/customer_portal.py)
    "alantech_erp.setup.customer_portal.hide_portal_users",
    # Customer of type Individual: First / Last Name; Contact Middle Name hidden (setup/customer_individual.py)
    "alantech_erp.setup.customer_individual.execute",

    # Customer Type: Company / Individual, no Partnership (setup/customer_type.py)
    "alantech_erp.setup.customer_type.execute",
    # Contact: First Name, email and phone mandatory (setup/contact_mandatory.py)
    "alantech_erp.setup.contact_mandatory.execute",
    # Contact: emails and numbers in one table (setup/contact_rows.py)
    "alantech_erp.setup.contact_rows.execute",
    # CRM Settings: the Frappe CRM section is not used (setup/crm_settings.py)
    "alantech_erp.setup.crm_settings.hide_frappe_crm_section",
    "alantech_erp.install.apply_branding",
    "alantech_erp.alantech.doctype.notification_email_template.notification_email_template.ensure_templates",
    "alantech_erp.install.fix_dashboard_chart_types",
    "alantech_erp.setup.access.extend_role_profiles",
    "alantech_erp.org_structure.setup_if_ready",
    "alantech_erp.setup.designations.execute",
    "alantech_erp.setup.access.execute",
    "alantech_erp.setup.employee_fields.execute",
    # Current / Permanent Address: Country, State, City, ZIP Code (setup/employee_address.py)
    "alantech_erp.setup.employee_address.execute",
    # Bank Branch / PF-Gratuity date / Probation fields; Part 1 fields ticked in the import template
    "alantech_erp.setup.employee_payroll_fields.execute",
    # Nationality custom field, ticked in the import template
    "alantech_erp.setup.employee_nationality.execute",
    "alantech_erp.setup.employee_validation.seed_employee_number_counter",
    "alantech_erp.setup.session_log_fields.execute",
    # Shift Type Work Mode / Early Check-in / Late Checkout / OT Rounding (before shifts.execute)
    "alantech_erp.setup.shift_ot_fields.execute",
    "alantech_erp.setup.shifts.execute",
    # Shift Type End Time note: next-day and 24-hour shifts (ClickUp 14yr2e58jzh)
    "alantech_erp.setup.shift_times.execute",
    "alantech_erp.setup.leave_fields.execute",
    "alantech_erp.setup.sales_flow.execute",
    # Lead ID CRM-LEAD-YY-##### and Mobile No / WhatsApp searchable with "Like" in the list
    "alantech_erp.setup.lead_numbering_and_search.execute",
    # "Opportunity" shown as "Deal" on forms, sections, reports (Translation records)
    "alantech_erp.setup.deal_labels.execute",
    # "Source" / "UTM Source" shown as "Lead Source" (setup/lead_source_labels.py)
    "alantech_erp.setup.lead_source_labels.execute",
    # Enquiry Description on the Lead, Customer, Deal and Quotation (setup/enquiry_description.py)
    "alantech_erp.setup.enquiry_description.execute",
    # Lead: Industry and Territory mandatory (setup/lead_mandatory.py)
    "alantech_erp.setup.lead_mandatory.execute",
    # Quotation form as Zoho CRM's Quote, after every field above exists (setup/zoho_quotation.py)
    "alantech_erp.setup.zoho_quotation.execute",

    # CRM Settings > Lead Inactivity (setup/lead_inactivity.py)
    "alantech_erp.setup.lead_inactivity.execute",
    # Employee role may read Branch (setup/branch_permissions.py)
    "alantech_erp.setup.branch_permissions.execute",
    # Address Postal Code optional (setup/address_pincode.py)
    "alantech_erp.setup.address_pincode.execute",
    "alantech_erp.org_structure.fill_missing_reports_to",
    "alantech_erp.setup.approvers.execute",
    "alantech_erp.setup.leave_workflow.execute",
    # Disciplinary Investigator role + "Disciplinary Case" workflow, create-only (ClickUp 14yr2e58rwt)
    "alantech_erp.alantech.doctype.disciplinary_case.disciplinary_case.execute",
    "alantech_erp.setup.attendance_request.execute",
    # HR User prepares Payroll Entries; payroll payable account of type Payable
    "alantech_erp.setup.payroll.execute",
    # Sub Band on Salary Structure Assignment, set by the Create Salary Structure popup (ClickUp 14yr2e586v6)
    "alantech_erp.setup.salary_structure_popup.execute",
    # India Payroll module on the Frappe HR rail (the app ships no Dock mount yet)
    "alantech_erp.setup.india_payroll.execute",
    "alantech_erp.setup.asset_handover.execute",
    # Asset Request > Asset Inspection fields for returns (ClickUp 14yr2e58th7)
    "alantech_erp.setup.asset_request_return.execute",
    "alantech_erp.setup.asset_request_issue.execute",
    # HR (and Employee for the category) may pick Asset Category / Asset on an Asset Request
    # (SELECT only, ClickUp 14yr2e58tdm)
    "alantech_erp.setup.asset_request_permissions.execute",
    # Asset > Create As (Grouped Asset / Single Asset) (ClickUp 14yr2e58hv1)
    "alantech_erp.setup.asset_creation_mode.execute",
    "alantech_erp.setup.asset_list_view.execute",
    # Employee / Employee Uniform Issue on the Stock Entry made by a uniform issue
    "alantech_erp.setup.uniform_issue.execute",
    # Employee Uniform Status fields, filled for every employee
    "alantech_erp.setup.employee_uniform_status.execute",
    # Quotation approval workflow (Sales Manager, Level 2 above the Selling Settings limit)
    "alantech_erp.setup.sales_flow.execute",
    # Purchase Order approval by band (Operations / Finance / Managing Director)
    "alantech_erp.setup.purchase_flow.execute",
    # BOM approval (MD, then Operations Manager)
    "alantech_erp.setup.approval_workflow.sync_bom_workflow",
    # Email Templates "Quotation to Client" and "Sales Order to Client" for the email form (sales/quotation_email.py)
    "alantech_erp.sales.quotation_email.execute",
    # Sales Order: Order Type list (sales/order_type.py)
    "alantech_erp.sales.order_type.execute",
    # Approval Request log: open a request for every pending document without one
    "alantech_erp.sales.approval_request.backfill_open_requests",
    # Sales Person for every active employee in the Sales department
    "alantech_erp.sales.sales_person.execute",
    # Discount (%) column in the Items table of quotations, orders, invoices, receipts (setup/item_discount.py)
    "alantech_erp.setup.item_discount.execute",
    # Sales forecast + commission: Deal Forecast Category / Sales Person, Sales Stage defaults
    "alantech_erp.setup.sales_performance.execute",
    # Campaigns (CRM C24, C36): Campaign owner / budget / costs / results, Customer campaign
    "alantech_erp.setup.campaigns.execute",
    # Sales Order: LPO number, date and attachment on the Details tab, after Delivery Date
    "alantech_erp.setup.sales_order_form.execute",
    # Sales Order form as Zoho CRM's (setup/zoho_sales_order.py)
    "alantech_erp.setup.zoho_sales_order.execute",
    # Tax per item on every sales and purchase form, the total directly below the items (setup/item_tax_form.py)
    "alantech_erp.setup.item_tax_form.execute",
    # the discount column of the item tables: an amount, not a percentage (setup/item_discount.py)
    "alantech_erp.setup.item_discount.amount_column",
    # Lead, Customer, Deal: fields Zoho CRM does not have are hidden, once (setup/zoho_crm_fields.py)
    "alantech_erp.setup.zoho_crm_fields.execute",
    # Lead: Lead Analytics section, Campaign then Medium (setup/lead_analytics.py)
    "alantech_erp.setup.lead_analytics.execute",
    # Lead: order of the sections and fields, Marketing with the Lead Source (setup/lead_form_layout.py)
    "alantech_erp.setup.lead_form_layout.execute",
    # Lead list: default columns (setup/lead_list_columns.py)
    "alantech_erp.setup.lead_list_columns.execute",
    # Deal form like Zoho CRM's Deal (setup/zoho_deal.py)
    "alantech_erp.setup.zoho_deal.execute",
    # Deal list: default columns, only fields shown on the form (setup/deal_list_columns.py)
    "alantech_erp.setup.deal_list_columns.execute",
    # Customer list: the Lead list's columns, without its activities (setup/customer_list_columns.py)
    "alantech_erp.setup.customer_list_columns.execute",
    # Customer: Accounting for accounts roles, Settings after save, Industry in Details (setup/customer_layout.py)
    "alantech_erp.setup.customer_layout.execute",
    # Customer: credit limit fields instead of the table while there is one company (setup/customer_credit_limit.py)
    "alantech_erp.setup.customer_credit_limit.execute",
    # HSN Code column in the sales item tables and the Item list (setup/hsn_columns.py)
    "alantech_erp.setup.hsn_columns.execute",
    # Sales tax template VAT 5% for Overseas customers, picked by the user (setup/vat_template.py)
    "alantech_erp.setup.vat_template.execute",
    # Payment Terms Template "Payment Milestones" (setup/payment_milestones.py)
    "alantech_erp.setup.payment_milestones.execute",
    # HR Settings: leave for a previous date only by HR Manager (setup/backdated_leave.py)
    "alantech_erp.setup.backdated_leave.execute",
    # Industry Type: Colour, as in Zoho CRM (setup/industry_colors.py)
    "alantech_erp.setup.industry_colors.execute",
    # Employee Checkin: From Mobile App, Face Verified by App, Check-in Photo (api/mobile.py)
    "alantech_erp.setup.mobile_app.execute",
    # Employee Loan Rules: Lending Settings > Require Loan Rule (LR-02)
    "alantech_erp.setup.loan_rule_settings.execute",
    # Employee Loan Rules: Loan Eligibility section on Loan Application (LR-03)
    "alantech_erp.setup.loan_application_fields.execute",
    # Employee Loan Rules: HR roles on Loan Application / Loan Product / Loan (LR-09)
    "alantech_erp.setup.loan_permissions.execute",
    # HR Manager / HR User may open the Import dialog (Data Import rights, Employee import)
    "alantech_erp.setup.data_import_permissions.execute",
    # HR Manager / HR User / Managing Director manage users and roles (ClickUp 14yr2e5942j)
    "alantech_erp.setup.user_management.execute",
    # HR Settings > Default Notice Period (Days); Employee > Notice Period tab (ClickUp 14yr2e57r71)
    "alantech_erp.alantech.doctype.employee_notice_period.employee_notice_period.execute",
    # Employee Grade Level / Band / Sub Bands table; Sub Band master A to E (ClickUp 14yr2e586v1)
    "alantech_erp.setup.employee_grade.execute",
    # Employee Promotion: Grade / Sub Band / Amount custom fields (ClickUp 14yr2e58nc6)
    "alantech_erp.setup.promotion_grade.execute",
    # Employee role: SELECT on Designation / KRA / Employee Feedback Criteria so an employee can save
    # and submit their Appraisal ("Insufficient Permission for Designation")
    "alantech_erp.setup.appraisal_permissions.execute",
    # Balanced Scorecard: default perspectives, Goal > Scorecard Objective (ClickUp 14yr2e58rx2)
    "alantech_erp.setup.balanced_scorecard.execute",
    # Goal Target / Weight fields, "Goal Approval" workflow (ClickUp 14yr2e58rx3); after the line above
    "alantech_erp.setup.goal_kpi.execute",
    # Appraisal > Competences tab: Competence Objectives table (ClickUp 14yr2e58rx4)
    "alantech_erp.setup.appraisal_competence.execute",
    # Development Plan (ICDP): "Development Plan Approval" workflow, create-only (ClickUp 14yr2e58rx5)
    "alantech_erp.alantech.doctype.development_plan.development_plan.execute",
    # Appraisal: KPI ratings, year-end scores, Overall Rating, "Appraisal Review" workflow (ClickUp 14yr2e58rx6);
    # after appraisal_competence (its fields follow the competence table)
    "alantech_erp.setup.year_end_appraisal.execute",
    # Appraisal Recommendation section (ClickUp 14yr2e58rx7); after the line above (follows its fields)
    "alantech_erp.setup.appraisal_recommendation.execute",
    # Salary Adjustment: "Salary Adjustment Approval" workflow, create-only (ClickUp 14yr2e58rx8)
    "alantech_erp.alantech.doctype.salary_adjustment.salary_adjustment.execute",
    # Merit Bonus: "Merit Bonus" salary component, "Merit Bonus Approval" workflow, create-only (ClickUp 14yr2e58rx9)
    "alantech_erp.alantech.doctype.merit_bonus.merit_bonus.execute",
    # Employee Promotion > Promotion Criteria section (ClickUp 14yr2e58rxa)
    "alantech_erp.setup.promotion_criteria.execute",
    # Long Service Award workflow on Status, create-only (ClickUp 14yr2e58rxb)
    "alantech_erp.alantech.doctype.long_service_award.long_service_award.execute",
    # Training Event cost fields, Company Training Expense Account / Cost Center (ClickUp 14yr2e58rxc)
    "alantech_erp.setup.training_cost.execute",
    # Loan Management flow (HR-F05-x): existing HR Managers get Loan Manager
    "alantech_erp.setup.loan_roles.execute",
    # Loan Management flow (HR-F05-x): employee loan ledgers, Loan Product accounts, Company settings
    "alantech_erp.setup.loan_accounts.execute",
    # Loan Product: Product Code generated (LP-0001 ...), read-only on the form
    "alantech_erp.setup.loan_product_code.execute",
    # HR & Payroll / Sales & CRM sidebars: each section's dashboard, home cards open the new
    # sidebars (ClickUp 14yr2e597br)
    "alantech_erp.setup.business_modules.execute",
    "alantech_erp.setup.employee_self_service.execute",
    # Roles / role profiles / DocType rights by designation (ClickUp 14yr2e5942j, 14yr2e59435);
    # after every other permission set-up above, which it overrides on the matrix DocTypes
    "alantech_erp.setup.designation_roles.execute",
    # asset reports for Accounts Head and Finance Manager (setup/role_needs.py)
    "alantech_erp.setup.role_needs.asset_reports",
    #Auto checkout
    "alantech_erp.setup.auto_checkout.set_auto_checkout_default_on",
    "alantech_erp.purchase.min_qty.setup_notifications",


    # Series (naming_series) hidden on every DocType, IDs automatic; after every other set-up
    "alantech_erp.setup.naming_series.execute",
    # Help text of the CRM fields, after their forms are set up (setup/crm_field_help.py)
    "alantech_erp.setup.crm_field_help.execute",
    # demo / UAT sites only (site_config "alantech_demo_data": 1): keep last
    "alantech_erp.demo.data.after_migrate",
    "alantech_erp.setup.asset_handover.allow_employees_to_read_handover",
    "alantech_erp.setup.asset_handover.allow_hr_to_assign_asset",
    "alantech_erp.setup.asset_handover.allow_hr_to_repair",
   

]

setup_wizard_complete = [
    "alantech_erp.setup.petty_cash.create_petty_cash_account",
    "alantech_erp.setup.accounting_dimension.create_location_dimension",
]

# Relieved (Relieving Date reached) / Left / Inactive / Suspended employees cannot sign in
on_login = ["alantech_erp.setup.employee_exit.block_exited_login"]
# the standard logout ends a mobile app access token too
on_logout = ["alantech_erp.api.mobile_auth.revoke_current_token"]

# Employee Level / Employee Band dropdowns in their Order (L1, L2 ... L10), not text order
standard_queries = {
    "Employee Level": "alantech_erp.setup.employee_grade.level_band_query",
    "Employee Band": "alantech_erp.setup.employee_grade.level_band_query",
}

# Employee Self Service: the signed-in user's Employee for the ESS cards and My Profile page
extend_bootinfo = [
    "alantech_erp.setup.approval_steps.extend_bootinfo",
    "alantech_erp.employee_self_service.boot.extend_bootinfo",
    # Employee Self Service > My Team (Department Manager Dashboard) only for Reports To managers
    "alantech_erp.employee_self_service.team_dashboard.extend_bootinfo",
    # HR & Payroll / Sales & CRM sidebar items by designation, from the sidebar workbook
    # (ClickUp 14yr2e5942j; setup/sidebar_permissions.py)
    "alantech_erp.setup.sidebar_permissions.extend_bootinfo",
    # HR & Payroll sidebars only for HR and employees (setup/hr_access.py)
    "alantech_erp.setup.hr_access.extend_bootinfo",
    # Users module only for user managers (setup/user_management.py)
    "alantech_erp.setup.user_management.extend_bootinfo",
]

# /desk home (alantech_branding): the HR & Payroll card opens the HR Manager Dashboard for
# HR Managers and HR Users (hr_and_payroll/home.py)
alantech_home_links = [
    "alantech_erp.hr_and_payroll.home.home_links",
    # no module card for a module the designation has no access to (ClickUp 14yr2e5942j)
    "alantech_erp.setup.sidebar_permissions.home_links",
    # no business module card for a sidebar the user cannot open at all (setup/home_module_cards.py)
    "alantech_erp.setup.home_module_cards.home_links",
    # HR & Payroll home card only for HR and employees (setup/hr_access.py)
    "alantech_erp.setup.hr_access.home_links",
    # User / Role Management links only for user managers (setup/user_management.py)
    "alantech_erp.setup.user_management.home_links",
]
