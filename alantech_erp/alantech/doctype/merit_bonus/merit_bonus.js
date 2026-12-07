// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt
// Merit Bonus (ClickUp 14yr2e58rx9): "Get Eligible Employees" lists the finalised appraisals of the
// cycle that meet its Merit Bonus Rule, with the Basic, Bonus % and Amount (merit_bonus.py).

frappe.ui.form.on("Merit Bonus", {
	async get_employees(frm) {
		if (!frm.doc.payroll_date) {
			frappe.msgprint(__("Set the Payroll Date first: the Basic is taken from the salary structure on that date."));
			return;
		}
		await frm.call({ doc: frm.doc, method: "fill_employees", freeze: true });
		frm.dirty();
		frm.refresh_fields();
		frappe.show_alert({
			message: __("{0} eligible employee(s)", [frm.doc.employees.length]),
			indicator: frm.doc.employees.length ? "green" : "orange",
		});
	},
});
