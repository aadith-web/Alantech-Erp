// Country fields list every country and narrow to the search (public/js/country_dropdown.js).
//
// Real Chromium against the running site, as the HR user of alantech_erp.tests.ui_fixtures_14yr2e597h6;
// afterAll deletes the test data. No form is saved.
//
//   CD-01  side drawer and full page: whole list, scrolls to the end, search, pick, reopen
//   CD-02  only matches are shown while the search is still on its way
//   CD-03  another Link field keeps Frappe's limit
const { test, expect } = require("@playwright/test");
const { execFileSync } = require("child_process");
const path = require("path");

const BENCH = path.resolve(__dirname, "../../../..");
const SITE = process.env.SITE || "alantech.localhost";
const FIELD = "alt_nationality";

function bench(fn) {
	const args = ["--site", SITE, "execute", `alantech_erp.tests.ui_fixtures_14yr2e597h6.${fn}`];
	const out = execFileSync("bench", args, { cwd: BENCH, encoding: "utf8" });
	const lines = out.split("\n").filter((l) => l.startsWith("{"));
	return lines.length ? JSON.parse(lines[lines.length - 1]) : {};
}

test.describe("Country dropdown", () => {
	let page;
	let total;

	test.beforeAll(async ({ browser }) => {
		const data = bench("setup");
		page = await browser.newPage();
		await page.goto("/login");
		await page.fill("#login_email", data.user);
		await page.fill("#login_password", data.password);
		await page.getByRole("button", { name: "Sign In", exact: true }).click();
		await page.waitForURL("**/desk**");
		await page.waitForFunction(() => window.frappe?.ui?.form?.ControlLink && frappe.boot);
		total = await page.evaluate(() => frappe.db.count("Country"));
		expect(total).toBeGreaterThan(99);
	});

	test.afterAll(async () => {
		await page?.close();
		bench("teardown");
	});

	const rows = () =>
		page.evaluate((f) => {
			const aw = cur_frm.get_field(f).awesomplete;
			if (!aw.opened) return [];
			return aw.suggestions.map((s) => String(s.value)).filter((v) => !v.endsWith("__link_option"));
		}, FIELD);
	const input = () => page.locator(`[data-fieldname="${FIELD}"] input:visible`).first();
	const option = (name) =>
		page.locator('.awesomplete > [role="listbox"]:not([hidden]) > *').filter({ hasText: new RegExp(`^\\s*${name}\\s*$`) });

	async function open_new(where) {
		await page.evaluate(() => frappe.set_route("List", "Employee"));
		await page.waitForFunction(() => window.cur_list?.doctype === "Employee");
		await page.evaluate(() => frappe.new_doc("Employee"));
		await expect(page.locator(".alt-drawer-expand")).toBeVisible();
		if (where === "full page") await page.locator(".alt-drawer-expand").click();
		await page.waitForTimeout(1500);
		await page.evaluate((f) => cur_frm.scroll_to_field(f), FIELD);
		await page.waitForTimeout(1000);
	}

	for (const where of ["side drawer", "full page"]) {
		test(`CD-01 ${where}`, async () => {
			await open_new(where);
			await input().click();
			await expect.poll(async () => (await rows()).length).toBe(total);

			// the last country can be reached by scrolling the list
			const list = page.locator('.awesomplete > [role="listbox"]:not([hidden])').first();
			const box = await list.boundingBox();
			await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
			await page.mouse.wheel(0, 100000);
			await expect(option("Zimbabwe")).toBeInViewport();
			await page.screenshot({ path: test.info().outputPath("end.png") });

			for (const name of ["India", "Brazil"]) {
				await input().fill(name);
				await expect.poll(rows).toContain(name);
				await page.waitForTimeout(1200);
				const found = await rows();
				expect(found.filter((v) => !v.toLowerCase().includes(name.toLowerCase()))).toEqual([]);
				await page.screenshot({ path: test.info().outputPath(`${name}.png`) });
				await option(name).click();
				await expect.poll(() => page.evaluate((f) => cur_frm.doc[f], FIELD)).toBe(name);
				await expect(input()).toHaveValue(name);
				await page.waitForTimeout(500);
			}

			// reopened with a value: the whole list again
			await input().blur();
			await page.waitForTimeout(500);
			await input().click();
			await expect.poll(async () => (await rows()).length).toBe(total);
			await page.keyboard.press("Escape");
		});
	}

	test("CD-02 slow search", async () => {
		await open_new("side drawer");
		await input().click();
		await expect.poll(async () => (await rows()).length).toBe(total);
		await page.route("**/*search_link*", async (route) => {
			await new Promise((r) => setTimeout(r, 2000));
			await route.continue();
		});
		await input().fill("Brazil");
		expect(await rows()).toEqual(["Brazil"]);
		await page.unroute("**/*search_link*");
	});

	test("CD-03 other Link fields", async () => {
		const out = await page.evaluate(() => {
			const d = new frappe.ui.Dialog({
				fields: [
					{ fieldname: "g", fieldtype: "Link", options: "Gender" },
					{ fieldname: "c", fieldtype: "Link", options: "Country" },
				],
			});
			const of = (f) => [d.get_field(f).get_search_args("").page_length, d.get_field(f).awesomplete.maxItems];
			return { gender: of("g"), country: of("c"), limit: cint(frappe.boot.sysdefaults?.link_field_results_limit) || 10 };
		});
		expect(out.gender).toEqual([out.limit, 99]);
		expect(out.country).toEqual([1000, 1000]);
	});
});
