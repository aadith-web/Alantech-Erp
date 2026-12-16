// ClickUp 14yr2e597h6 (https://app.clickup.com/t/1300450000005275/14yr2e597h6): Employee Grade inline
// duplicate checks, mandatory Level / Band, row delete, list columns, one Add Row.
//
// Real Chromium against the running site, as p11.grade.hr@example.com (HR Manager, HR User). Data from
// alantech_erp.tests.ui_fixtures_14yr2e597h6 (bench execute): grades L98-B98 (Sub Bands A, B) and
// L99-B99 on test levels; afterAll deletes them, the levels / bands and the user.
//
//   GR-01  Duplicate Sub Band picked in a row: "Duplicate Sub Band" at once (no Save), value cleared
//   GR-02  Level another grade has, picked on a new grade: "Duplicate Level and Band" at once, Level cleared
//   GR-03  Level mandatory: a new grade without Level, and a saved grade with its Level cleared, are not saved
//   GR-04  Sub Bands: one Add Row (the green one); it opens the row editor on a new row
//   GR-05  Sub Bands row delete: trash icon asks "Are you sure you want to delete this row?"; No keeps
//          the row, Yes deletes only that row
//   GR-06  New-grade drawer: one Add Row; a card's delete asks the same question
//   GR-07  List: Employee Category, Minimum Gross, Maximum Gross columns and filters
//   GR-08  List row delete: trash icon, confirmation, the grade is deleted
const { test, expect } = require("@playwright/test");
const { execFileSync } = require("child_process");
const path = require("path");

const BENCH = path.resolve(__dirname, "../../../..");
const SITE = process.env.SITE || "alantech.localhost";
const FIXTURES = "alantech_erp.tests.ui_fixtures_14yr2e597h6";
const CONFIRM = "Are you sure you want to delete this row?";

function bench(fn, kwargs) {
	const args = ["--site", SITE, "execute", `${FIXTURES}.${fn}`];
	if (kwargs) args.push("--kwargs", JSON.stringify(kwargs));
	const out = execFileSync("bench", args, { cwd: BENCH, encoding: "utf8" });
	const lines = out.split("\n").filter((l) => l.startsWith("{"));
	return lines.length ? JSON.parse(lines[lines.length - 1]) : {};
}

test.describe.configure({ mode: "serial" });

test.describe("14yr2e597h6 Employee Grade", () => {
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
		await page.waitForTimeout(1200); // refresh scripts and the grid layer
	}

	async function newGradeDrawer() {
		await page.goto("/desk/employee-grade");
		await page.locator(".primary-action").filter({ visible: true }).first().click();
		await page.waitForFunction(() => window.cur_frm && cur_frm.doctype === "Employee Grade" && cur_frm.is_new());
		await page.waitForTimeout(1200);
	}

	const doc = (field) => page.evaluate((f) => cur_frm.doc[f], field);
	const rows = () => page.evaluate(() => cur_frm.doc.alt_sub_bands.map((r) => r.sub_band || ""));
	const shot = (name) => page.screenshot({ path: test.info().outputPath(`${name}.png`), fullPage: true });

	async function dialog() {
		const body = page.locator(".modal.show .modal-body").filter({ visible: true }).last();
		await expect(body).toBeVisible();
		return body.innerText();
	}

	async function answer(label) {
		await page.getByRole("button", { name: label, exact: true }).filter({ visible: true }).last().click();
		await page.waitForTimeout(600);
	}

	async function closeDialogs() {
		while (await page.locator(".modal.show").count()) {
			await page.keyboard.press("Escape");
			await page.waitForTimeout(300);
		}
	}

	const visibleAddRows = (scope = page) =>
		scope.locator("button").filter({ hasText: /^\s*\+?\s*Add Row\s*$/i }).filter({ visible: true });

	// --- tests ---------------------------------------------------------------
	test("GR-01 duplicate Sub Band refused at once", async () => {
		await openGrade(data.grade);
		const [first] = await rows();
		await page.evaluate((v) => {
			const row = cur_frm.doc.alt_sub_bands[1];
			return frappe.model.set_value(row.doctype, row.name, "sub_band", v);
		}, first);
		const text = await dialog();
		await shot("GR-01_duplicate_sub_band");
		expect(text).toContain(`Sub Band ${first} is already in row 1`);
		await closeDialogs();
		expect((await rows())[1]).toBe(""); // cleared, nothing saved
		expect(await page.evaluate(() => cur_frm.doc.__unsaved)).toBeTruthy();
	});

	test("GR-02 Level of another grade refused at once on a new grade", async () => {
		await newGradeDrawer();
		await page.evaluate(() => cur_frm.set_value("alt_level", "L98"));
		const text = await dialog();
		await shot("GR-02_duplicate_level");
		expect(text).toContain("Level L98 and Band B98 are already used by grade L98-B98");
		await closeDialogs();
		expect(await doc("alt_level")).toBeFalsy();
		expect(await page.evaluate(() => cur_frm.is_new())).toBeTruthy();
	});

	test("GR-03 Level is mandatory", async () => {
		// new grade with a sub band but no Level
		await newGradeDrawer();
		await page.evaluate(() => {
			cur_frm.clear_table("alt_sub_bands");
			cur_frm.add_child("alt_sub_bands", { sub_band: "A", gross_amount: 100 });
			cur_frm.refresh_field("alt_sub_bands");
		});
		await page.keyboard.press("Control+s");
		let text = await dialog();
		await shot("GR-03a_new_without_level");
		expect(text).toMatch(/Level/);
		await closeDialogs();
		expect(await page.evaluate(() => cur_frm.is_new())).toBeTruthy();

		// saved grade: Level cleared, Save refused, the grade keeps its Level
		await openGrade(data.grade);
		expect(await page.evaluate(() => cur_frm.get_field("alt_level").df.reqd)).toBeTruthy();
		await page.evaluate(() => cur_frm.set_value("alt_level", ""));
		await page.waitForTimeout(500);
		await page.keyboard.press("Control+s");
		text = await dialog();
		await shot("GR-03b_saved_without_level");
		expect(text).toMatch(/Level/);
		await closeDialogs();
		expect(bench("grade_state", { name: data.grade }).alt_level).toBe("L98");
	});

	test("GR-04 one Add Row, opening the row editor", async () => {
		await openGrade(data.grade);
		const section = page.locator(".form-section").filter({ has: page.locator('[data-fieldname="alt_sub_bands"]') });
		await expect(visibleAddRows(section)).toHaveCount(1);
		await expect(section.locator(".alt-gb-addrow")).toBeVisible();
		const before = (await rows()).length;
		await section.locator(".alt-gb-addrow").click();
		await page.waitForTimeout(1000);
		await shot("GR-04_add_row_editor");
		expect((await rows()).length).toBe(before + 1);
		await expect(page.locator(".grid-row-open")).toBeVisible(); // the row editor popup
		await page.locator('.grid-row-open [data-act="close"]').first().click();
	});

	test("GR-05 Sub Bands row delete with confirmation", async () => {
		await openGrade(data.grade);
		const before = await rows();
		const trash = page.locator('[data-fieldname="alt_sub_bands"] .grid-body .grid-row .alt-rv-trash');
		await expect(trash).toHaveCount(before.length);

		await trash.nth(1).click();
		expect(await dialog()).toContain(CONFIRM);
		await shot("GR-05_confirm");
		await answer("No");
		expect(await rows()).toEqual(before);

		await trash.nth(1).click();
		await dialog();
		await answer("Yes");
		expect(await rows()).toEqual([before[0], ...before.slice(2)]); // only that row
		await page.keyboard.press("Control+s");
		await page.waitForFunction(() => !cur_frm.is_dirty());
		expect(bench("grade_state", { name: data.grade }).rows.map((r) => r.sub_band)).toEqual([before[0], ...before.slice(2)]);
	});

	test("GR-06 new-grade drawer: one Add Row, card delete confirms", async () => {
		await newGradeDrawer();
		const section = page.locator(".form-section").filter({ has: page.locator('[data-fieldname="alt_sub_bands"]') });
		await expect(section.locator(".alt-tc__add")).toBeHidden();
		await expect(section.locator(".alt-gb-addrow")).toBeVisible();
		const before = (await rows()).length;
		await section.locator(".alt-gb-addrow").click();
		await page.waitForTimeout(800);
		expect((await rows()).length).toBe(before + 1);
		await shot("GR-06_drawer");
		await section.locator(".alt-tc__del").filter({ visible: true }).last().click();
		expect(await dialog()).toContain(CONFIRM);
		await answer("Yes");
		expect((await rows()).length).toBe(before);
		await page.locator(".alt-drawer-close").click();
	});

	test("GR-07 list columns and filters", async () => {
		await page.goto("/desk/employee-grade");
		await page.waitForFunction(() => window.cur_list && cur_list.doctype === "Employee Grade" && cur_list.data.length);
		await page.waitForTimeout(800);
		const columns = await page.evaluate(() => cur_list.columns.filter((c) => c.df).map((c) => c.df.fieldname));
		const filters = await page.evaluate(() => Object.keys(cur_list.page.fields_dict || {}));
		await shot("GR-07_list");
		for (const field of ["alt_employee_category", "alt_min_gross", "alt_max_gross"]) {
			expect(columns).toContain(field);
			expect(filters).toContain(field);
		}
	});

	test("GR-08 list row delete with confirmation", async () => {
		await page.goto("/desk/employee-grade");
		await page.waitForFunction(() => window.cur_list && cur_list.doctype === "Employee Grade" && cur_list.data.length);
		const row = page.locator(".list-row-container").filter({ hasText: data.grade_to_delete });
		await row.locator(".btn-action").click();
		expect(await dialog()).toContain(CONFIRM);
		await shot("GR-08_list_confirm");
		await answer("Yes");
		await page.waitForTimeout(1500);
		expect(bench("grade_state", { name: data.grade_to_delete }).exists).toBe(false);
		await expect(page.locator(".list-row-container").filter({ hasText: data.grade_to_delete })).toHaveCount(0);
	});
});
