// Full text on hover wherever text is cut off with an ellipsis: the app's one tooltip (.ats-tip),
// alantech_branding src/desk/features/tooltip.js.
//
// Real Chromium against the running site, as the HR user of alantech_erp.tests.ui_fixtures_14yr2e597h6
// (bench execute; afterAll deletes it). The samples are added to the page by the test: nothing is written.
//
//   TT-01  an ellipsis that cuts the text: the full text, wrapping, on screen
//   TT-02  the same box with text that fits: no tooltip
//   TT-03  a line clamp that cuts the text: tooltip
//   TT-04  a title with other text (help, icon name) keeps its tooltip, not the cut text
//   TT-05  a title that repeats the text: shown only when cut, never the browser's box; title put back
//   TT-06  a read-only input and a select too narrow for their value
//   TT-07  the Employee list: a cut-off cell shows its full text
//   TT-08  the Employee profile (Vue island in a shadow root): a cut-off value, e.g. the email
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

const LONG = "Alantech Integrated Systems Private Limited, Plot 42, Industrial Estate Phase II, Chennai 600058 — accounts.receivable.department@example.com";

const tooltip = (page) => page.locator("#at-tip.is-shown");
const anyTip = (page) => page.locator("#at-tip.is-shown, .es-tooltip[data-state='open'], .tooltip.show");

async function away(page) {
	await page.mouse.move(2, 890);
	await page.waitForTimeout(300);
}

test.describe("Tooltips on truncated text", () => {
	let page;

	test.beforeAll(async ({ browser }) => {
		const data = bench("setup");
		page = await browser.newPage();
		await page.goto("/login");
		await page.fill("#login_email", data.user);
		await page.fill("#login_password", data.password);
		await page.getByRole("button", { name: "Sign In", exact: true }).click();
		await page.waitForURL("**/desk**");
		await page.waitForFunction(() => window.frappe?.boot && window.__atTooltips);
		await page.evaluate((LONG) => {
			const box = document.createElement("div");
			box.id = "tt-samples";
			box.style.cssText = "position:fixed;top:120px;right:4px;width:200px;z-index:2000;background:#fff;padding:4px";
			const ell = "display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin:6px 0";
			box.innerHTML = `
				<div id="tt-cut" style="${ell}"><span>${LONG}</span></div>
				<div id="tt-fits" style="${ell}">Short</div>
				<div id="tt-clamp" style="display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">${LONG}</div>
				<div id="tt-help" title="Help text about this field"><div id="tt-help-cut" style="${ell}">${LONG}</div></div>
				<a id="tt-dup" title="${LONG}" style="${ell}">${LONG}</a>
				<a id="tt-dup-fits" title="Short" style="${ell}">Short</a>
				<input id="tt-input" readonly style="width:120px" value="${LONG}">
				<select id="tt-select" style="width:120px"><option>${LONG}</option></select>`;
			document.body.appendChild(box);
		}, LONG);
	});

	test.afterAll(async () => {
		await page?.close();
		bench("teardown");
	});

	test("TT-01 ellipsis: full text, wraps, stays on screen", async () => {
		await away(page);
		await page.hover("#tt-cut span");
		await expect(tooltip(page)).toHaveCount(1);
		await expect(tooltip(page)).toHaveText(LONG);
		await page.waitForTimeout(400); // let the slide-in finish
		const box = await tooltip(page).boundingBox();
		const vw = page.viewportSize().width;
		expect(box.x).toBeGreaterThanOrEqual(0);
		expect(box.x + box.width).toBeLessThanOrEqual(vw);
		expect(box.height).toBeGreaterThan(30); // wrapped onto several lines
		await away(page);
		await expect(tooltip(page)).toHaveCount(0);
	});

	test("TT-02 text that fits: no tooltip", async () => {
		await away(page);
		await page.hover("#tt-fits");
		await page.waitForTimeout(900);
		await expect(anyTip(page)).toHaveCount(0);
	});

	test("TT-03 line clamp", async () => {
		await away(page);
		await page.hover("#tt-clamp");
		await expect(tooltip(page)).toHaveText(LONG);
	});

	test("TT-04 an existing title with other text keeps its tooltip", async () => {
		await away(page);
		await page.hover("#tt-help-cut");
		await expect(tooltip(page)).toHaveText("Help text about this field");
		await away(page);
		await expect(page.locator("#tt-help")).toHaveAttribute("title", "Help text about this field");
	});

	test("TT-05 a title that repeats the text is muted while hovered", async () => {
		await away(page);
		await page.hover("#tt-dup");
		await expect(tooltip(page)).toHaveText(LONG);
		await expect(page.locator("#tt-dup")).not.toHaveAttribute("title", /./);
		await expect(anyTip(page)).toHaveCount(1);
		await away(page);
		await expect(page.locator("#tt-dup")).toHaveAttribute("title", LONG);
		// not cut off: no tooltip of any kind, title back afterwards
		await page.hover("#tt-dup-fits");
		await page.waitForTimeout(900);
		await expect(anyTip(page)).toHaveCount(0);
		await expect(page.locator("#tt-dup-fits")).not.toHaveAttribute("title", /./);
		await away(page);
		await expect(page.locator("#tt-dup-fits")).toHaveAttribute("title", "Short");
	});

	test("TT-06 read-only input and select", async () => {
		await away(page);
		await page.hover("#tt-input");
		await expect(tooltip(page)).toHaveText(LONG);
		await away(page);
		await page.hover("#tt-select");
		await expect(tooltip(page)).toHaveText(LONG);
		await away(page);
	});

	test("TT-07 Employee list: a cut-off element of the real page", async () => {
		await page.evaluate(() => document.getElementById("tt-samples")?.remove());
		await page.goto("/desk/employee");
		await page.waitForSelector(".layout-main-section .ellipsis", { timeout: 30000 });
		await page.waitForTimeout(2000);
		// something the page itself cuts off (e.g. a long filter pill); else a list cell narrowed
		const text = await page.evaluate(() => {
			const all = [...document.querySelectorAll(".layout-main-section *")].filter((el) => {
				const st = getComputedStyle(el);
				return st.textOverflow === "ellipsis" && st.display !== "inline" && el.innerText.trim().length > 4
					&& !el.closest("[title], [data-tip]") && !el.matches("input, select");
			});
			let el = all.find((e) => e.scrollWidth > e.clientWidth + 1);
			if (!el && all[0]) {
				el = all[0];
				el.style.maxWidth = "30px";
			}
			if (!el) return null;
			el.id = "tt-page-cut";
			return el.innerText.replace(/\s+/g, " ").trim();
		});
		test.skip(!text, "nothing with an ellipsis on the Employee list for this user");
		await away(page);
		await page.hover("#tt-page-cut");
		await expect(tooltip(page)).toHaveText(text);
		await expect(anyTip(page)).toHaveCount(1);
	});

	test("TT-08 Employee profile (shadow root): a cut-off value", async () => {
		const name = await page.evaluate(() =>
			frappe.db.get_list("Employee", { fields: ["name"], limit: 1 }).then((r) => r[0]?.name));
		test.skip(!name, "no Employee this user can open");
		await page.goto(`/desk/employee/${name}#profile`);
		await page.waitForFunction(() => [...document.querySelectorAll("*")].some((n) => n.shadowRoot?.querySelector("dd")), null, { timeout: 30000 });
		// the email (or the first value) of the profile card, made too narrow for its text
		const text = await page.evaluate(() => {
			const root = [...document.querySelectorAll("*")].find((n) => n.shadowRoot?.querySelector("dd")).shadowRoot;
			const dd = [...root.querySelectorAll("dd.truncate")].find((d) => d.querySelector("a[href^='mailto:']"))
				|| [...root.querySelectorAll("dd.truncate")].find((d) => d.innerText.trim().length > 4);
			if (!dd) return null;
			if (dd.scrollWidth <= dd.clientWidth + 1) dd.style.maxWidth = "40px";
			dd.id = "tt-shadow-cut";
			return dd.innerText.replace(/\s+/g, " ").trim();
		});
		test.skip(!text, "no value on the profile card");
		await away(page);
		// Playwright's CSS locators pierce open shadow roots
		await page.locator("#tt-shadow-cut").hover();
		await expect(tooltip(page)).toHaveText(text);
		await expect(anyTip(page)).toHaveCount(1);
		// moving inside the island keeps it; leaving hides it
		await page.locator("#tt-shadow-cut").hover({ position: { x: 2, y: 2 } });
		await expect(tooltip(page)).toHaveText(text);
		await away(page);
		await expect(tooltip(page)).toHaveCount(0);
	});
});
