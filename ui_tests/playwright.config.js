// Playwright UI tests of alantech_erp, run against the running bench site (bench start).
//   cd apps/alantech_erp/ui_tests && npm install && npx playwright test
// BASE_URL (default http://alantech.localhost:8000), SITE (default alantech.localhost).
// CHROME_PATH: a Chromium to use instead of Playwright's own download (default: the newest one in
// ~/.cache/ms-playwright, so no `npx playwright install` is needed when one is there).
const fs = require("fs");
const os = require("os");
const path = require("path");
const { defineConfig } = require("@playwright/test");

function cachedChromium() {
	const root = path.join(os.homedir(), ".cache", "ms-playwright");
	if (!fs.existsSync(root)) return undefined;
	const dirs = fs.readdirSync(root).filter((d) => /^chromium-\d+$/.test(d)).sort().reverse();
	for (const d of dirs) {
		const exe = path.join(root, d, "chrome-linux64", "chrome");
		if (fs.existsSync(exe)) return exe;
	}
	return undefined;
}

const executablePath = process.env.CHROME_PATH || cachedChromium();

module.exports = defineConfig({
	testDir: "./tests",
	fullyParallel: false,
	workers: 1,
	retries: 0,
	timeout: 180000,
	expect: { timeout: 20000 },
	reporter: [["list"]],
	use: {
		baseURL: process.env.BASE_URL || "http://alantech.localhost:8000",
		viewport: { width: 1400, height: 900 },
		actionTimeout: 20000,
		navigationTimeout: 30000,
		screenshot: "on",
		trace: "retain-on-failure",
		launchOptions: executablePath ? { executablePath } : {},
	},
});
