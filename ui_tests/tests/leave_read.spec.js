// Leave Application list: unread applications are blue per Admin / HR user until opened
// (alantech_erp/public/js/leave_application_read.js, setup/leave_read_status.py).
// Data: alantech_erp.tests.ui_fixtures_leave_read (afterAll deletes it).
const { test, expect } = require("@playwright/test");
const { execFileSync } = require("child_process");
const path = require("path");

const BENCH = path.resolve(__dirname, "../../../..");
const SITE = process.env.SITE || "alantech.localhost";
const BLUE = "rgb(3, 117, 211)";

function bench(fn) {
	const out = execFileSync("bench", ["--site", SITE, "execute", `alantech_erp.tests.ui_fixtures_leave_read.${fn}`], { cwd: BENCH, encoding: "utf8" });
	const lines = out.split("\n").filter((l) => l.startsWith("{"));
	return lines.length ? JSON.parse(lines[lines.length - 1]) : {};
}

test.describe("Leave Application read state", () => {
	let data;
	test.beforeAll(() => (data = bench("setup")));
	test.afterAll(() => bench("teardown"));

	async function login(browser, user) {
		const page = await (await browser.newContext()).newPage();
		await page.goto("/login");
		await page.fill("#login_email", user);
		await page.fill("#login_password", data.password);
		await page.getByRole("button", { name: "Sign In", exact: true }).click();
		await page.waitForURL("**/desk**");
		await page.waitForFunction(() => window.frappe?.views?.ListView);
		return page;
	}

	async function openList(page) {
		await page.evaluate(() => frappe.set_route("List", "Leave Application", "List"));
		await page.waitForFunction((n) => window.cur_list?.doctype === "Leave Application" && cur_list.data?.some((d) => d.name === n), data.names[0]);
		await page.waitForLoadState("networkidle");
	}

	// colours of a row: name link, date cell, status badge
	const look = (page, name) =>
		page.evaluate((n) => {
			const row = [...document.querySelectorAll(".frappe-list .list-row-container")].find(
				(r) => r.offsetParent && r.querySelector(".list-row-checkbox")?.dataset.name === n
			);
			const color = (el) => (el ? getComputedStyle(el).color : null);
			return {
				name: color(row.querySelector(".list-subject a")),
				date: color(row.querySelector('[data-fieldname="from_date"] .filterable, [data-filter^="from_date"]')),
				badge: color(row.querySelector(".es-badge, .indicator-pill")),
			};
		}, name);

	test("blue until this user opens it, kept after a reload and an approval", async ({ browser }) => {
		const [one, two] = data.names;
		const hr1 = await login(browser, data.users[0]);
		await openList(hr1);
		await expect.poll(async () => (await look(hr1, one)).name).toBe(BLUE);
		const unread = await look(hr1, one);
		expect(unread.date).toBe(BLUE);
		await hr1.screenshot({ path: "test-results/leave-unread.png" });

		await hr1.evaluate((n) => frappe.set_route("Form", "Leave Application", n), one);
		await hr1.waitForFunction((n) => window.cur_frm?.doc?.name === n, one);
		await hr1.waitForLoadState("networkidle");
		await openList(hr1);
		await expect.poll(async () => (await look(hr1, one)).name).not.toBe(BLUE);
		expect((await look(hr1, one)).date).not.toBe(BLUE);
		expect((await look(hr1, one)).badge).toBe(unread.badge);
		expect((await look(hr1, two)).name).toBe(BLUE);
		await hr1.screenshot({ path: "test-results/leave-read.png" });

		bench("approve");
		await hr1.reload();
		await openList(hr1);
		await expect.poll(async () => (await look(hr1, two)).name).toBe(BLUE);
		expect((await look(hr1, one)).name).not.toBe(BLUE);

		// another HR user has not opened either
		const hr2 = await login(browser, data.users[1]);
		await openList(hr2);
		await expect.poll(async () => (await look(hr2, one)).name).toBe(BLUE);
		expect((await look(hr2, two)).name).toBe(BLUE);

		// a user who is not Admin / HR gets no indicator
		const other = await login(browser, data.users[2]);
		await openList(other);
		await other.waitForTimeout(1000);
		expect((await look(other, one)).name).not.toBe(BLUE);
		expect(await other.locator(".alt-leave-unread").count()).toBe(0);
	});
});
