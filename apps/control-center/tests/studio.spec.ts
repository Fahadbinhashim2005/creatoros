import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";

test("local video inspector keeps the file in the browser", async ({
	page,
}) => {
	const sample = execFileSync("ffmpeg", [
		"-loglevel",
		"error",
		"-f",
		"lavfi",
		"-i",
		"testsrc2=duration=1:size=360x640:rate=24",
		"-an",
		"-c:v",
		"libx264",
		"-pix_fmt",
		"yuv420p",
		"-movflags",
		"frag_keyframe+empty_moov",
		"-f",
		"mp4",
		"pipe:1",
	]);
	await page.goto("/studio");
	await expect(page.getByLabel("Choose a video")).toBeVisible();
	await page.context().setOffline(true);
	const writes: string[] = [];
	page.on("request", (req) => {
		if (
			req.method() !== "GET" &&
			new URL(req.url()).origin === new URL(page.url()).origin
		)
			writes.push(req.url());
	});
	await page.getByLabel("Choose a video").setInputFiles({
		name: "sample.mp4",
		mimeType: "video/mp4",
		buffer: sample,
	});
	await expect(page.getByRole("status")).toContainText("360 × 640");
	await expect(page.getByRole("status")).toContainText("9∶16 vertical");
	await expect(page.locator("video")).toHaveAttribute("src", /^blob:/);
	expect(writes).toEqual([]);
});
test("local dashboard, chart controls and temporary demo", async ({ page }) => {
	const errors: string[] = [];
	page.on("pageerror", (e) => errors.push(e.message));
	await page.goto("/");
	await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
	await page.evaluate(() => document.fonts.ready);
	await expect(page.locator(".recharts-area-curve").first()).toBeVisible();
	await page.screenshot({ path: "../../docs/desktop.png", fullPage: true });
	await page.getByRole("button", { name: "Last 30 days" }).click();
	await page.getByText("Last 7 days").click();
	await expect(page.getByText("vs prior 7 days").first()).toBeVisible();
	await page.getByRole("button", { name: "New draft" }).click();
	await page.getByLabel("Title").fill("Sample test");
	await page.getByText("Save demo draft").click();
	await expect(page.getByText("Sample test")).toBeVisible();
	await page.reload();
	await expect(page.getByText("Plan your first short")).toBeVisible();
	await page.keyboard.press("Control+k");
	await page.getByRole("searchbox").fill("automate");
	await page.getByText("Automate your busywork").click();
	await expect(page.getByText("Use as draft")).toBeVisible();
	expect(errors).toEqual([]);
});
test("private sessions and draft persistence", async ({ page }) => {
	await page.goto("/login");
	await page.getByLabel("Email").fill("e2e@example.test");
	await page.getByLabel("Password").fill("test fixture only");
	await page.getByRole("button", { name: "Sign in", exact: true }).click();
	await expect(page.getByText("Local owner")).toBeVisible();
	await page.getByRole("button", { name: "New draft" }).click();
	await page.getByLabel("Title").fill("Private idea");
	await page.getByLabel("Script or notes").fill("Keep this local");
	await expect(page.getByText(/3 words/)).toBeVisible();
	const file = page.waitForEvent("download");
	await page.getByText("Export text").click();
	expect((await file).suggestedFilename()).toBe("CreatorOS-script.txt");
	await page.getByText("Save draft").click();
	await expect(page.getByText("Private idea")).toBeVisible();
	await page.reload();
	await page.getByText("Private idea").click();
	await expect(page.getByLabel("Script or notes")).toHaveValue(
		"Keep this local",
	);
	await page.getByLabel("Title").fill("Revised idea");
	await page.getByText("Save draft").click();
	await expect(page.getByText("Revised idea")).toBeVisible();
	await page.getByText("Social Accounts").click();
	await page.getByRole("button", { name: "Disconnect" }).first().click();
	await expect(page.getByText("Connect demo")).toBeVisible();
	await page.reload();
	await expect(page.getByText("Connect demo")).toBeVisible();
	await page.getByText("Local owner").click();
	await page.getByText("Sign out").click();
	await expect(page.getByLabel("Password")).toBeVisible();
	await page.goto("/studio");
	await expect(page.getByText("Plan your first short")).toBeVisible();
});
test("narrow layout and offline notice", async ({ page, context }) => {
	await page.setViewportSize({ width: 360, height: 800 });
	await page.goto("/");
	await expect(page.getByText("Upcoming schedule")).toBeVisible();
	await page.evaluate(() => document.fonts.ready);
	await page.screenshot({ path: "../../docs/mobile.png", fullPage: true });
	expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
		360,
	);
	await page.getByText("More", { exact: true }).click();
	await page.locator("dialog").getByText("Settings").click();
	await expect(page.getByText("Owner sign in").last()).toBeVisible();
	await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
	await page.reload();
	await context.setOffline(true);
	await page.reload();
	await expect(page.getByText(/studio is offline/)).toBeVisible();
});
