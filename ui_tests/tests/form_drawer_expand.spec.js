// Expand / Restore in the header of the new-record drawer (public/js/form_drawer.js), on every Add form.
//
// Real Chromium against the running site, as the HR user of alantech_erp.tests.ui_fixtures_14yr2e597h6;
// afterAll deletes the test data.
//
//   DE-01  Expand fills the screen, Restore gives the side panel back; typed values stay; Save and Close there
//   DE-02  Close from full screen; the next drawer opens at its normal size
//   DE-03  Save from full screen: the saved record is the normal full page, without the drawer's buttons
//   DE-04  Not shown on screens the drawer already fills
//   DE-05  4 fields per row when expanded, 3 / 2 / 1 on narrower screens; the side panel keeps 3
const { test, expect } = require("@playwright/test");
const { execFileSync } = require("child_process");
const path = require("path");

const BENCH = path.resolve(__dirname, "../../../..");
const SITE = process.env.SITE || "alantech.localhost";

function bench(fn) {
	const args = ["--site", SITE, "execute", `alantech_erp.tests.ui_fixtures_14yr2e597h6.${fn}`];
	const out = execFileSync("bench", args, { cwd: BENCH, encoding: "utf8" });
	const lines = out.split("\n").filter((l) => l.startsWith("{"));
	return lines.length ? JSON.parse(lines[lines.length - 1]) : {};
}

test.describe.configure({ mode: "serial" });

test.describe("New-record drawer: Expand / Restore", () => {
	let page;
	const errors = [];

	test.beforeAll(async ({ browser }) => {
		const data = bench("setup");
		page = await browser.newPage();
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

	const drawer = () => page.locator(".page-container.alt-drawer");
	const expand = () => page.locator(".alt-drawer-expand");
	const box = () => drawer().evaluate((el) => {
		const r = el.getBoundingClientRect();
		return [r.left, r.top, r.width, r.height].map(Math.round);
	});
	const SIDE = [580, 0, 820, 900];
	const FULL = [0, 0, 1400, 900];

	async function open_new(doctype) {
		await page.evaluate((d) => frappe.set_route("List", d), doctype);
		await page.waitForFunction((d) => window.cur_list?.doctype === d, doctype);
		await page.evaluate((d) => frappe.new_doc(d), doctype);
		await expect(expand()).toBeVisible();
		await page.waitForTimeout(1500); // refresh scripts, the branding layer, the slide-in
	}

	for (const doctype of ["Employee", "Leave Application", "Employee Grade", "Employee Category"]) {
		test(`DE-01 ${doctype}`, async ({}, info) => {
			await open_new(doctype);
			expect(await box()).toEqual(SIDE);
			await expect(expand()).toHaveAttribute("aria-label", "Expand");
			// icon only, at the left of the title and level with it
			await expect(expand()).toHaveText("");
			const icon = await expand().boundingBox();
			const title = await drawer().locator(".at-pa__lead .es-breadcrumbs__item:visible").first().boundingBox();
			expect(icon.x + icon.width).toBeLessThanOrEqual(title.x);
			expect(Math.abs(icon.y + icon.height / 2 - title.y - title.height / 2)).toBeLessThanOrEqual(2);
			const field = await page.evaluate(() => {
				const f = cur_frm.fields.find((f) => ["Data", "Small Text"].includes(f.df.fieldtype) && f.$input?.is(":visible:enabled"));
				if (!f) return null;
				f.$input.val("Drawer test").trigger("input").trigger("change");
				return f.df.fieldname;
			});
			await page.screenshot({ path: info.outputPath("side.png") });

			await expand().click();
			await expect(expand()).toHaveAttribute("aria-label", "Restore");
			expect(await box()).toEqual(FULL);
			await expect(drawer().locator(".primary-action:visible")).toHaveCount(1);
			await expect(drawer().locator(".alt-drawer-close")).toBeVisible();
			// nothing on top of the panel, at the left where the sidebar was
			expect(await page.evaluate(() => !!document.elementFromPoint(20, 450)?.closest(".alt-drawer"))).toBe(true);
			expect(await drawer().evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
			await page.screenshot({ path: info.outputPath("full.png") });

			await expand().click();
			await expect(expand()).toHaveAttribute("aria-label", "Expand");
			expect(await box()).toEqual(SIDE);
			if (field) expect(await page.evaluate((f) => cur_frm.fields_dict[f].$input.val(), field)).toBe("Drawer test");
		});
	}

	test("DE-02 Close from full screen", async () => {
		await open_new("Employee Category");
		await expand().click();
		expect(await box()).toEqual(FULL);
		await page.locator(".alt-drawer-close").click();
		await expect(drawer()).toHaveCount(0);
		await expect(page.locator("body")).not.toHaveClass(/alt-drawer-full/);
		await open_new("Employee Category");
		expect(await box()).toEqual(SIDE);
		await expect(expand()).toHaveAttribute("aria-label", "Expand");
	});

	test("DE-03 Save from full screen", async () => {
		// a category the fixture knows, so teardown removes it
		await page.evaluate(() => frappe.db.delete_doc("Employee Category", "P11 Category Free"));
		await open_new("Employee Category");
		await expand().click();
		await page.evaluate(() => cur_frm.set_value("employee_category", "P11 Category Free"));
		await drawer().locator(".primary-action:visible").click();
		await page.waitForFunction(() => cur_frm.doc.name === "P11 Category Free" && !cur_frm.is_new());
		await expect(drawer()).toHaveCount(0);
		await expect(expand()).toHaveCount(0);
	});

	for (const doctype of ["Employee", "Leave Application", "Employee Grade"]) {
		test(`DE-05 ${doctype} fields per row`, async () => {
			await open_new(doctype);
			const columns = () => drawer().locator(".std-form-layout .form-section:not(.form-dashboard-section) > .section-body:visible").first()
				.evaluate((el) => getComputedStyle(el).gridTemplateColumns.split(" ").length);
			expect(await columns()).toBe(3);
			await expand().click();
			for (const [width, count] of [[1400, 4], [1200, 3], [1000, 2], [650, 1]]) {
				await page.setViewportSize({ width, height: 900 });
				await expect.poll(columns).toBe(count);
			}
			await page.setViewportSize({ width: 1400, height: 900 });
			await expand().click();
			expect(await columns()).toBe(3);
		});
	}

	test("DE-04 small screen", async () => {
		await open_new("Employee Category");
		await page.setViewportSize({ width: 800, height: 900 });
		await expect(expand()).toBeHidden();
		await expect(page.locator(".alt-drawer-close")).toBeVisible();
		expect(errors).toEqual([]);
	});
});
