// ClickUp 14yr2e59611 (https://app.clickup.com/t/1300450000005275/14yr2e59611): Add employee grade - make the
// fields mandatory; Close button; Connections as a small button; Employee Category from the dropdown;
// delete without delay / white screen.
//
// Real Chromium against the running site, as p11.grade.hr@example.com (HR Manager, HR User). Data from
// alantech_erp.tests.ui_fixtures_14yr2e597h6 (bench execute): grades L98-B98 (P11 Category 98) and L99-B99
// (P11 Category 99), a free category P11 Category Free; afterAll deletes them, the levels, the
// categories and the user.
//
//   GF-01  Employee Category, Minimum Gross and Default Salary Structure mandatory: new grade and saved
//          grade not saved without them; a new grade starts with the Default Salary Structure
//   GF-02  Category dropdown: every enabled category (more than 10), used ones "Used by grade ...",
//          no "Filtered by: Grade equals ..." line
//   GF-03  A used category picked: "Category Already Used" at once, the field cleared
//   GF-04  Close on a saved grade: clean -> list; unsaved -> confirm, No stays, Yes -> list, nothing saved
//   GF-05  Connections: one small button with the counts, no side panel; an item opens the filtered list
//   GF-06  Delete: confirmation without the linked-documents lookup; after Delete the list, no page reload
const { test, expect } = require("@playwright/test");
const { execFileSync } = require("child_process");
const path = require("path");

const BENCH = path.resolve(__dirname, "../../../..");
const SITE = process.env.SITE || "alantech.localhost";
const FIXTURES = "alantech_erp.tests.ui_fixtures_14yr2e597h6";

function bench(fn, kwargs) {
	const args = ["--site", SITE, "execute", `${FIXTURES}.${fn}`];
	if (kwargs) args.push("--kwargs", JSON.stringify(kwargs));
	const out = execFileSync("bench", args, { cwd: BENCH, encoding: "utf8" });
	const lines = out.split("\n").filter((l) => l.startsWith("{"));
	return lines.length ? JSON.parse(lines[lines.length - 1]) : {};
}

test.describe.configure({ mode: "serial" });

test.describe("14yr2e59611 Employee Grade form", () => {
	let data, page;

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
	async function openGrade(name) {
		await page.goto(`/desk/employee-grade/${name}`);
		await page.waitForFunction((n) => window.cur_frm && cur_frm.doc.name === n, name);
		await page.waitForTimeout(1500); // refresh scripts, the branding layer and the Connections counts
	}

	async function newGradeDrawer() {
		await page.goto("/desk/employee-grade");
		await page.locator(".primary-action").filter({ visible: true }).first().click();
		await page.waitForFunction(() => window.cur_frm && cur_frm.doctype === "Employee Grade" && cur_frm.is_new());
		await page.waitForTimeout(1200);
	}

	const shot = (name) => page.screenshot({ path: test.info().outputPath(`${name}.png`), fullPage: true });
	const onList = () => page.waitForFunction(() => (frappe.get_route() || [])[0] === "List" && frappe.get_route()[1] === "Employee Grade");
	const button = (name) => page.getByRole("button", { name, exact: true }).filter({ visible: true }).last();

	async function dialog() {
		const body = page.locator(".modal.show .modal-body").filter({ visible: true }).last();
		await expect(body).toBeVisible();
		return body.innerText();
	}

	async function closeDialogs() {
		while (await page.locator(".modal.show").count()) {
			await page.keyboard.press("Escape");
			await page.waitForTimeout(300);
		}
	}

	async function categoryOptions() {
		const input = page.locator('.frappe-control[data-fieldname="alt_employee_category"] input').filter({ visible: true }).first();
		await input.evaluate((el) => el.blur()); // an input that has the focus does not reopen its list
		await input.click();
		await input.fill("");
		const list = page.locator(".awesomplete > ul").filter({ hasText: "Used by grade" }).filter({ visible: true }).first();
		await expect(list).toBeVisible();
		return list;
	}

	// --- tests ---------------------------------------------------------------
	test("GF-01 Employee Category, Minimum Gross and Default Salary Structure are mandatory", async () => {
		await newGradeDrawer();
		const reqd = await page.evaluate(() =>
			["alt_employee_category", "alt_min_gross", "default_salary_structure", "alt_max_gross"].map((f) => !!cur_frm.get_field(f).df.reqd)
		);
		expect(reqd).toEqual([true, true, true, false]); // Maximum Gross optional: blank is no upper limit
		// a new grade starts with the Default Salary Structure; cleared, it is asked for too
		await page.waitForFunction(() => cur_frm.doc.default_salary_structure === "Default Salary Structure");
		await page.evaluate(() => cur_frm.set_value("default_salary_structure", ""));
		await page.evaluate(() => {
			cur_frm.clear_table("alt_sub_bands");
			cur_frm.add_child("alt_sub_bands", { sub_band: "A", gross_amount: 1000 });
			cur_frm.refresh_field("alt_sub_bands");
		});
		await page.keyboard.press("Control+s");
		const text = await dialog();
		await shot("GF-01a_new_missing");
		expect(text).toMatch(/Employee Category/);
		expect(text).toMatch(/Minimum Gross/);
		expect(text).toMatch(/Default Salary Structure/);
		await closeDialogs();
		expect(await page.evaluate(() => cur_frm.is_new())).toBeTruthy();
		await page.locator(".alt-drawer-close").click();

		// saved grade: Category cleared, Save refused, the grade keeps it
		await openGrade(data.grade);
		await page.evaluate(() => cur_frm.set_value("alt_employee_category", ""));
		await page.waitForTimeout(400);
		await page.keyboard.press("Control+s");
		expect(await dialog()).toMatch(/Employee Category/);
		await shot("GF-01b_saved_missing");
		await closeDialogs();
		expect(bench("grade_state", { name: data.grade }).alt_employee_category).toBe(data.categories[0]);

		// saved grade: Default Salary Structure cleared, Save refused
		await openGrade(data.grade);
		await page.evaluate(() => cur_frm.set_value("default_salary_structure", ""));
		await page.waitForTimeout(400);
		await page.keyboard.press("Control+s");
		expect(await dialog()).toMatch(/Default Salary Structure/);
		await shot("GF-01c_saved_no_structure");
		await closeDialogs();
		expect(bench("grade_state", { name: data.grade }).default_salary_structure).toBe("Default Salary Structure");
	});

	test("GF-02 category dropdown lists every category, used ones marked", async () => {
		await openGrade(data.grade);
		const list = await categoryOptions();
		await shot("GF-02_dropdown");
		const items = await list.locator("> *").allInnerTexts();
		const text = items.join("\n");
		const enabled = await page.evaluate(() =>
			frappe.db.get_list("Employee Category", { filters: { enabled: 1 }, pluck: "name", limit: 0 })
		);
		expect(enabled.length).toBeGreaterThan(10);
		for (const name of enabled) expect(text).toContain(name); // all of them, not a page of 10
		expect(text).toContain(`${data.categories[1]}\nUsed by grade ${data.grade_to_delete}`);
		expect(text).toContain("Trainee / Support Staff\nUsed by grade L1-B1");
		expect(text).not.toMatch(/Filtered by: Grade equals/);
		// free ones first: the grade's own and the free test category before any used one
		const firstUsed = items.findIndex((t) => /Used by grade/.test(t));
		const index = (name) => items.findIndex((t) => t.split("\n")[0].trim() === name);
		expect(index(data.categories[0])).toBeLessThan(firstUsed);
		expect(index(data.categories[2])).toBeLessThan(firstUsed);
		await page.keyboard.press("Escape");
	});

	test("GF-03 a used category is refused at once", async () => {
		await openGrade(data.grade);
		const list = await categoryOptions();
		await list.locator("> *").filter({ hasText: data.categories[1] }).first().click();
		const text = await dialog();
		await shot("GF-03_used_category");
		expect(text).toContain(`Employee Category ${data.categories[1]} already belongs to grade ${data.grade_to_delete}`);
		await closeDialogs();
		expect(await page.evaluate(() => cur_frm.doc.alt_employee_category)).toBeFalsy();
		// a free one is kept
		const again = await categoryOptions();
		await again.locator("> *").filter({ hasText: data.categories[2] }).first().click();
		await page.waitForTimeout(1200);
		expect(await page.locator(".modal.show").count()).toBe(0);
		expect(await page.evaluate(() => cur_frm.doc.alt_employee_category)).toBe(data.categories[2]);
	});

	test("GF-04 Close button", async () => {
		// clean: straight to the list
		await openGrade(data.grade);
		await expect(button("Close")).toBeVisible();
		await button("Close").click();
		await onList();

		// unsaved changes: asked; No stays, Yes leaves and nothing is saved
		await openGrade(data.grade);
		await page.evaluate(() => cur_frm.set_value("alt_min_gross", 1234));
		await page.waitForTimeout(400);
		await expect(button("Close")).toBeVisible(); // still there once the form is dirty
		await button("Close").click();
		expect(await dialog()).toContain(`Discard the unsaved changes to ${data.grade}?`);
		await shot("GF-04_close_dirty");
		await button("No").click();
		await page.waitForTimeout(400);
		expect(await page.evaluate(() => cur_frm.doc.name)).toBe(data.grade);
		await button("Close").click();
		await dialog();
		await button("Yes").click();
		await onList();
		expect(bench("grade_state", { name: data.grade }).alt_min_gross).toBe(1000);
		// opened again: the saved values, not the discarded ones
		await openGrade(data.grade);
		expect(await page.evaluate(() => [cur_frm.doc.alt_min_gross, cur_frm.is_dirty()])).toEqual([1000, false]);
	});

	test("GF-05 Connections is one small button", async () => {
		await openGrade(data.grade);
		await expect(page.locator(".alt-gb-links")).toHaveCount(0); // no Linked HR Workflows panel
		await expect(page.locator(".form-dashboard-section.form-links")).toBeHidden();
		const connections = page.getByRole("button", { name: "Connections" }).filter({ visible: true }).first();
		await expect(connections).toBeVisible();
		await connections.click();
		const items = page.locator("[role=menu] [role=menuitem], .dropdown-menu.show .dropdown-item").filter({ visible: true });
		await expect(items).toHaveCount(3);
		expect(await items.allInnerTexts()).toEqual([
			"Employee (0)",
			"Employee Onboarding Template (0)",
			"Employee Separation Template (0)",
		]);
		await shot("GF-05_connections");
		await items.first().click();
		// the Employee list, filtered on the grade (and Active, as the count)
		await page.waitForFunction(
			(grade) => window.cur_list?.doctype === "Employee" && (cur_list.filters || []).some((f) => f[1] === "grade" && f[3] === grade),
			data.grade
		);
		const filters = await page.evaluate(() => cur_list.filter_area.get().map((f) => [f[1], f[3]]));
		expect(filters).toEqual(expect.arrayContaining([["grade", data.grade], ["status", "Active"]]));
	});

	test("GF-06 delete: confirmation at once, then the list without a reload", async () => {
		// opened from a link (the case that reloaded the whole page before)
		await openGrade(data.grade_to_delete);
		const lookups = [];
		page.on("request", (r) => r.url().includes("get_linked_docs_to_delete") && lookups.push(r.url()));
		await page.evaluate(() => (window.__no_reload = true));
		await page.locator("button.menu-more-button").filter({ visible: true }).first().click();
		await page.locator("[role=menu] [role=menuitem]").filter({ hasText: /^\s*Delete/ }).first().click();
		expect(await dialog()).toContain(`Do you want to delete ${data.grade_to_delete}?`);
		await shot("GF-06_confirm");
		expect(lookups).toEqual([]); // no linked-documents round trip before the confirmation
		await button("Delete").click();
		await onList();
		expect(await page.evaluate(() => window.__no_reload)).toBe(true); // same page: no white screen
		await page.waitForTimeout(800);
		await shot("GF-06_list_after_delete");
		expect(bench("grade_state", { name: data.grade_to_delete }).exists).toBe(false);
	});
});
