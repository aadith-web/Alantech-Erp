// "Create a new ..." in a Link field keeps the form's scroll position after Save
// (public/js/link_create_keep_scroll.js).
//
// Real Chromium against the running site, as the HR user of alantech_erp.tests.ui_fixtures_14yr2e597h6;
// afterAll deletes the test data. The quick entry's save is answered by the test with an existing
// record, so nothing is created; KS-03 / KS-04 save a category that the fixture's teardown removes.
//
//   KS-01  New form in the drawer, quick entry dialog, fields in two sections: position, value, typed data
//   KS-02  The user's own scroll right after Save is not undone
//   KS-03  Saved full page, new record as a full form in the drawer
//   KS-04  New form in the drawer, new record in a second drawer
//   KS-05  New record of the form's own DocType (same form object): position and open section
//   KS-06  Link field in a child table row
const { test, expect } = require("@playwright/test");
const { execFileSync } = require("child_process");
const path = require("path");

const BENCH = path.resolve(__dirname, "../../../..");
const SITE = process.env.SITE || "alantech.localhost";
const FREE = "P11 Category Free";

function bench(fn) {
	const args = ["--site", SITE, "execute", `alantech_erp.tests.ui_fixtures_14yr2e597h6.${fn}`];
	const out = execFileSync("bench", args, { cwd: BENCH, encoding: "utf8" });
	const lines = out.split("\n").filter((l) => l.startsWith("{"));
	return lines.length ? JSON.parse(lines[lines.length - 1]) : {};
}

test.describe.configure({ mode: "serial", timeout: 40000 });
test.use({ actionTimeout: 5000 });

test.describe("Link field: create a new record, keep the scroll position", () => {
	let page, data;
	const errors = [];

	test.beforeAll(async ({ browser }) => {
		data = bench("setup");
		page = await browser.newPage({ viewport: { width: 1400, height: 420 } });
		page.on("pageerror", (e) => errors.push(e.message));
		await page.goto("/login");
		await page.fill("#login_email", data.user);
		await page.fill("#login_password", data.password);
		await page.getByRole("button", { name: "Sign In", exact: true }).click();
		await page.waitForURL("**/desk**");
	});

	test.afterAll(async () => {
		await page?.close();
		bench("teardown");
	});

	// every section open, by its own header as a user does
	async function open_sections() {
		await page.waitForTimeout(1500); // refresh scripts, the branding layer, the slide-in
		await page.evaluate(() => {
			const accordion = cur_frm.layout.at_accordion;
			if (accordion) cur_frm.layout.tabs.forEach((t) => !accordion.isOpen(t) && t.at_acc_head?.click());
			cur_frm.layout.sections.forEach((s) => s.head && s.is_collapsed() && s.head.click());
		});
		await page.waitForTimeout(300);
	}

	async function open_new(doctype) {
		await page.goto(`/desk/${doctype.toLowerCase().replace(/ /g, "-")}`);
		await page.waitForFunction((d) => window.cur_list?.doctype === d, doctype);
		await page.evaluate((d) => frappe.new_doc(d), doctype);
		await page.waitForFunction((d) => window.cur_frm?.doctype === d && cur_frm.is_new(), doctype);
		await open_sections();
	}

	const place = (field) =>
		page.evaluate((f) => {
			const el = document.querySelector(".page-container.alt-drawer") || document.querySelector(".main-section");
			const wrapper = cur_frm.fields_dict[f].$wrapper[0];
			return { doc: cur_frm.docname, top: el.scrollTop, y: wrapper.getBoundingClientRect().top, shown: !!wrapper.getClientRects().length };
		}, field);

	async function scroll_to(field) {
		await page.evaluate((f) => cur_frm.fields_dict[f].$wrapper[0].scrollIntoView({ block: "center" }), field);
		await page.waitForTimeout(200);
		const before = await place(field);
		expect(before.top).toBeGreaterThan(50); // else there is nothing to lose
		return before;
	}

	async function expect_kept(field, before) {
		await page.waitForTimeout(1500); // longer than Frappe's own scroll animation
		const after = await place(field);
		expect(after.doc).toBe(before.doc);
		expect(after.shown).toBe(true);
		expect(Math.abs(after.y - before.y)).toBeLessThanOrEqual(2);
	}

	// opens the quick entry of a Link control, saves it; the server's answer is an existing record
	async function quick_create(doctype, control) {
		const name = await page.evaluate((d) => frappe.db.get_list(d, { limit: 1 }).then((r) => r[0].name), doctype);
		const url = "**/api/method/frappe.client.save";
		await page.route(url, async (route) => {
			const doc = JSON.parse(new URLSearchParams(route.request().postData()).get("doc"));
			await new Promise((r) => setTimeout(r, 400));
			await route.fulfill({ json: { message: { ...doc, name, docstatus: 0, __islocal: 0 } } });
		});
		await page.evaluate(control);
		await page.waitForFunction(() => frappe.quick_entry?.display);
		await page.waitForTimeout(500);
		await page.evaluate(() =>
			Promise.all(frappe.quick_entry.fields_list.filter((f) => f.df.reqd && !f.get_value()).map((f) => f.set_value("Test")))
		);
		await page.evaluate(() => void frappe.quick_entry.get_primary_btn().trigger("click"));
		await expect(page.locator(".modal.show")).toHaveCount(0);
		await page.unroute(url);
		return name;
	}

	async function full_form_create(field) {
		await page.evaluate((n) => frappe.db.exists("Employee Category", n).then((x) => x && frappe.db.delete_doc("Employee Category", n)), FREE);
		const before = await scroll_to(field);
		await page.evaluate((f) => void cur_frm.fields_dict[f].new_doc(), field);
		await page.waitForFunction(() => cur_frm.doctype === "Employee Category");
		await page.waitForTimeout(1000);
		await page.evaluate((n) => cur_frm.set_value("employee_category", n), FREE);
		await page.locator(".page-container.alt-drawer .primary-action:visible").click();
		await page.waitForFunction(() => cur_frm.doctype === "Employee Grade");
		await expect.poll(() => page.evaluate((f) => cur_frm.doc[f], field)).toBe(FREE);
		await expect_kept(field, before);
	}

	test("KS-01 quick entry from a new form", async () => {
		await open_new("Employee");
		await page.evaluate(() => cur_frm.set_value("first_name", "Scroll"));
		for (const [field, doctype] of [["branch", "Branch"], ["health_insurance_provider", "Employee Health Insurance"]]) {
			const before = await scroll_to(field);
			const name = await quick_create(doctype, `void cur_frm.fields_dict.${field}.new_doc()`);
			await expect_kept(field, before);
			expect(await page.evaluate((f) => cur_frm.doc[f], field)).toBe(name);
		}
		expect(await page.evaluate(() => cur_frm.doc.first_name)).toBe("Scroll");
	});

	test("KS-02 the user's scroll wins", async () => {
		await scroll_to("branch");
		await quick_create("Branch", "void cur_frm.fields_dict.branch.new_doc()");
		const { top } = await place("branch");
		await page.mouse.move(1000, 250);
		await page.mouse.wheel(0, 300);
		await page.waitForTimeout(1500);
		expect((await place("branch")).top).toBeGreaterThan(top + 200);
	});

	test("KS-05 new record of the same DocType", async () => {
		const before = await scroll_to("reports_to");
		await page.evaluate(() => void cur_frm.fields_dict.reports_to.new_doc());
		await page.waitForFunction((n) => cur_frm.docname !== n, before.doc);
		await page.waitForTimeout(1000);
		// what Frappe calls once the new record is saved
		const name = await page.evaluate(async () => {
			// one the field accepts (setup/reports_to.py)
			const field = frappe._from_link.field_obj;
			const rows = await frappe.xcall("frappe.desk.search.search_link", field.get_search_args(""));
			const name = rows.map((r) => r.value).find((v) => v && !v.includes("__"));
			await frappe.ui.form.update_calling_link({ doctype: "Employee", name });
			return name;
		});
		await expect_kept("reports_to", before);
		expect(await page.evaluate(() => [cur_frm.doc.reports_to, cur_frm.doc.first_name])).toEqual([name, "Scroll"]);
	});

	test("KS-03 full form from a saved page", async () => {
		await page.goto(`/desk/employee-grade/${data.grade}`);
		await page.waitForFunction((n) => window.cur_frm?.docname === n, data.grade);
		await open_sections();
		await full_form_create("alt_employee_category");
	});

	test("KS-04 full form from a new form", async () => {
		await open_new("Employee Grade");
		await full_form_create("alt_employee_category");
	});

	test("KS-06 Link field in a row", async () => {
		const before = await scroll_to("alt_sub_bands");
		const has_dialog = await page.evaluate(async () => {
			await frappe.model.with_doctype("Sub Band");
			const grid = cur_frm.fields_dict.alt_sub_bands.grid;
			if (!grid.grid_rows.length) grid.add_new_row();
			return !!frappe.get_meta("Sub Band").quick_entry;
		});
		await page.waitForTimeout(500);
		const at = await place("alt_sub_bands");
		const control = `(() => {
			const row = cur_frm.fields_dict.alt_sub_bands.grid.grid_rows[0];
			row.toggle_editable_row?.(true);
			row.on_grid_fields_dict.sub_band.new_doc();
		})()`;
		if (has_dialog) {
			const name = await quick_create("Sub Band", control);
			expect(await page.evaluate(() => cur_frm.doc.alt_sub_bands[0].sub_band)).toBe(name);
		} else {
			await page.evaluate(control);
			await page.waitForFunction(() => cur_frm.doctype === "Sub Band");
			await page.waitForTimeout(1000);
			await page.evaluate(async () => {
				const [{ name }] = await frappe.db.get_list("Sub Band", { limit: 1 });
				await frappe.ui.form.update_calling_link({ doctype: "Sub Band", name });
			});
			expect(await page.evaluate(() => !!cur_frm.doc.alt_sub_bands[0].sub_band)).toBe(true);
		}
		expect(before.doc).toBe(at.doc);
		await expect_kept("alt_sub_bands", at);
		expect(errors).toEqual([]);
	});
});
