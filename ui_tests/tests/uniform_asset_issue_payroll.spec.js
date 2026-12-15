// ClickUp 14yr2e595ga (https://app.clickup.com/t/1300450000005275/14yr2e595ga): uniform / asset issue
// needs completed payroll & salary structure; the deduction of a Left employee relieved a year ago
// still works.
//
// Runs in a real Chromium against the running site, as p11.ui.hr@example.com (HR Manager, HR User,
// Stock Manager). Values are set through the desk form (cur_frm.set_value / frappe.model.set_value) so
// the form scripts run as for a user; Save (Ctrl+S) and Submit use the form's own actions.
// Data: alantech_erp.tests.ui_fixtures_14yr2e595ga through bench execute; beforeAll creates the user
// and picks the data, afterAll cancels / deletes what the tests made and restores the employee.
//
//   UI-01  Asset Handover (Issue), employee without completed payroll: refused with
//          "Cannot issue - Payroll / Salary Structure not completed", nothing saved
//   UI-02  Employee Uniform Issue, same employee: same message
//   UI-03  Asset Handover (Issue), employee with completed payroll: saved and submitted
//   UI-04  that employee set Left, relieved a year ago: a new Issue is refused (Left / Relieved)
//   UI-05  Asset Salary Deduction (Missing) for the Left employee: Payroll Date defaults to today (not
//          the old Relieving Date); submits; its Additional Salary is submitted after the Relieving Date
const { test, expect } = require("@playwright/test");
const { execFileSync } = require("child_process");
const path = require("path");

const BENCH = path.resolve(__dirname, "../../../..");
const SITE = process.env.SITE || "alantech.localhost";
const FIXTURES = "alantech_erp.tests.ui_fixtures_14yr2e595ga";
const MESSAGE = "Cannot issue - Payroll / Salary Structure not completed";

function bench(fn, kwargs) {
	const args = ["--site", SITE, "execute", `${FIXTURES}.${fn}`];
	if (kwargs) args.push("--kwargs", JSON.stringify(kwargs));
	const out = execFileSync("bench", args, { cwd: BENCH, encoding: "utf8" });
	const lines = out.split("\n").filter((l) => l.startsWith("{"));
	return lines.length ? JSON.parse(lines[lines.length - 1]) : {};
}

const today = () => {
	const d = new Date();
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

test.describe.configure({ mode: "serial" });

test.describe("14yr2e595ga uniform / asset issue and Left employee deduction", () => {
	let data, page, relieving;

	test.beforeAll(async ({ browser }) => {
		data = bench("setup");
		page = await browser.newPage();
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

	// --- helpers -------------------------------------------------------------
	async function newForm(doctype) {
		await page.goto(`/desk/${doctype.toLowerCase().replace(/ /g, "-")}/new`);
		await page.waitForFunction((dt) => window.cur_frm && cur_frm.doctype === dt && cur_frm.is_new(), doctype);
		await page.waitForTimeout(500); // onload / refresh scripts
	}

	async function setValues(values) {
		for (const [field, value] of Object.entries(values)) {
			await page.evaluate(([f, v]) => cur_frm.set_value(f, v), [field, value]);
			await page.waitForTimeout(400); // change scripts of that field (server calls)
		}
	}

	async function setRow(table, values) {
		// the first row without the link value (a new form starts with one), else a new row
		await page.evaluate(async ([t, vals]) => {
			const link = Object.keys(vals)[0]; // the row's link field (asset / item_code)
			let row = (cur_frm.doc[t] || []).find((r) => !r[link]);
			if (!row) row = cur_frm.add_child(t);
			for (const [k, v] of Object.entries(vals)) await frappe.model.set_value(row.doctype, row.name, k, v);
			cur_frm.refresh_field(t);
		}, [table, values]);
		await page.waitForTimeout(800);
	}

	const save = () => page.keyboard.press("Control+s");
	const doc = (field) => page.evaluate((f) => cur_frm.doc[f], field);

	async function dialogText() {
		const dialog = page.locator(".modal.show .modal-body").last();
		await expect(dialog).toBeVisible();
		return dialog.innerText();
	}

	async function closeDialogs() {
		while (await page.locator(".modal.show").count()) {
			await page.keyboard.press("Escape");
			await page.waitForTimeout(300);
		}
	}

	async function waitSaved() {
		await page.waitForFunction(() => window.cur_frm && !cur_frm.is_new() && !cur_frm.is_dirty());
	}

	async function submit() {
		await waitSaved();
		await page.locator(".page-actions .primary-action").filter({ hasText: "Submit" }).click();
		await page.getByRole("button", { name: "Yes", exact: true }).filter({ visible: true }).last().click();
		await page.waitForFunction(() => cur_frm.doc.docstatus === 1);
		await page.waitForTimeout(1000);
		await closeDialogs(); // e.g. a "Salary Deduction" message
	}

	async function shot(name) {
		await page.screenshot({ path: test.info().outputPath(`${name}.png`), fullPage: true });
	}

	async function issueAsset(employee, asset = data.asset) {
		await newForm("Employee Asset Handover");
		await setValues({ transaction_type: "Issue", employee });
		// Company comes from the employee; for a Left employee the form does not fetch it
		if (!(await doc("company"))) await setValues({ company: data.company });
		await setRow("items", { asset });
		await save();
	}

	// --- tests ---------------------------------------------------------------
	test("UI-01 asset issue refused without completed payroll", async () => {
		await issueAsset(data.blocked);
		const text = await dialogText();
		await shot("UI-01_asset_issue_refused");
		expect(text).toContain(MESSAGE);
		expect(await page.evaluate(() => cur_frm.is_new())).toBeTruthy(); // nothing saved
		await closeDialogs();
	});

	test("UI-02 uniform issue refused without completed payroll", async () => {
		test.skip(!data.uniform_item, "No uniform item on the site");
		await newForm("Employee Uniform Issue");
		await setValues({ employee: data.blocked });
		await setRow("items", { item_code: data.uniform_item, qty: 1 });
		await save();
		const text = await dialogText();
		await shot("UI-02_uniform_issue_refused");
		expect(text).toContain(MESSAGE);
		expect(await page.evaluate(() => cur_frm.is_new())).toBeTruthy(); // nothing saved
		await closeDialogs();
	});

	test("UI-03 asset issue allowed with completed payroll", async () => {
		await issueAsset(data.ok);
		await waitSaved();
		await submit();
		await shot("UI-03_asset_issued");
		expect(await doc("docstatus")).toBe(1);
		expect(await doc("asset_movement")).toBeTruthy();
	});

	test("UI-04 issue refused once the employee is Left", async () => {
		relieving = bench("leave_a_year_ago", { employee: data.ok }).relieving_date;
		await issueAsset(data.ok, data.asset2); // a free asset: the first one is with the employee now
		const text = await dialogText();
		await shot("UI-04_left_employee_issue_refused");
		expect(text).toContain("Left / Relieved");
		await closeDialogs();
	});

	test("UI-05 Left employee relieved a year ago: missing asset still deducted", async () => {
		test.skip(!relieving, "UI-04 did not set the employee Left");
		await newForm("Asset Salary Deduction");
		await setValues({ reason: "Missing", employee: data.ok });
		await page.waitForFunction((d) => cur_frm.doc.payroll_date === d, today()); // get_payroll_date
		expect(await doc("payroll_date")).not.toBe(relieving);
		await setValues({ asset: data.asset });
		await page.waitForTimeout(1500); // asset value
		if (!(await doc("deduction_amount"))) await setValues({ deduction_amount: 100 });
		await save();
		await waitSaved();
		await submit();
		await shot("UI-05_left_employee_deduction");
		expect(await doc("additional_salary")).toBeTruthy();

		const result = bench("check_deduction", { name: await doc("name") });
		expect(result.docstatus).toBe(1);
		expect(result.additional_salary.docstatus).toBe(1);
		expect(result.additional_salary.payroll_date > relieving).toBe(true);
	});
});
