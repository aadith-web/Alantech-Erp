# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""HR & Payroll / Sales & CRM sidebar items by designation (ClickUp 14yr2e5942j;
alantech_erp/setup/sidebar_permissions.py, spec sidebar_designation_permissions.json).

Covers: the keep / hide / undecided rules, section dashboards and empty sections, the System
Manager exemption, the spec against the shipped sidebars and the designation DocType rights, and
the real boot payload for a Welder, an HR user and a System Manager.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_sidebar_permissions

Data: users p11.sidebar.*@example.com, deleted in setUpClass / tearDownClass.
"""

import unittest
from collections import defaultdict
from unittest.mock import patch

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase, UnitTestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from alantech_erp.setup import designation_roles as dr
from alantech_erp.setup import sidebar_permissions as sp
from alantech_erp.setup import user_management

HR = "HR & Payroll"
CRM = "Sales & CRM"

SPEC = {
	"designations": ["Welder", "HR Executive", "Sales Engineer"],
	"sidebars": {
		HR: [
			{"link_type": "Workspace", "link_to": "HR & Payroll", "designations": {"HR Executive": "Yes"}},
			{"link_type": "DocType", "link_to": "Employee Checkin", "designations": {"Welder": "read, write, create", "HR Executive": "read, write, create"}},
			{"link_type": "DocType", "link_to": "Employee", "designations": {"HR Executive": "read, write, create, delete"}},
			{"link_type": "DocType", "link_to": "Holiday List", "designations": {"HR Executive": "read"}},
			{"link_type": "Report", "link_to": "Salary Register", "designations": {}},
			{"link_type": "Page", "link_to": "organizational-chart", "designations": {"HR Executive": "Yes"}},
		],
		CRM: [
			{"link_type": "DocType", "link_to": "Lead", "designations": {"Sales Engineer": "read, write, create"}},
		],
	},
}


def link(link_to, link_type="DocType", label=None):
	return {"type": "Link", "link_type": link_type, "link_to": link_to, "label": label or link_to}


def section(label):
	return {"type": "Section Break", "label": label}


ITEMS = [
	link("HR & Payroll", "Workspace", "Home"),
	section("Attendance"),
	link("Attendance", "Dashboard", "Dashboard"),
	link("Employee Checkin"),
	section("Employee"),
	link("Employee Lifecycle", "Dashboard", "Dashboard"),
	link("Employee"),
	section("Master Data"),
	link("Holiday List"),
	section("Reports"),
	link("Salary Register", "Report"),
	section("Dashboards"),
	link("organizational-chart", "Page", "Organizational Chart"),
]


def labels(items):
	return [f"{i['type'][0]}:{i.get('link_to') or i['label']}" for i in items]


def boot_payload():
	return frappe._dict(
		module_sidebars={
			HR: {"module": "HR and Payroll", "items": list(ITEMS)},
			CRM: {"module": "Sales and CRM", "items": [link("Lead")]},
			"CRM": {"module": "CRM", "items": [link("Lead")]},
			"Stock": {"module": "Stock", "items": [link("Item")]},
		},
		workspaces={"pages": [
			{"name": "HR & Payroll", "module": "HR and Payroll"},
			{"name": "CRM", "module": "CRM"},
			{"name": "Stock", "module": "Stock"},
		]},
		dock={"erpnext": [{"link_type": "Sidebar", "link_to": "CRM"}, {"link_type": "Sidebar", "link_to": "Stock"}]},
		app_data=[{"app_name": "erpnext", "dock": [{"link_type": "Sidebar", "link_to": "CRM"}, {"link_type": "Sidebar", "link_to": "Stock"}]}],
	)


class TestSidebarRules(UnitTestCase):
	def setUp(self):
		p = patch.object(sp, "load_spec", return_value=SPEC)
		p.start()
		self.addCleanup(p.stop)

	def test_worker_keeps_granted_items_only(self):
		out = sp.filter_items(ITEMS, HR, "Welder")
		# no Home / Org Chart (not given), section dashboard kept with its section
		self.assertEqual(labels(out), ["S:Attendance", "L:Attendance", "L:Employee Checkin"])

	def test_blank_cell_hides_even_with_hr_roles(self):
		out = labels(sp.filter_items(ITEMS, HR, "HR Executive"))
		self.assertNotIn("L:Salary Register", out)  # granted to nobody
		for item in ("L:HR & Payroll", "L:Employee", "L:Holiday List", "L:organizational-chart", "L:Employee Lifecycle"):
			self.assertIn(item, out)

	def test_section_dashboard_goes_with_its_section(self):
		out = labels(sp.filter_items(ITEMS, HR, "Welder"))
		self.assertNotIn("L:Employee Lifecycle", out)
		self.assertNotIn("S:Employee", out)

	def test_module_access_and_scope(self):
		self.assertTrue(sp.has_module_access(HR, "Welder"))
		self.assertFalse(sp.has_module_access(CRM, "Welder"))
		scope = sp.scope_for("Welder")
		self.assertEqual(scope.modules, {"Sales and CRM", "CRM"})
		self.assertEqual(scope.workspaces, {"HR & Payroll"})
		self.assertEqual(sp.scope_for("Sales Engineer").modules, {"HR and Payroll"})

	def run_apply(self, designation, roles=None):
		boot = boot_payload()
		with patch.object(sp, "filtered_designation", return_value=designation), \
				patch.object(sp, "_rebuild_routing"):
			changed = sp.apply(boot, user="x@example.com")
		return boot, changed

	def test_apply_removes_modules_without_access(self):
		boot, changed = self.run_apply("Welder")
		self.assertEqual(set(boot.module_sidebars), {HR, "Stock"})
		self.assertEqual({p["name"] for p in boot.workspaces["pages"]}, {"Stock"})  # CRM: no access; HR home: not given
		self.assertEqual(boot.dock["erpnext"], [{"link_type": "Sidebar", "link_to": "Stock"}])
		self.assertEqual(boot.app_data[0]["dock"], [{"link_type": "Sidebar", "link_to": "Stock"}])
		self.assertEqual(set(changed), {HR, CRM, "CRM"})

	def test_apply_keeps_crm_for_sales(self):
		boot, _changed = self.run_apply("Sales Engineer")
		self.assertIn(CRM, boot.module_sidebars)
		self.assertIn("CRM", boot.module_sidebars)
		self.assertNotIn(HR, boot.module_sidebars)

	def test_apply_skips_unfiltered_users(self):
		boot = boot_payload()
		with patch.object(sp, "filtered_designation", return_value=None):
			self.assertEqual(sp.apply(boot, user="x@example.com"), [])
		self.assertEqual(len(boot.module_sidebars), 4)

	def test_system_manager_is_exempt(self):
		with patch.object(sp, "user_designation", return_value="Welder"):
			self.assertIsNone(sp.filtered_designation("x@example.com", ["System Manager", "Welder"]))
			self.assertEqual(sp.filtered_designation("x@example.com", ["Welder"]), "Welder")

	def test_home_links_drop_cards_of_hidden_modules(self):
		cards = [
			{"label": "CRM", "link_type": "URL", "target": "/desk/sales-and-crm/dashboard-view/CRM"},
			{"label": "CRM ws", "link_type": "Workspace", "target": "crm"},
			{"label": "Inventory", "link_type": "Workspace", "target": "stock"},
			{"label": "HR & Payroll", "link_type": "Workspace", "target": "HR & Payroll"},
		]
		with patch.object(sp, "filtered_designation", return_value="Welder"), \
				patch.object(sp, "_hidden_targets", return_value=({"sales-and-crm", "crm"}, {"crm"})), \
				patch.object(sp, "_landing", return_value="/desk/employee-checkin"):
			out = sp.home_links("modules", [dict(c) for c in cards])
		self.assertEqual([c["label"] for c in out], ["Inventory", "HR & Payroll"])
		self.assertEqual(out[1]["target"], "/desk/employee-checkin")  # HR home not given: first item
		self.assertEqual(out[1]["link_type"], "URL")
		self.assertEqual(sp.home_links("settings_tiles", cards), cards)


class TestSidebarSpec(UnitTestCase):
	def test_every_row_names_an_item_of_the_shipped_sidebar(self):
		import json
		import os

		app = frappe.get_app_path("alantech_erp")
		files = {
			HR: "hr_and_payroll/sidebar/hr_&_payroll/hr_&_payroll.json",
			CRM: "sales_and_crm/sidebar/sales_&_crm/sales_&_crm.json",
		}
		for name, path in files.items():
			with open(os.path.join(app, path)) as f:
				shipped = {(i.get("link_type"), i.get("link_to")) for i in json.load(f)["items"]}
			for row in sp.load_spec()["sidebars"][name]:
				self.assertIn((row["link_type"], row["link_to"]), shipped, f"{name}: {row['item']}")

	def test_designations_match_the_role_spec(self):
		self.assertEqual(set(sp.load_spec()["designations"]), set(dr.load_spec()))

	def test_every_designation_has_a_column(self):
		spec = sp.load_spec()
		for rows in spec["sidebars"].values():
			for row in rows:
				self.assertFalse(set(row["designations"]) - set(spec["designations"]), row["item"])


PREFIX = "p11.sidebar."
USERS = {
	"welder": ["Welder", "Employee"],
	"hr": ["HR Executive", "Employee", "HR Manager", "HR User"],
	"admin": ["Welder", "Employee", "System Manager"],
}


def cleanup():
	for user in frappe.get_all("User", filters={"name": ["like", f"{PREFIX}%"]}, pluck="name"):
		frappe.delete_doc("User", user, ignore_permissions=True, force=True)
	frappe.db.commit()


def make_user(key):
	email = f"{PREFIX}{key}@example.com"
	user = frappe.get_doc({
		"doctype": "User", "email": email, "first_name": f"P11 {key}", "send_welcome_email": 0,
		"roles": [{"role": r} for r in USERS[key] if frappe.db.exists("Role", r)],
	}).insert(ignore_permissions=True)
	return user.name


class TestSidebarBoot(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cleanup()
		missing = [r for r in ("Welder", "HR Executive") if not frappe.db.exists("Role", r)]
		if missing:
			raise unittest.SkipTest(f"designation roles not set up: {missing}")
		cls.users = {key: make_user(key) for key in USERS}
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		cleanup()
		super().tearDownClass()

	def boot_as(self, key, designation):
		from frappe.boot import get_bootinfo

		frappe.set_user(self.users[key])
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.local.request_cache = defaultdict(dict)
		boot = get_bootinfo()
		with patch.object(sp, "user_designation", return_value=designation):
			sp.apply(boot)
		user_management.extend_bootinfo(boot)  # the next hook: HR & Payroll > Users & Roles
		return boot

	def links(self, boot, name):
		return {
			(i.get("link_type"), i.get("link_to"))
			for i in (boot.module_sidebars.get(name) or {}).get("items", [])
			if i.get("type") == "Link"
		}

	def test_welder_sees_only_the_workbook_items(self):
		boot = self.boot_as("welder", "Welder")
		shown = self.links(boot, HR)
		rules = sp.item_rules(HR)
		for key in shown:
			row = rules.get(key)
			if key in sp.SELF_SERVICE_ITEMS[HR]:
				continue  # every employee, own records only
			if row:
				self.assertIn("Welder", row["designations"], key)
			else:  # not in the workbook: only section dashboards
				self.assertEqual(key[0], "Dashboard", key)
		self.assertIn(("DocType", "Employee Checkin"), shown)
		self.assertNotIn(("DocType", "Employee"), shown)
		self.assertNotIn(("Workspace", "HR & Payroll"), shown)

	def test_employee_gets_asset_handover_under_assets_and_uniform(self):
		boot = self.boot_as("welder", "Welder")
		self.assertNotIn("Welder", sp.item_rules(HR)[("DocType", "Employee Asset Handover")]["designations"])
		current = None
		for item in boot.module_sidebars[HR]["items"]:
			if item.get("type") == "Section Break":
				current = item.get("label")
			elif item.get("link_to") == "Employee Asset Handover":
				self.assertEqual(current, "Assets & Uniform")
				break
		else:
			self.fail("Employee Asset Handover is not in the HR & Payroll sidebar")
		# the section's HR-only items stay hidden
		self.assertFalse({("DocType", "Asset"), ("DocType", "Asset Repair"),
			("Report", "Employee Asset Holdings")} & self.links(boot, HR))

	def test_no_crm_access_hides_the_crm_module(self):
		boot = self.boot_as("hr", "HR Manager")
		self.assertFalse(sp.has_module_access(CRM, "HR Manager"))
		modules = {e.get("module") for e in boot.module_sidebars.values()}
		self.assertFalse(modules & {"Sales and CRM", "CRM"})
		pages = {p["module"] for p in boot.workspaces["pages"]}
		self.assertFalse(pages & {"Sales and CRM", "CRM"}, "no CRM workspace, so no 'Open CRM Workspace' in search")
		docked = {e.get("link_to") for rows in (boot.get("dock") or {}).values() for e in rows or []}
		self.assertFalse(docked & {"Sales & CRM", "CRM"})

	def test_no_crm_access_hides_the_home_card(self):
		frappe.set_user(self.users["hr"])
		self.addCleanup(frappe.set_user, "Administrator")
		cards = [
			{"label": "CRM", "link_type": "URL", "target": "/desk/sales-and-crm/dashboard-view/CRM"},
			{"label": "HR & Payroll", "link_type": "Workspace", "target": "HR & Payroll"},
		]
		with patch.object(sp, "user_designation", return_value="HR Manager"):
			out = sp.home_links("modules", [dict(c) for c in cards])
		self.assertEqual([c["label"] for c in out], ["HR & Payroll"])

	def test_no_crm_access_hides_the_desk_sidebar_module(self):
		from alantech_branding.alantech_branding.doctype.alantech_home_settings.alantech_home_settings import (
			get_home_config,
			get_sidebar_menu,
		)

		frappe.set_user(self.users["hr"])
		self.addCleanup(frappe.set_user, "Administrator")
		with patch.object(sp, "user_designation", return_value="HR Manager"):
			menu = [r for r in get_sidebar_menu() if r.get("parent_item") == "modules"]
			cards = get_home_config()["modules"]
		routes = [str(r.get("route") or "") for r in menu]
		self.assertFalse([r for r in routes if r.startswith(("/desk/sales-and-crm", "/desk/crm"))], routes)
		if not frappe.db.count("Alantech Sidebar Module"):  # menu built from the home rows
			self.assertEqual([r["label"] for r in menu], [c["label"] for c in cards])

	def test_reports_and_dashboards_menu_only_for_admin_roles(self):
		from alantech_branding.alantech_branding.doctype.alantech_home_settings.alantech_home_settings import (
			get_sidebar_menu,
		)

		def top(key):
			frappe.set_user(self.users[key])
			try:
				return {r["name"] for r in get_sidebar_menu() if not r.get("parent_item")}
			finally:
				frappe.set_user("Administrator")

		self.assertFalse({"reports", "dashboards"} & top("hr"))  # HR Manager / HR User: no
		self.assertLessEqual({"reports", "dashboards"}, top("admin"))  # System Manager: yes

	def test_hr_executive_keeps_hr_setup_items(self):
		shown = self.links(self.boot_as("hr", "HR Executive"), HR)
		for doctype in ("Employee", "Holiday List", "Leave Type", "Payroll Entry"):
			self.assertIn(("DocType", doctype), shown)

	def test_system_manager_is_not_filtered(self):
		import copy

		from frappe.boot import get_bootinfo

		frappe.set_user(self.users["admin"])
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.local.request_cache = defaultdict(dict)
		boot = get_bootinfo()
		before = copy.deepcopy((boot.module_sidebars, boot.workspaces))
		with patch.object(sp, "user_designation", return_value="Welder"):
			self.assertEqual(sp.apply(boot), [])
		self.assertEqual((boot.module_sidebars, boot.workspaces), before)
