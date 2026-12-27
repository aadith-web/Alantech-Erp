// Employee profile: the private section's label uses the first name only
// (alantech_erp public/js/profile_first_name.js).
//
// Real Chromium against the running site, as the HR user of alantech_erp.tests.ui_fixtures_14yr2e597h6
// (bench execute; afterAll deletes it). Nothing is written.
//
//   PF-01  __("Only {0} and HR", [full name]) gives the Employee's First Name; other strings untouched
//   PF-02  the Profile tab shows "Only <first name> and HR", not the full name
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

test.describe("Employee profile: first name in the private label", () => {
	let page;
	let emp;

	test.beforeAll(async ({ browser }) => {
		const data = bench("setup");
		page = await browser.newPage();
		await page.goto("/login");
		await page.fill("#login_email", data.user);
		await page.fill("#login_password", data.password);
		await page.getByRole("button", { name: "Sign In", exact: true }).click();
		await page.waitForURL("**/desk**");
		await page.waitForFunction(() => window.frappe?.boot && window.__?.__al_first_name);
		// an Employee whose full name is longer than the first name
		emp = await page.evaluate(() =>
			frappe.db
				.get_list("Employee", { fields: ["name", "first_name", "employee_name"], limit: 50 })
				.then((r) => r.find((e) => e.first_name && e.employee_name && e.employee_name.trim() !== e.first_name.trim()))
		);
	});

	test.afterAll(async () => {
		await page?.close();
		bench("teardown");
	});

	test("PF-01 the label strings get the first name", async () => {
		test.skip(!emp, "no Employee with a last name this user can open");
		await page.goto(`/desk/employee/${emp.name}`);
		await page.waitForFunction((n) => window.cur_frm?.doc?.name === n, emp.name);
		const out = await page.evaluate((full) => [
			__("Only {0} and HR", [full]),
			__("Only {0} and HR see this", [full]),
			__("Only {0} and HR", ["Someone Else Entirely"]),
			__("Hello {0}", [full]),
		], emp.employee_name);
		expect(out[0]).toBe(`Only ${emp.first_name.trim()} and HR`);
		expect(out[1]).toBe(`Only ${emp.first_name.trim()} and HR see this`);
		expect(out[2]).toBe("Only Someone and HR"); // a colleague: first word
		expect(out[3]).toBe(`Hello ${emp.employee_name}`); // anything else untouched
	});

	test("PF-02 the Profile tab shows the first name", async () => {
		test.skip(!emp, "no Employee with a last name this user can open");
		await page.goto(`/desk/employee/${emp.name}#profile`);
		// Playwright's text locators pierce open shadow roots (the profile is a Vue island)
		const label = page.getByText(/Only \S.* and HR\s*$/).first();
		await expect(label).toBeVisible({ timeout: 30000 });
		await expect(label).toHaveText(`Only ${emp.first_name.trim()} and HR`);
	});
});
