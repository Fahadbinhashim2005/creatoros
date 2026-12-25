export type Idea = {
	title: string;
	script: string;
	platform: string;
	id?: string;
	version?: number;
	updated?: string;
};
export type Workspace = {
	youtube: boolean;
	instagram: boolean;
	version: number;
	drafts: Idea[];
	audit: { action: string; created: string }[];
};
export const initial: Workspace = {
	youtube: true,
	instagram: true,
	version: 1,
	drafts: [],
	audit: [],
};
export const empty: Idea = { title: "", script: "", platform: "Both" };
export const reviews = [
	{
		title: "5 AI tools worth your time",
		platform: "YouTube",
		length: "0:48",
		art: "knot",
		note: "Compare five tools on one everyday task and show the result side by side.",
	},
	{
		title: "Build a second brain",
		platform: "Instagram",
		length: "0:36",
		art: "desert",
		note: "Turn a messy inbox into a simple weekly notes routine.",
	},
	{
		title: "Automate your busywork",
		platform: "Both",
		length: "0:54",
		art: "cube",
		note: "Record one repetitive task, build a shortcut and measure the time saved.",
	},
];
export const schedule = [
	{
		title: "The 2-minute focus reset",
		platform: "Instagram",
		length: "0:32",
		art: "wave",
		note: "Today, 6:00 PM",
	},
	{
		title: "Run AI on your laptop",
		platform: "YouTube",
		length: "0:59",
		art: "cube",
		note: "Tomorrow, 10:00 AM",
	},
	{
		title: "A better way to take notes",
		platform: "Both",
		length: "0:45",
		art: "knot",
		note: "Tomorrow, 5:30 PM",
	},
];
export type Video = (typeof reviews)[number];
export const channels = ["YouTube", "Instagram"] as const;
export const colors = ["#c5ff41", "#a98aff", "#6ee2cf", "#ffbb72"];
const yt = [
	18, 26, 20, 28, 30, 24, 39, 34, 26, 21, 32, 36, 29, 43, 49, 37, 30, 35, 44,
	37, 41, 54, 46, 39, 47, 61, 57, 49, 55, 68,
];
const ig = [
	9, 10, 15, 12, 18, 15, 17, 24, 18, 12, 16, 23, 18, 22, 30, 26, 17, 20, 29, 23,
	26, 37, 29, 25, 33, 39, 31, 28, 35, 43,
];
export function metrics(days: number) {
	return Array.from({ length: days * 2 }, (_, i) => {
		const offset = days * 2 - i - 1;
		const date = new Date();
		date.setDate(date.getDate() - offset);
		const index = 29 - (offset % 30);
		const decay = 0.82 ** Math.floor(offset / 30);
		const val = (v: number) => Math.round(v * decay);
		return {
			date: date.toLocaleDateString("en-US", {
				month: "short",
				day: "numeric",
			}),
			YouTube: val(yt[index] * 216),
			Instagram: val(ig[index] * 235),
			sales:
				val([1, 5, 3, 2, 6, 3, 4, 3, 7, 4, 2, 5, 6, 4, 7][index % 15]) * 199,
			posts: [1, 0, 1, 1, 2, 1, 1, 0, 1, 1][index % 10],
		};
	});
}
export const workspaceId =
	sessionStorage.getItem("creatoros.workspace") || "main";

export async function api<T>(
	path: string,
	body?: unknown,
	csrf = "",
	method = "POST",
): Promise<T> {
	const response = await fetch(`/api/v1/${path}`, {
		method: body ? method : "GET",
		headers: {
			"Content-Type": "application/json",
			"X-CSRF-Token": csrf,
			"X-Workspace-ID": workspaceId,
		},
		body: body ? JSON.stringify(body) : undefined,
		cache: "no-store",
	});
	if (!response.ok) {
		const data = await response.json().catch(() => ({}));
		throw new Error(data.detail || "Could not reach the local workspace.");
	}
	return response.json();
}
