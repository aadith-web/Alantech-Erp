// A previous From Date is refused as soon as it is picked, not only on saving (setup/backdated_leave.py)
(() => {
	function check(frm) {
		const { from_date, employee } = frm.doc;
		if (!from_date || frm.doc.docstatus || from_date >= frappe.datetime.get_today()) return;
		frappe.xcall("alantech_erp.setup.backdated_leave.check", { employee, from_date }).then((message) => {
			if (!message || frm.doc.from_date !== from_date) return;
			frm.set_value("from_date", "");
			frappe.msgprint({ title: __("Previous Date Not Allowed"), message, indicator: "orange" });
		});
	}
	frappe.ui.form.on("Leave Application", {
		from_date: check,
		employee(frm) {
			if (frm.is_new()) check(frm);
		},
	});
})();
