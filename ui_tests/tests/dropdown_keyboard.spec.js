// Keyboard navigation of every dropdown field (alantech_branding src/desk/features/selectOpen.js and
// dropdownKeys.js): Up / Down open and move, Enter selects, Esc closes and keeps the value.
//
// Real Chromium against the running site, as the HR user of alantech_erp.tests.ui_fixtures_14yr2e597h6
// (bench execute; afterAll deletes it). The fields are in an unsaved dialog: nothing is written.
//
//   DK-01  Link / Autocomplete: reopen with a value, Esc keeps value and dialog, half-typed text dropped
//   DK-02  Link: Enter while the list is loading does not press the dialog's primary button
//   DK-03  Select: the common list instead of the browser's; arrows, Enter, Esc, Space, letters, Tab
//   DK-04  MultiSelectList: Enter after a search takes the match, Esc keeps the dialog
//   DK-05  child table cells: Up / Down still move between rows, Alt+Down opens the dropdown
//   DK-06  Employee list: a filter and Columns
//   DK-07  a standard list: Columns; "per page" picker where shown
//   DK-08  HR dashboard: Reporting Period
//   DK-09  New Employee drawer: Gender, highlight visible, Enter sets it (not saved)
//   DK-10  Select with the mouse: open, close, pick; in a dialog and a child table
//   DK-11  Select on the Employee form (Current Address Is, salutation) and a dashboard filter
const { test, expect } = require("@playwright/test");
const { execFileSync } = require("child_process");
const path = require("path");

const BENCH = path.resolve(__dirname, "../../../..");
const SITE = process.env.SITE || "alantech.localhost";
const FIXTURES = "alantech_erp.tests.ui_fixtures_14yr2e597h6";

function bench(fn) {
	const out = execFileSync("bench", ["--site", SITE, "execute", `${FIXTURES}.${fn}`], { cwd: BENCH, encoding: "utf8" });
	const lines = out.split("\n").filter((l) => l.startsWith("{"));
	return lines.length ? JSON.parse(lines[lines.length - 1]) : {};
}

test.describe("Dropdown keyboard navigation", () => {
	let page;

	test.beforeAll(async ({ browser }) => {
		const data = bench("setup");
		page = await browser.newPage();
		await page.goto("/login");
		await page.fill("#login_email", data.user);
		await page.fill("#login_password", data.password);
		await page.getByRole("button", { name: "Sign In", exact: true }).click();
		await page.waitForURL("**/desk**");
		await page.waitForFunction(() => window.frappe?.ui?.Dialog && frappe.boot);
		await page.waitForTimeout(1500);
	});

	test.afterAll(async () => {
		await page?.close();
		bench("teardown");
	});

	// --- helpers -------------------------------------------------------------
	const key = async (k, wait = 400) => {
		await page.keyboard.press(k);
		await page.waitForTimeout(wait);
	};

	async function dialog(fields) {
		await page.evaluate((fields) => {
			window.__dk?.hide();
			window.__dk_primary = 0;
			window.__dk = new frappe.ui.Dialog({
				title: "Dropdown keys",
				fields: [{ fieldname: "first", fieldtype: "Data", label: "First" }, ...fields],
				primary_action: () => window.__dk_primary++,
			});
			window.__dk.show();
		}, fields);
		await page.waitForTimeout(900);
	}

	const focus = async (f) => {
		await page.evaluate((f) => window.__dk.get_field(f).input.focus(), f);
		await page.waitForTimeout(900);
	};

	const state = (f) =>
		page.evaluate((f) => {
			const c = window.__dk.get_field(f);
			const aw = c.awesomplete;
			return {
				value: c.get_value(),
				text: c.input.value,
				open: aw ? aw.opened : !!document.querySelector(".at-select-pop"),
				active: aw?.opened ? aw.ul.querySelector('[aria-selected="true"]')?.textContent.trim() : null,
				dialog: window.__dk.display,
				primary: window.__dk_primary,
			};
		}, f);

	// the highlighted row must look different from the other rows, not only carry the attribute
	const expectVisibleHighlight = async (row) => {
		const look = await page.evaluate((row) => {
			const el = [...document.querySelectorAll(row)].find((e) => e.getClientRects().length);
			const bar = (e) => getComputedStyle(e).boxShadow.includes("inset");
			const color = (e) => getComputedStyle(e.querySelector("strong") || e).color;
			const others = [...el.parentElement.children].filter((e) => e !== el && e.getClientRects().length);
			return { bar: bar(el), otherBars: others.filter(bar).length, recolored: others.some((e) => color(e) !== color(el)) };
		}, row);
		expect(look).toEqual({ bar: true, otherBars: 0, recolored: true });
	};
	const OPTION = '.awesomplete > [role="listbox"]:not([hidden]) > [aria-selected="true"]';

	// --- tests ---------------------------------------------------------------
	for (const df of [
		{ fieldname: "f", fieldtype: "Link", options: "Gender", label: "Link" },
		{ fieldname: "f", fieldtype: "Autocomplete", options: ["Alpha", "Beta", "Gamma"], label: "Auto" },
	]) {
		test(`DK-01 ${df.fieldtype}: arrows, Enter, Esc`, async () => {
			await dialog([df]);
			await focus("f");
			await key("ArrowDown");
			const picked = (await state("f")).active;
			await expectVisibleHighlight(OPTION);
			await key("Enter", 900);
			expect(await state("f")).toMatchObject({ value: picked, open: false, dialog: true, primary: 0 });

			// reopen with a value: full list, highlight on the value, then moves
			await key("ArrowDown", 900);
			expect(await state("f")).toMatchObject({ open: true, active: picked });
			await key("ArrowDown");
			expect((await state("f")).active).not.toBe(picked);
			await expectVisibleHighlight(OPTION); // the current value has no bar now
			await page.screenshot({ path: test.info().outputPath("moved.png") });
			await key("Escape");
			expect(await state("f")).toMatchObject({ value: picked, text: picked, open: false, dialog: true });

			// half-typed search, Esc, leave the field: the value stays, the list does not come back
			await key("ArrowUp", 900);
			await page.keyboard.type("a");
			await page.waitForTimeout(100);
			await key("Escape", 1500);
			expect(await state("f")).toMatchObject({ text: picked, open: false, dialog: true });
			await page.evaluate(() => window.__dk.get_field("first").input.focus());
			await page.waitForTimeout(900);
			expect(await state("f")).toMatchObject({ value: picked, text: picked, dialog: true });
		});
	}

	test("DK-02 Link: Enter while loading", async () => {
		await dialog([{ fieldname: "f", fieldtype: "Link", options: "Gender", label: "Link", default: "Female" }]);
		await focus("f");
		await page.route("**/api/**search_link**", async (route) => {
			await new Promise((r) => setTimeout(r, 1200));
			await route.continue();
		});
		// a list not cached yet
		await page.evaluate(() => (window.__dk.get_field("f").$input.cache = {}));
		await page.keyboard.press("ArrowDown");
		await page.keyboard.press("Enter");
		await page.waitForTimeout(2000);
		await page.unroute("**/api/**search_link**");
		expect(await state("f")).toMatchObject({ value: "Female", dialog: true, primary: 0 });
	});

	const POP = ".at-select-pop";
	const ACTIVE = `${POP} [aria-selected="true"]`;

	test("DK-03 Select: the common list, keys", async () => {
		await dialog([
			{ fieldname: "f", fieldtype: "Select", options: "\nOne\nTwo\nThree", label: "Sel", default: "Two" },
		]);
		await page.evaluate(() => {
			window.__dk_changes = 0;
			window.__dk.get_field("f").df.onchange = () => window.__dk_changes++;
		});
		await focus("f");
		const pop = page.locator(POP);
		await key("ArrowDown");
		await expect(pop.locator("[role=option]")).toHaveText(["One", "Two", "Three"]); // no empty row
		await expect(page.locator(ACTIVE)).toHaveText("Two");
		await key("ArrowDown");
		await expect(page.locator(ACTIVE)).toHaveText("Three");
		await expectVisibleHighlight(ACTIVE);
		await key("Escape");
		await expect(pop).toHaveCount(0);
		expect(await state("f")).toMatchObject({ value: "Two", dialog: true, primary: 0 });
		expect(await page.evaluate(() => window.__dk_changes)).toBe(0);

		await key("Space");
		await key("ArrowUp");
		await key("Enter");
		await expect(pop).toHaveCount(0);
		expect(await state("f")).toMatchObject({ value: "One", dialog: true, primary: 0 });
		expect(await page.evaluate(() => window.__dk_changes)).toBe(1);

		await key("ArrowDown");
		await page.keyboard.type("th");
		await expect(page.locator(ACTIVE)).toHaveText("Three");
		await key("Tab");
		await expect(pop).toHaveCount(0);
		expect((await state("f")).value).toBe("One");
	});

	test("DK-10 Select: mouse, in a dialog and a child table", async () => {
		await dialog([
			{ fieldname: "f", fieldtype: "Select", options: "\nOne\nTwo", label: "Sel" },
			{
				fieldname: "t", fieldtype: "Table", label: "T",
				fields: [{ fieldname: "s", fieldtype: "Select", options: "X\nY\nZ", label: "S", in_list_view: 1 }],
				data: [{ s: "X" }, { s: "Y" }],
			},
		]);
		const select = page.locator('.modal.show select[data-fieldname="f"]');
		const pop = page.locator(POP);
		await select.click();
		await expect(pop).toBeVisible();
		await select.click();
		await expect(pop).toHaveCount(0);
		await select.click();
		await page.locator(".modal.show .modal-title").click();
		await expect(pop).toHaveCount(0);
		await select.click();
		await pop.getByText("Two", { exact: true }).click();
		await expect(pop).toHaveCount(0);
		await page.waitForTimeout(400);
		expect(await state("f")).toMatchObject({ value: "Two", dialog: true });

		await page.evaluate(() => window.__dk.fields_dict.t.grid.grid_rows[0].toggle_editable_row());
		await page.waitForTimeout(400);
		await page.locator('.modal.show .grid-row select[data-fieldname="s"]').first().click();
		await page.screenshot({ path: test.info().outputPath("grid-select.png") });
		await pop.getByText("Z", { exact: true }).click();
		await page.waitForTimeout(500);
		expect(await page.evaluate(() => window.__dk.fields_dict.t.grid.data.map((r) => r.s))).toEqual(["Z", "Y"]);
		await page.evaluate(() => window.__dk.hide());
	});

	test("DK-11 Select on the Employee form and the dashboard", async () => {
		await page.goto("/desk/employee/view/list");
		await page.waitForTimeout(2500);
		await page.evaluate(() => frappe.new_doc("Employee"));
		await page.waitForFunction(() => window.cur_frm?.doctype === "Employee" && cur_frm.is_new());
		await page.waitForTimeout(3000);
		const field = page.locator('select[data-fieldname="current_accommodation_type"]').filter({ visible: true }).first();
		await field.scrollIntoViewIfNeeded();
		await field.click();
		await page.waitForTimeout(300);
		await expect(page.locator(`${POP} [role=option]`)).toHaveText(["Rented", "Owned"]);
		await key("ArrowDown");
		await page.screenshot({ path: test.info().outputPath("address.png") });
		await key("Enter");
		expect(await page.evaluate(() => cur_frm.doc.current_accommodation_type)).toBe("Owned");

		await page.locator("select.alt-salutation").filter({ visible: true }).first().click();
		await page.screenshot({ path: test.info().outputPath("salutation.png") });
		await key("Escape");
		await expect(page.locator(POP)).toHaveCount(0);
		expect(await page.evaluate(() => window.cur_frm?.doctype)).toBe("Employee"); // the drawer stays

		await page.goto("/desk/dashboard-view/Human Resource");
		const filter = page.locator(".hrm-select select").filter({ visible: true }).nth(1);
		await filter.waitFor();
		await page.waitForTimeout(1500);
		await filter.click();
		await key("ArrowDown");
		const label = (await page.locator(ACTIVE).innerText()).trim();
		await page.screenshot({ path: test.info().outputPath("dashboard.png") });
		await key("Enter", 1500);
		expect((await filter.locator("option:checked").innerText()).trim()).toBe(label);
	});

	test("DK-04 MultiSelectList", async () => {
		await dialog([{ fieldname: "f", fieldtype: "MultiSelectList", label: "Multi", options: ["Red", "Green", "Blue"] }]);
		const list = () =>
			page.evaluate(() => {
				const c = window.__dk.get_field("f");
				return {
					values: c.get_value(),
					open: c.$list_wrapper.find(".dropdown-menu").hasClass("show"),
					dialog: window.__dk.display,
					primary: window.__dk_primary,
				};
			});
		await page.evaluate(() => window.__dk.get_field("f").$list_wrapper.find("[data-toggle]")[0].focus());
		await page.waitForTimeout(600);
		await key("ArrowDown");
		await key("ArrowDown");
		await key("Enter");
		expect((await list()).values).toEqual(["Green"]);
		await expectVisibleHighlight(".selectable-item.highlighted");
		await page.keyboard.type("blu");
		await page.keyboard.press("Enter"); // before the list is filtered: nothing
		await page.waitForTimeout(700);
		expect((await list()).values).toEqual(["Green"]);
		await key("Enter");
		expect(await list()).toEqual({ values: ["Green", "Blue"], open: true, dialog: true, primary: 0 });
		await key("Escape");
		expect(await list()).toEqual({ values: ["Green", "Blue"], open: false, dialog: true, primary: 0 });
		await key("ArrowDown");
		expect((await list()).open).toBe(true);
		await key("Escape");
	});

	test("DK-05 child table cells", async () => {
		await dialog([
			{
				fieldname: "t", fieldtype: "Table", label: "T",
				fields: [{ fieldname: "a", fieldtype: "Link", options: "Gender", label: "A", in_list_view: 1 }],
				data: [{ a: "Male" }, { a: "Female" }],
			},
		]);
		const cell = () =>
			page.evaluate(() => ({
				row: document.activeElement.closest(".grid-row")?.dataset.idx,
				open: document.activeElement.getAttribute("aria-expanded") === "true",
				data: window.__dk.fields_dict.t.grid.data.map((r) => r.a),
				dialog: window.__dk.display,
			}));
		await page.evaluate(() => {
			const row = window.__dk.fields_dict.t.grid.grid_rows[0];
			row.toggle_editable_row();
			row.on_grid_fields_dict.a.input.focus();
		});
		await page.waitForTimeout(700);
		await key("ArrowDown", 900);
		expect(await cell()).toMatchObject({ row: "2", open: false, data: ["Male", "Female"] });
		await key("ArrowUp", 900);
		expect(await cell()).toMatchObject({ row: "1", open: false });
		await key("Alt+ArrowDown", 900);
		expect(await cell()).toMatchObject({ row: "1", open: true });
		await expectVisibleHighlight(OPTION);
		await key("Escape");
		expect(await cell()).toEqual({ row: "1", open: false, data: ["Male", "Female"], dialog: true });
		await page.evaluate(() => window.__dk.hide());
	});

	test("DK-09 New Employee: Gender", async () => {
		await page.goto("/desk/employee/view/list");
		await page.waitForTimeout(2500);
		await page.evaluate(() => frappe.new_doc("Employee"));
		await page.waitForFunction(() => window.cur_frm?.doctype === "Employee" && cur_frm.is_new());
		await page.waitForTimeout(3000);
		await page.locator('[data-fieldname="gender"] input').filter({ visible: true }).first().click();
		await page.waitForTimeout(1200);
		await key("ArrowDown");
		await key("ArrowDown");
		await expectVisibleHighlight(OPTION);
		await page.screenshot({ path: test.info().outputPath("gender.png") });
		const label = (await page.locator(OPTION).filter({ visible: true }).innerText()).trim();
		await key("Enter", 900);
		expect(await page.evaluate(() => cur_frm.doc.gender)).toBe(label);
	});

	const active = () => page.locator("[data-at-active]");

	test("DK-06 Employee list", async () => {
		await page.goto("/desk/employee/view/list");
		const pill = page.locator(".alt-emp-pill").first();
		await pill.waitFor();
		await page.waitForTimeout(1500);
		const before = await pill.innerText();
		await pill.focus();
		await key("ArrowDown", 1000);
		await expect(page.locator(".alt-emp-pick")).toBeVisible();
		await key("ArrowDown");
		await key("ArrowDown");
		await expect(active()).toHaveCount(1);
		await key("Escape");
		await expect(page.locator(".alt-emp-pick")).toHaveCount(0);
		expect(await pill.innerText()).toBe(before);

		await key("ArrowDown", 1000);
		await key("ArrowDown");
		const label = (await active().innerText()).trim();
		await page.screenshot({ path: test.info().outputPath("employee-filter.png") });
		await key("Enter", 1500);
		await expect(page.locator(".alt-emp-pick")).toHaveCount(0);
		expect(await pill.innerText()).toContain(label);

		await page.locator(".alt-emp-columns").first().focus();
		await key("ArrowDown");
		await key("ArrowDown");
		const box = active().locator("input[type=checkbox]");
		const was = await box.isChecked();
		await key("Enter", 1000);
		expect(await box.isChecked()).toBe(!was);
		await key("Enter", 1000);
		expect(await box.isChecked()).toBe(was);
		await key("Escape");
		await expect(page.locator(".alt-emp-pick")).toHaveCount(0);
	});

	test("DK-07 standard list", async () => {
		await page.goto("/desk/employee-grade/view/list");
		const columns = page.locator(".at-lv-columns").filter({ visible: true }).first();
		await columns.waitFor();
		await page.waitForTimeout(1200);
		await columns.focus();
		await key("ArrowDown");
		await key("ArrowUp");
		await expect(active()).toHaveCount(1);
		await key("Escape");
		await expect(page.locator(".at-lv-pick")).toHaveCount(0);

		const per = page.locator(".at-pager__per-btn").filter({ visible: true }).first();
		if (await per.count()) {
			const text = await per.innerText();
			await per.focus();
			await key("ArrowDown");
			await key("ArrowDown");
			await expect(active()).toHaveCount(1);
			await key("Escape");
			await expect(page.locator(".at-pager__per-menu")).toHaveCount(0);
			expect(await per.innerText()).toBe(text);
		}
	});

	test("DK-08 HR dashboard period", async () => {
		await page.goto("/desk/dashboard-view/Human Resource");
		const period = page.locator(".hrm-period").filter({ visible: true }).first();
		await period.waitFor();
		const text = await period.innerText();
		await period.focus();
		await key("ArrowDown");
		const menu = page.locator(".hrm-period ~ [role=menu]");
		await expect(menu).toBeVisible();
		await key("ArrowDown");
		await page.screenshot({ path: test.info().outputPath("period.png") });
		await key("Escape");
		await expect(menu).toHaveCount(0);
		expect(await period.innerText()).toBe(text);
		await key("ArrowDown");
		await key("ArrowDown");
		const label = (await active().innerText()).trim();
		await key("Enter", 1000);
		await expect(menu).toHaveCount(0);
		expect(await period.innerText()).toContain(label);
	});
});
