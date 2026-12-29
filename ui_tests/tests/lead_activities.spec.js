// Lead > Activities: one Open Tasks and one Open Events section, each with its own New button
// (alantech_erp/public/js/crm_task_details.js).
// Data: alantech_erp.tests.ui_fixtures_lead_activities (afterAll deletes it).
const { test, expect } = require("@playwright/test");
const { execFileSync } = require("child_process");
const path = require("path");

const BENCH = path.resolve(__dirname, "../../../..");
const SITE = process.env.SITE || "alantech.localhost";

function bench(fn) {
	const out = execFileSync("bench", ["--site", SITE, "execute", `alantech_erp.tests.ui_fixtures_lead_activities.${fn}`], { cwd: BENCH, encoding: "utf8" });
	const lines = out.split("\n").filter((l) => l.startsWith("{"));
	return lines.length ? JSON.parse(lines[lines.length - 1]) : {};
}

test.describe("Lead activities", () => {
	let data;
	test.beforeAll(() => (data = bench("setup")));
	test.afterAll(() => bench("teardown"));

	test("one set of sections; a new task and event appear in them", async ({ page }) => {
		await page.goto("/login");
		await page.fill("#login_email", data.user);
		await page.fill("#login_password", data.password);
		await page.getByRole("button", { name: "Sign In", exact: true }).click();
		await page.waitForURL("**/desk**");
		await page.waitForFunction(() => window.frappe?.views?.ListView);
		await page.evaluate((n) => frappe.set_route("Form", "Lead", n), data.lead);
		await page.waitForFunction((n) => window.cur_frm?.doc?.name === n, data.lead);
		await page.waitForLoadState("networkidle");
		await page.locator(".form-tabs .nav-link:visible", { hasText: "Activities" }).click();

		const tasks = page.locator(".open-tasks");
		const events = page.locator(".open-events");
		const one_set = async () => {
			await page.waitForLoadState("networkidle");
			await page.waitForTimeout(500);
			await expect(tasks).toHaveCount(1);
			await expect(events).toHaveCount(1);
			await expect(page.locator(".new-task-btn")).toHaveCount(1);
			await expect(page.locator(".new-event-btn")).toHaveCount(1);
		};

		// two refreshes before the server answers, as after saving a new Lead
		await page.evaluate(() => {
			cur_frm.refresh();
			cur_frm.refresh();
		});
		await one_set();
		await expect(tasks.locator(".new-task-btn")).toBeVisible();
		await expect(events.locator(".new-event-btn")).toBeVisible();
		await expect(page.getByText("All Activities", { exact: true }).filter({ visible: true })).toBeVisible();
		await expect(page.getByRole("button", { name: "New Email" })).toBeVisible();
		await page.screenshot({ path: "test-results/lead-activities.png" });

		const dialog = page.locator(".modal.show");
		await tasks.locator(".new-task-btn").click();
		await expect(dialog).toHaveCount(1);
		await expect(dialog.locator(".modal-title")).toHaveText("New Task");
		await page.waitForTimeout(1500); // the dialog sets up its fields for a task after it opens
		await dialog.locator('[data-fieldname="description"] .ql-editor[contenteditable=true]').click();
		await page.keyboard.type("Call about the pump", { delay: 30 });
		await page.waitForTimeout(1000); // the editor passes its text to the field a moment after typing
		await dialog.getByRole("button", { name: "Create", exact: true }).click();
		await expect(tasks.getByText("Call about the pump")).toBeVisible();
		await one_set();

		await events.locator(".new-event-btn").click();
		await expect(dialog).toHaveCount(1);
		await expect(dialog.locator(".modal-title")).toHaveText("New Event");
		await page.waitForFunction(() => window.cur_dialog?.title === "New Event");
		await page.waitForTimeout(1500);
		await page.evaluate(() => cur_dialog.set_values({ summary: "Site visit", due_date: "2027-01-04 10:00:00" }));
		await dialog.getByRole("button", { name: "Create", exact: true }).click();
		await expect(events.getByText("Site visit")).toBeVisible();
		await one_set();
		await expect(tasks.getByText("Call about the pump")).toBeVisible();
		await page.screenshot({ path: "test-results/lead-activities-created.png" });
	});
});
