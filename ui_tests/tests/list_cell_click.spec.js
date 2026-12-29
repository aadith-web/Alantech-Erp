// Cell values of every list are plain text: a click never adds a filter.
// alantech_branding src/desk/features/listDesign.js (ListView.prototype.setup_filterable).
//
// Real Chromium against the running site, as the HR user of alantech_erp.tests.ui_fixtures_14yr2e597h6
// (bench execute; afterAll deletes it). The test itself saves no records.
//
//   CC-01  every kind of cell value in lists of several modules: no filter, same page
//   CC-02  ID value and subject open the record; so does an empty part of the row
//   CC-03  row checkbox, sorting and a filter set by the user still work
const { test, expect } = require("@playwright/test");
const { execFileSync } = require("child_process");
const path = require("path");

const BENCH = path.resolve(__dirname, "../../../..");
const SITE = process.env.SITE || "alantech.localhost";
const FIXTURES = "alantech_erp.tests.ui_fixtures_14yr2e597h6";
const LISTS = (process.env.LISTS || "User,Employee,Employee Grade,Department,Designation,Leave Application,Attendance,Leave Type,Holiday List,Sales Invoice,Purchase Order,Item,Customer,Lead,Task,Stock Entry,Asset,Notification Log,File").split(",");
// for the lists outside HR; the user is deleted by the fixtures' teardown
const ROLES = ["Accounts User", "Sales User", "Purchase User", "Stock User", "Projects User", "Item Manager"];
const VALUE = '.filterable:not([data-filter^="name,="])';

function bench(fn) {
	const out = execFileSync("bench", ["--site", SITE, "execute", `${FIXTURES}.${fn}`], { cwd: BENCH, encoding: "utf8" });
	const lines = out.split("\n").filter((l) => l.startsWith("{"));
	return lines.length ? JSON.parse(lines[lines.length - 1]) : {};
}

test.describe("List cell clicks", () => {
	let page;

	const filters = () => page.evaluate(() => JSON.stringify(cur_list.filter_area.get()));
	const route = () => page.evaluate(() => frappe.get_route().join("/"));

	async function open(doctype) {
		await page.evaluate((dt) => frappe.set_route("List", dt, "List"), doctype);
		await page.waitForFunction((dt) => window.cur_list?.doctype === dt && cur_list.filter_area && cur_list.data, doctype);
		await page.waitForLoadState("networkidle");
		// Frappe remembers a user's last filters: start without any, so there are rows
		await page.evaluate(() => cur_list.filter_area.clear());
		await expect.poll(filters).toBe("[]");
		await page.waitForLoadState("networkidle");
		await page.waitForFunction(() => !location.search); // the URL follows a moment later
		await page.waitForTimeout(500);
	}

	test.beforeAll(async ({ browser }) => {
		const data = bench("setup");
		execFileSync("bench", ["--site", SITE, "execute", `frappe.get_doc("User", "${data.user}").add_roles`, "--args", JSON.stringify(ROLES)], { cwd: BENCH });
		page = await browser.newPage();
		await page.goto("/login");
		await page.fill("#login_email", data.user);
		await page.fill("#login_password", data.password);
		await page.getByRole("button", { name: "Sign In", exact: true }).click();
		await page.waitForURL("**/desk**");
		await page.waitForFunction(() => window.frappe?.views?.ListView?.prototype.__atListDesign);
	});

	test.afterAll(async () => {
		await page?.close();
		bench("teardown");
	});

	test("CC-01 a click on a value adds no filter, in any list", async () => {
		let clicked = 0;
		for (const doctype of LISTS) {
			if (!(await page.evaluate((dt) => frappe.model.can_read(dt), doctype))) {
				console.log(`${doctype}: skipped, no access`);
				continue;
			}
			await open(doctype);
			const before = [await filters(), await route(), page.url()];
			const fields = await page.evaluate((sel) => {
				const seen = {};
				// lists opened earlier stay in the page, hidden
				document.querySelectorAll("[data-cc]").forEach((el) => el.removeAttribute("data-cc"));
				cur_list.$result.find(".list-row").find(sel).each((_, el) => {
					const r = el.getBoundingClientRect();
					if (!r.width || !el.textContent.trim()) return;
					const key = el.dataset.filter.split(",")[0];
					if (!seen[key]) (seen[key] = true), el.setAttribute("data-cc", key);
				});
				return Object.keys(seen);
			}, VALUE);
			const rows = await page.evaluate(() => cur_list.$result.find(".list-row:visible").length);
			console.log(`${doctype} (${rows} rows): ${fields.join(", ") || "(no values)"}`);
			for (const field of fields) {
				const cell = page.locator(`[data-cc="${field}"]`).first();
				await cell.scrollIntoViewIfNeeded();
				await cell.click();
				await page.waitForTimeout(150);
				expect([await filters(), await route(), page.url()], `${doctype}.${field}`).toEqual(before);
				expect(await cell.evaluate((el) => getComputedStyle(el).cursor), `${doctype}.${field}`).toBe("default");
				clicked++;
			}
		}
		expect(clicked).toBeGreaterThan(5);
	});

	test("CC-02 navigation from the row still works", async () => {
		await open("Employee Grade");
		const subject = page.locator(".frappe-list:visible .list-row .list-subject a:visible").first();
		await subject.click();
		await expect.poll(route).toMatch(/^Form\/Employee Grade\//);

		await open("Employee Grade");
		// an empty part of the row: the row's own click handler
		await page.evaluate(() => cur_list.$result.find(".list-row").first().trigger("click"));
		await expect.poll(route).toMatch(/^Form\/Employee Grade\//);

		await open("Employee Grade");
		const id = page.locator('.frappe-list:visible .list-row [data-filter^="name,="]:visible').first();
		if (await id.count()) {
			await id.click();
			await expect.poll(route).toMatch(/^Form\/Employee Grade\//);
		}
	});

	test("CC-03 selection, sorting and the user's own filter still work", async () => {
		await open("Employee Grade");
		await page.locator(".frappe-list:visible .list-row .list-row-checkbox").first().click();
		expect(await page.evaluate(() => cur_list.get_checked_items().length)).toBe(1);
		await page.evaluate(() => cur_list.clear_checked_items());

		const order = () => page.evaluate(() => `${cur_list.sort_by} ${cur_list.sort_order}`);
		const start = await order();
		await page.evaluate(() => cur_list.$result.find(".list-row-head [data-sort-by]").first().trigger("click"));
		await expect.poll(order).not.toBe(start);

		await page.evaluate(() => cur_list.filter_area.add(cur_list.doctype, "alt_level", "=", "L98"));
		await expect.poll(filters).toContain("L98");
		await expect.poll(() => page.evaluate(() => cur_list.data.length)).toBe(1);
		await page.evaluate(() => cur_list.filter_area.remove("alt_level"));
		await expect.poll(filters).toBe("[]");
	});
});
