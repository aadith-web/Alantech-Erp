frappe.ui.form.on("BOM", {
  before_workflow_action(frm) {
    if (frm.selected_workflow_action !== "Request Revision") return;
    frappe.dom.unfreeze();
    return new Promise((resolve, reject) => {
      let sent = false;
      const d = frappe.prompt(
        { fieldname: "remarks", fieldtype: "Small Text", label: __("Revision Remarks"), reqd: 1 },
        ({ remarks }) => {
          sent = true;
          frappe
            .xcall("alantech_erp.setup.approval_workflow.set_revision_remarks", {
              name: frm.doc.name,
              remarks,
            })
            .then(resolve, reject);
        },
        __("Request Revision")
      );
      d.onhide = () => setTimeout(() => !sent && reject(), 0);
    });
  },
});