import { test, expect } from "@playwright/test";
test("owner reviews read-only status on desktop and mobile", async ({
	page,
}) => {
	await page.goto("/login");
	await page.getByLabel("Email").fill("e2e@example.test");
	await page.getByLabel("Password").fill("test fixture only");
	await page.getByRole("button", { name: "Sign in", exact: true }).click();
	await expect(page.getByText("Link your first channel")).toBeVisible();
	await page.locator("main").getByText("Social Accounts").click();
	await expect(page.getByText("Setup required")).toHaveCount(2);
	await page.screenshot({
		path: "test-results/social-desktop.png",
		fullPage: true,
	});
	await page.setViewportSize({ width: 360, height: 800 });
	await page.screenshot({
		path: "test-results/social-mobile.png",
		fullPage: true,
	});
	const fits = async () =>
		expect(
			await page.evaluate(() => document.documentElement.scrollWidth),
		).toBe(360);
	await fits();
	await page.route("**/social/instagram/import", async route => {
		expect(route.request().postDataJSON()).toEqual({username:"@studio",token:"fixture-token"});
		await route.fulfill({status:400,json:{detail:"Fixture rejected"}});
	});
	await page.getByLabel("Instagram username").fill("@studio");
	const tokenField = page.getByLabel("Meta access token");
	await expect(tokenField).toHaveAttribute("type","password");
	await tokenField.fill("fixture-token");
	await page.getByRole("button",{name:"Verify and connect Instagram"}).click();
	await expect(page.getByText("Fixture rejected")).toBeVisible();
	await expect(tokenField).toHaveValue("");
	await page.locator("summary").first().focus();
	await page.keyboard.press("Enter");
	await expect(page.locator("details").first()).not.toHaveAttribute("open", "");
	let linked = false;
	let fail = true;
	const a = {
		provider: "youtube",
		callback: "http://localhost:18092/api/v1/social/youtube/callback",
		setup: null,
		status: "disconnected",
	};
	await page.route("**/social/connections", async (r) => {
		if (fail) {
			fail = false;
			return r.fulfill({ status: 503, json: {} });
		}
		await r.fulfill({
			json: [
				linked
					? {
							...a,
							id: "fixture",
							name: "Studio",
							status: "limited_permissions",
							scopes: ["youtube.readonly"],
							interval: 30,
							last_sync: "2023-01-01T00:00:00Z",
							sync: "idle",
						}
					: a,
			],
		});
	});
	await page.route("**/social/youtube/connect", (r) =>
		r.fulfill({ json: { url: "https://oauth.example.test/consent" } }),
	);
	await page.route("https://oauth.example.test/consent", (r) =>
		r.fulfill({
			contentType: "text/html",
			body:
				'<a href="' +
				a.callback +
				'?state=fixture&amp;code=fixture">Continue</a>',
		}),
	);
	await page.route("**/social/youtube/callback", async (r) => {
		expect(r.request().method()).toBe("POST");
		expect(r.request().headers()["x-csrf-token"]).toBeTruthy();
		linked = true;
		await r.fulfill({ json: { ok: true } });
	});
	await page.route("**/social/connections/fixture", async (r) => {
		expect(r.request().method()).toBe("DELETE");
		linked = false;
		await r.fulfill({ json: { message: "Removed" } });
	});
	await page.reload();
	await page.getByText("Retry", { exact: true }).click();
	await page.getByText("Connect YouTube", { exact: true }).click();
	await page.getByText("Continue").click();
	await expect(page.getByText("limited permissions")).toBeVisible();
	await expect(page.getByText(/Some reports may be missing/)).toBeVisible();
	await expect(page).toHaveURL(/\/accounts$/);
	await expect(page.getByText(/Cached data is stale/)).toBeVisible();
	await fits();
	await page.route("**/social/overview?*", (r) =>
		r.fulfill({
			json: [
				{
					provider: "youtube",
					current: { subscribers: null, posts: 1 },
					totals: { views: 20, total_interactions: 2 },
					series: [{ date: "2026-05-01", views: 20 }],
					coverage: 1,
					zone: "America/Los_Angeles",
					start: "2026-05-01T07:00:00Z",
					end: "2026-05-31T07:00:00Z",
					traffic: {},
				},
			],
		}),
	);
	await page.route("**/social/media?*", (r) =>
		r.fulfill({
			json: {
				items: [
					{
						id: "post",
						title: "മലയാളം",
						kind: "VIDEO",
						status: "public",
						metrics: { views: 0, likes: null },
					},
				],
				more: false,
			},
		}),
	);
	await page.route("**/social/media/post/metrics", (r) =>
		r.fulfill({ json: [] }),
	);
	await page.goto("/analytics");
	await expect(page.getByText("10.00%")).toBeVisible();
	await expect(page.getByText(/Partial totals/)).toBeVisible();
	await page.getByRole("button", { name: /മലയാളം/ }).click();
	await expect(page.getByText(/Recent observations/)).toBeVisible();
	await fits();
	await page.screenshot({
		path: "test-results/social-analytics.png",
		fullPage: true,
	});
	await page.goto("/accounts");
	await page.getByText("Disconnect", { exact: true }).click();
	await page.getByText("Confirm disconnect").click();
	await expect(page.getByText("Removed")).toBeVisible();
	await expect(
		page.getByText("Connect YouTube", { exact: true }),
	).toBeVisible();
});

test("only expiring Instagram access needs renewal", async ({ page }) => {
	await page.route("**/social/connections", (route) =>
		route.fulfill({
			json: ["youtube", "instagram"].map((provider) => ({
				provider, id: provider, name: "Studio", status: "connected",
				sync: "idle", scopes: [], expires: new Date(Date.now() + 3600000).toISOString(),
			})),
		}),
	);
	await page.goto("/login");
	await page.getByLabel("Email").fill("e2e@example.test");
	await page.getByLabel("Password").fill("test fixture only");
	await page.getByRole("button", { name: "Sign in", exact: true }).click();
	await page.getByText("New workspace", { exact: true }).waitFor();
	await page.goto("/accounts");
	const alerts = page.locator("section").filter({ hasText: "Connection alerts" });
	await expect(alerts).toContainText("Instagram");
	await expect(alerts).toContainText("Reconnect by");
	await expect(alerts).not.toContainText("YouTube");
});

test("admin switches between independent workspaces", async ({ page }) => {
	await page.goto("/login");
	await page.getByLabel("Email").fill("e2e@example.test");
	await page.getByLabel("Password").fill("test fixture only");
	await page.getByRole("button", { name: "Sign in", exact: true }).click();
	await page.getByText("New workspace", { exact: true }).click();
	await page.getByLabel("Workspace name").fill("Channel two");
	await page.getByText("Create workspace", { exact: true }).click();
	await expect(
		page.getByLabel("Active workspace").locator("option:checked"),
	).toHaveText("Channel two");
	await page.getByText("New draft", { exact: true }).click();
	await page.getByLabel("Title").fill("Channel two only");
	await page.getByText("Save draft", { exact: true }).click();
	await expect(page.getByText("Channel two only")).toBeVisible();
	await page.getByLabel("Active workspace").selectOption("main");
	await expect(page.getByText("Setup required")).toHaveCount(2);
	await page.getByText("Content Studio", { exact: true }).click();
	await expect(page.getByText("Channel two only")).toHaveCount(0);
	await page
		.getByLabel("Active workspace")
		.selectOption({ label: "Channel two" });
	await expect(page.getByText("Setup required")).toHaveCount(2);
	await page.getByText("Content Studio", { exact: true }).click();
	await expect(page.getByText("Channel two only")).toBeVisible();
});
