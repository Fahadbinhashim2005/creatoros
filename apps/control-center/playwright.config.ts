import { defineConfig } from "@playwright/test";
export default defineConfig({
	testDir: "./tests",
	workers: 1,
	timeout: 25000,
	use: {
		channel: "chrome",
		baseURL: "http://localhost:18092",
		viewport: { width: 1440, height: 940 },
	},
});
