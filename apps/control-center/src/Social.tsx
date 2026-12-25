import { useEffect, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
	ArrowRight,
	ChevronRight,
	KeyRound,
	RefreshCw,
	ShieldCheck,
} from "lucide-react";
import { api, type Idea } from "./demo";
import { Platform } from "./Art";
import { LocalVideo } from "./LocalVideo";
import {
	Area,
	AreaChart,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
	CartesianGrid,
} from "recharts";
import "./social.css";

type Account = {
	provider: "youtube" | "instagram";
	setup: string | null;
	unified?: boolean;
	callback: string;
	status: string;
	id?: string;
	name?: string;
	username?: string;
	external_id?: string;
	scopes?: string[];
	last_sync?: string;
	last_detail?: string;
	due?: string;
	error?: string;
	interval?: number;
	sync?: string;
	expires?: string;
};
type Values = Record<string, number | null>;
type Report = {
	provider: string;
	current: Values;
	totals: Values;
	coverage: number;
	previous_views: number | null;
	series: ({ date: string } & Record<string, unknown>)[];
	zone: string;
	start: string;
	end: string;
	traffic: Values;
};
type Media = {
	id: string;
	title: string;
	url?: string;
	published: string;
	kind: string;
	status: string;
	metrics: Values;
};
type History = {
	id: string;
	key: string;
	value: number | null;
	observed: string;
	reason?: string;
};
type Run = {
	id: string;
	started: string;
	state: string;
	requests: number;
	error?: string;
	retry?: string;
};
type Review = {
	id: string;
	decision: string;
	targets: string[];
	disclosure: string;
	notes: string;
	version: number;
};
type Jobs = {
	reviews: Record<string, Review>;
	jobs: {
		id: string;
		draft: string;
		account: string;
		review: string;
		state: string;
		at: string;
	}[];
};
type Action = (path: string, body?: unknown, method?: string) => Promise<void>;
type Props = {
	csrf: string;
	page: string;
	days: number;
	drafts: Idea[];
	go: (page: string) => void;
};
const label = (a: Account) =>
	a.provider === "youtube" ? "YouTube" : "Instagram";
const format = (val?: number | null) =>
	val == null ? "—" : val.toLocaleString("en-IN");
const human = (val: string) => val.replaceAll("_", " ");
const stamp = (val?: string) =>
	val
		? new Date(val).toLocaleString("en-IN", {
				timeZone: "Asia/Kolkata",
				dateStyle: "medium",
				timeStyle: "short",
			})
		: "Never";
const day = (val: string, zone: string) =>
	new Date(val).toLocaleDateString("en-IN", {
		timeZone: zone,
		day: "numeric",
		month: "short",
	});
const stale = (a: Account) =>
	a.last_sync &&
	Date.now() - Date.parse(a.last_sync) > ((a.interval || 60) + 15) * 60000;
function useSocial<T>(path: string, enabled = true) {
	return useQuery({
		queryKey: ["social", path],
		queryFn: () => api<T>(`social/${path}`),
		enabled,
		refetchInterval: 30000,
	});
}

let result = "";
let authorizationError = "";
export async function finishAuthorization() {
	const match = location.pathname.match(
		/^\/api\/v1\/social\/(youtube|instagram)\/callback$/,
	);
	if (!match) return;
	const params = new URLSearchParams(location.search);
	history.replaceState({}, "", "/accounts");
	const root = document.getElementById("root");
	if (root) root.textContent = "Checking authorization…";
	try {
		const me = await api<{ csrf: string }>("me");
		await api(
			`social/${match[1]}/callback`,
			{
				code: params.has("error") ? null : params.get("code"),
				state: params.get("state"),
			},
			me.csrf,
		);
		result = "Account linked. First sync queued.";
	} catch (err) {
		authorizationError = (err as Error).message;
		if (authorizationError.startsWith("Sign in"))
			history.replaceState({}, "", "/login");
	}
}

function Status({ account: a }: { account: Account }) {
	return (
		<span className={`socialState ${a.status === "connected" ? "good" : ""}`}>
			{a.setup ? "Setup required" : human(a.status)}
		</span>
	);
}
function connectionNotice(a: Account) {
	if (a.setup) return "Check the setup guide to restore access.";
	// Google refreshes its short-lived access token automatically.
	const expiry = a.provider === "instagram" && a.expires
		? Date.parse(a.expires)
		: Infinity;
	if (a.status === "reauth_required" || expiry <= Date.now())
		return a.unified
			? "Access lost. Replace the Instagram token."
			: "Access lost. Reconnect this account.";
	if (expiry <= Date.now() + 7 * 86400000)
		return `Reconnect by ${stamp(a.expires)} IST to keep syncing.`;
	if (a.status === "limited_permissions")
		return "Some reports may be missing. Check granted permissions.";
	if (a.error)
		return a.due
			? `Sync failed. Next attempt ${stamp(a.due)} IST.`
			: "Sync stopped. Check the connection and refresh.";
	if (a.sync === "queued" && a.due && Date.now() - Date.parse(a.due) > 120000)
		return "Sync overdue. Check the local worker.";
	if (stale(a)) return "Reports are out of date. Check the last sync.";
}
function Freshness({ account: a }: { account: Account }) {
	return (
		<div>
			<p>
				Last sync · {a.last_sync ? `${stamp(a.last_sync)} IST` : "Pending"}{" "}
				{a.sync !== "idle" && ` · ${a.sync}`}
			</p>
			{stale(a) && (
				<p className="caution">
					Cached data is stale. Check the worker and refresh.
				</p>
			)}
			{a.error && (
				<p className="caution">
					{human(a.error)} {a.due && ` · Next attempt ${stamp(a.due)} IST`}
				</p>
			)}
		</div>
	);
}
function Card({
	account: a,
	act,
	settings,
}: {
	account: Account;
	act: Action;
	settings: boolean;
}) {
	const [confirm, set] = useState(false);
	const yt = a.provider === "youtube";
	return (
		<section className="panel socialCard">
			<div className="socialRow">
				<h2>
					<Platform name={label(a)} />
					{label(a)}
				</h2>
				<Status account={a} />
			</div>
			{a.id ? (
				<>
					<div>
						<strong>{a.name}</strong>
						<p>
							{a.username} · {a.external_id}
						</p>
					</div>
					<Freshness account={a} />
					<p>
						Profile and media ·{" "}
						{a.scopes?.length === 2
							? "Analytics granted"
							: "Analytics permission missing"}
						{!yt && a.expires && ` · Reconnect by ${stamp(a.expires)} IST`}
					</p>
					{settings && (
						<label>
							Automatic sync
							<select
								value={a.interval}
								onChange={(e) =>
									act(
										`connections/${a.id}/preferences`,
										{ minutes: Number(e.target.value) },
										"PUT",
									)
								}
							>
								<option value={30}>Every 30 minutes</option>
								<option value={60}>Every hour</option>
							</select>
						</label>
					)}
					<details>
						<summary>Granted permissions</summary>
						{a.scopes?.map((scope) => (
							<p key={scope}>{scope}</p>
						))}
					</details>
				</>
			) : (
				<p>
					{yt
						? "Choose the Google account that manages this channel. For another channel, create a new workspace."
						: "Connect the professional Instagram account for this workspace using a test token from Meta."}
				</p>
			)}
			{!yt && (
				<form
					className="stack"
					autoComplete="off"
					onSubmit={(e) => {
						e.preventDefault();
						const form = e.currentTarget;
						const values = new FormData(form);
						const token = String(values.get("access") || "").trim();
						const username = String(values.get("handle") || "").trim();
						form.reset();
						act("instagram/import", { username, token });
					}}
				>
					<label>
						Instagram username
						<input
							name="handle"
							defaultValue={a.username || ""}
							placeholder="@yourhandle"
							required
							maxLength={31}
							autoComplete="off"
						/>
					</label>
					<label>
						Meta access token
						<input
							name="access"
							type="password"
							autoComplete="new-password"
							required
							minLength={10}
							maxLength={8192}
							placeholder="Paste token from Generate token"
						/>
					</label>
					<small>
						CreatorOS checks the account and Insights access with Meta, then
						encrypts the token on this laptop.
					</small>
					<button type="submit" className="primary">
						{a.id ? "Replace Instagram token" : "Verify and connect Instagram"}
					</button>
				</form>
			)}
			{(yt || settings) && (a.setup || settings) && (
				<details open={!!a.setup}>
					<summary>Setup guide</summary>
					<p>
						{yt
							? "Enable YouTube Data API v3 and YouTube Analytics API in Google Cloud. Create a web OAuth client."
							: "For older Instagram Login apps only, use the HTTPS callback below. Unified Login test tokens use the form above."}
					</p>
					<p>
						Register this callback
						{!yt && a.callback.startsWith("http:")
							? " after switching to HTTPS"
							: ""}
					</p>
					<code>
						{!yt ? a.callback.replace("http:", "https:") : a.callback}
					</code>
					<p>
						Set{" "}
						{yt
							? "GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI"
							: "META_APP_ID, META_APP_SECRET, META_REDIRECT_URI"}{" "}
						and TOKEN_ENCRYPTION_KEY on the server. Restart CreatorOS.
					</p>
				</details>
			)}
			<div className="socialActions">
				{!a.setup && !a.unified && (
					<button
						className={a.id ? "outline" : "primary"}
						type="button"
						onClick={() => act(`${a.provider}/connect`)}
					>
						{a.id ? "Reconnect" : `Connect ${label(a)}`}
						<ArrowRight size={15} />
					</button>
				)}
				{a.id && (
					<>
						{!a.setup && (
							<button
								className="outline"
								type="button"
								disabled={a.sync !== "idle" || a.status === "reauth_required"}
								onClick={() => act(`connections/${a.id}/sync`)}
							>
								<RefreshCw size={15} />
								Refresh
							</button>
						)}
						{!confirm ? (
							<button type="button" className="link" onClick={() => set(true)}>
								Disconnect
							</button>
						) : (
							<>
								<p>
									Remove credentials, cached reports and rehearsal jobs for{" "}
									{a.name}?
								</p>
								<button
									type="button"
									className="outline"
									onClick={() => act(`connections/${a.id}`, {}, "DELETE")}
								>
									Confirm disconnect
								</button>
								<button
									type="button"
									className="link"
									onClick={() => set(false)}
								>
									Keep account
								</button>
							</>
						)}
					</>
				)}
			</div>
		</section>
	);
}

function Stat({ name, children }: { name: string; children: ReactNode }) {
	return (
		<div>
			<small>{name}</small>
			<strong>{children}</strong>
		</div>
	);
}
function Summary({
	a,
	r,
	days,
	detail,
}: {
	a: Account;
	r: Report;
	days: number;
	detail: boolean;
}) {
	const yt = a.provider === "youtube";
	const t = r.totals;
	const hasTrend =
		yt || r.series.filter((point) => point.views != null).length >= 2;
	// Meta uses an exclusive UTC end date. Label each window by its last included day.
	const chartData = yt
		? r.series
		: r.series.map((point) => ({
				...point,
				date: new Date(Date.parse(point.date) - 86400000)
					.toISOString()
					.slice(0, 10),
			}));
	const rate =
		t.views && t.total_interactions != null
			? `${((100 * t.total_interactions) / t.views).toFixed(2)}%`
			: "—";
	return (
		<section className="panel socialCard">
			<div className="socialRow">
				<h2>
					<Platform name={label(a)} />
					{a.name}
				</h2>
				<Status account={a} />
			</div>
			<div className="socialNumbers">
				<Stat name={yt ? "Subscribers" : "Followers"}>
					{format(yt ? r.current.subscribers : r.current.followers)}
				</Stat>
				<Stat name={yt ? "Public videos" : "Posts"}>
					{format(r.current.posts)}
				</Stat>
				<Stat name={`${days}d views`}>{format(t.views)}</Stat>
				<Stat name="Engagement">{rate}</Stat>
				{detail &&
					(yt ? (
						<>
							<Stat name="Engaged views">{format(t.engagedViews)}</Stat>
							<Stat name="Watch minutes">
								{format(t.estimatedMinutesWatched)}
							</Stat>
							<Stat name="Subscribers gained">
								{format(t.subscribersGained)}
							</Stat>
							<Stat name="Subscribers lost">{format(t.subscribersLost)}</Stat>
						</>
					) : (
						<>
							<Stat name="Reach">{format(t.reach)}</Stat>
							<Stat name="Interactions">{format(t.total_interactions)}</Stat>
						</>
					))}
			</div>
			<small>
				{day(r.start, r.zone)} –{" "}
				{day(new Date(Date.parse(r.end) - 1).toISOString(), r.zone)} · {r.zone}{" "}
				·{" "}
				{yt
					? `${r.coverage}/${days} days reported`
					: `${days}-day reporting window`}
				. {yt ? "Likes + comments + shares" : "Total interactions"} ÷ views ×
				100.
			</small>
			{r.previous_views != null && (
				<p>
					Previous {days} days · {format(r.previous_views)} views
				</p>
			)}
			{!yt && days === 90 && (
				<small>
					Three separate 30-day reports are required. Unique reach cannot be
					added across reports.
				</small>
			)}
			{r.coverage < days && (
				<p className="caution">
					{r.coverage
						? "Partial totals. Unreported days are excluded."
						: "No views reported for this period. Check permissions and sync status."}
				</p>
			)}
			{detail && r.coverage > 0 && !hasTrend && (
				<p>
					One {days}-day report is available. The trend chart will appear after
					a sync adds a second reporting date.
				</p>
			)}
			{detail && r.coverage > 0 && hasTrend && (
				<>
					<h2>{yt ? "Daily views" : `Rolling ${days}-day views`}</h2>
					<div className="socialGraph">
						<ResponsiveContainer width="100%" height={205}>
							<AreaChart
								data={chartData}
								margin={{ top: 6, right: 12, bottom: 0, left: 0 }}
							>
								<CartesianGrid vertical={false} stroke="#333338" />
								<XAxis
									dataKey="date"
									minTickGap={22}
									tickFormatter={(v) => v.slice(5)}
									stroke="#aaa"
									fontSize={11}
								/>
								<YAxis
									width={44}
									stroke="#aaa"
									fontSize={11}
									allowDecimals={false}
								/>
								<Tooltip
									contentStyle={{
										background: "#18181b",
										border: "1px solid #444",
									}}
								/>
								<Area
									dataKey="views"
									stroke="var(--accent)"
									fill="#c5ff4122"
									dot={{ r: 2 }}
									isAnimationActive={false}
								/>
							</AreaChart>
						</ResponsiveContainer>
					</div>
					{yt && (
						<details>
							<summary>Daily views and average duration</summary>
							{r.series
								.filter((s) => s.views != null)
								.map((s) => (
									<p key={s.date}>
										{s.date} · {format(s.views as number)} views ·{" "}
										{format(s.averageViewDuration as number)} seconds
									</p>
								))}
						</details>
					)}
				</>
			)}
			{!!Object.keys(r.traffic).length && (
				<details>
					<summary>90-day traffic sources · views</summary>
					{Object.entries(r.traffic).map(([k, v]) => (
						<p key={k}>
							{human(k)} · {format(v)}
						</p>
					))}
				</details>
			)}
			<Freshness account={a} />
			<small>
				Analytics checked ·{" "}
				{a.last_detail ? `${stamp(a.last_detail)} IST` : "No report yet"}
			</small>
		</section>
	);
}
function HistoryList({ id }: { id: string }) {
	const query = useSocial<History[]>(`media/${id}/metrics`);
	if (query.error) return <p role="alert">Could not load observations.</p>;
	return (
		<details>
			<summary>Recent observations · IST</summary>
			{query.data?.map((m) => (
				<p key={m.id}>
					{stamp(m.observed)} · {human(m.key)} ·{" "}
					{m.reason ? human(m.reason) : format(m.value)}
				</p>
			))}
		</details>
	);
}
function Posts({ a }: { a: Account }) {
	const [offset, move] = useState(0);
	const [selected, select] = useState("");
	const query = useSocial<{ items: Media[]; more: boolean }>(
		`media?account=${a.id}&offset=${offset}`,
	);
	const rows = query.data?.items || [];
	const top = rows
		.filter((m) => m.metrics.views != null)
		.sort((a, b) => Number(b.metrics.views) - Number(a.metrics.views))[0];
	return (
		<section className="panel socialCard">
			<h2>Media · lifetime counters</h2>
			{top && (
				<p>
					Most viewed on this page · {top.title.slice(0, 100)} ·{" "}
					{format(top.metrics.views)} views
				</p>
			)}
			{query.error ? (
				<button
					className="outline"
					type="button"
					onClick={() => query.refetch()}
				>
					Retry media
				</button>
			) : query.isPending ? (
				<p>Loading media…</p>
			) : (
				!rows.length && <p>No media synced yet.</p>
			)}
			{rows.map((m) => (
				<div key={m.id}>
					<button
						type="button"
						className="item"
						aria-expanded={selected === m.id}
						onClick={() => select(selected === m.id ? "" : m.id)}
					>
						<span className="itemInfo">
							<strong>{m.title}</strong>
							<span>
								{m.status} · {m.kind} · {format(m.metrics.views)} views
							</span>
						</span>
						<ChevronRight size={16} />
					</button>
					{selected === m.id && (
						<div className="stack">
							<p className="script">{m.title}</p>
							<small>
								{m.published ? `${stamp(m.published)} IST` : "Date unavailable"}
							</small>
							{m.url && (
								<a href={m.url} target="_blank" rel="noreferrer">
									Open on {label(a)}
								</a>
							)}
							<div className="socialNumbers">
								{Object.entries(m.metrics).map(([key, v]) => (
									<Stat key={key} name={human(key)}>
										{format(v)}
									</Stat>
								))}
							</div>
							<HistoryList id={m.id} />
						</div>
					)}
				</div>
			))}
			<div className="socialActions">
				{offset > 0 && (
					<button
						type="button"
						className="outline"
						onClick={() => move(offset - 20)}
					>
						Previous
					</button>
				)}
				{query.data?.more && (
					<button
						type="button"
						className="outline"
						onClick={() => move(offset + 20)}
					>
						Next
					</button>
				)}
			</div>
		</section>
	);
}
function Activity({ a, act }: { a: Account; act: Action }) {
	const q = useSocial<Run[]>(`connections/${a.id}/sync-status`);
	return (
		<section className="panel socialCard">
			<h2>{label(a)} sync history</h2>
			<Freshness account={a} />
			{q.error ? (
				<p role="alert">Sync history unavailable.</p>
			) : q.data?.length ? (
				q.data.map((run) => (
					<p key={run.id}>
						{stamp(run.started)} IST · {human(run.state)} · {run.requests}{" "}
						requests {run.error && ` · ${human(run.error)}`}
						{run.retry && ` · Retry ${stamp(run.retry)}`}
					</p>
				))
			) : (
				<p>No runs yet.</p>
			)}
			<button
				className="outline"
				type="button"
				onClick={() => act(`connections/${a.id}/sync`)}
			>
				Retry sync
			</button>
		</section>
	);
}

function DraftReview({
	d,
	accounts,
	review,
	act,
}: {
	d: Idea;
	accounts: Account[];
	review?: Review;
	act: Action;
}) {
	const path = `drafts/${d.id}/`;
	const [editing, edit] = useState(false);
	const choices = accounts.filter(
		(a) => d.platform === "Both" || d.platform === label(a),
	);
	const decision = review?.version === d.version ? review : undefined;
	const approved = decision?.decision === "approved";
	return (
		<details className="panel socialCard">
			<summary>
				{d.title} · {decision?.decision || "Review pending"}
			</summary>
			<div className="stack">
				<small>
					{d.platform} · Revision {d.version}
				</small>
				<p className="script">{d.script || "No script"}</p>
				{decision && (
					<p>
						{decision.notes} · {human(decision.disclosure)} ·{" "}
						{decision.targets
							.map(
								(id) =>
									accounts.find((a) => a.id === id)?.name || "Disconnected",
							)
							.join(", ")}
					</p>
				)}
				{approved && !editing ? (
					<>
						<form
							className="stack"
							onSubmit={(e) => {
								e.preventDefault();
								const at = new FormData(e.currentTarget).get("when");
								act(`${path}schedule`, {
									review: decision.id,
									at: `${at}:00+05:30`,
								});
							}}
						>
							<label>
								Rehearsal time · Asia/Kolkata
								<input name="when" required type="datetime-local" />
							</label>
							<button className="primary" type="submit">
								Schedule dry run
							</button>
						</form>
						<button
							className="outline"
							type="button"
							onClick={() => edit(true)}
						>
							Review again
						</button>
					</>
				) : (
					<form
						className="stack"
						onSubmit={(e) => {
							e.preventDefault();
							const f = new FormData(e.currentTarget);
							const action = (
								e.nativeEvent as SubmitEvent
							).submitter?.getAttribute("value");
							if (action !== "approve" && action !== "reject") return;
							act(path + action, {
								version: d.version,
								targets: f.getAll("target"),
								notes: f.get("notes"),
								disclosure: f.get("disclosure"),
								verified: f.has("verified"),
								rights: f.has("rights"),
							});
						}}
					>
						<strong>Target accounts</strong>
						{!choices.length && (
							<p>Connect a matching account before approval.</p>
						)}
						{choices.map((a) => (
							<label className="check" key={a.id}>
								<input type="checkbox" value={a.id} name="target" />
								{label(a)} · {a.name}
							</label>
						))}
						<label>
							Disclosure
							<select name="disclosure">
								<option value="unspecified">Choose disclosure</option>
								<option value="synthetic">Altered or synthetic media</option>
								<option value="original">No synthetic media</option>
							</select>
						</label>
						<label className="check">
							<input type="checkbox" name="rights" />I have rights to the
							visuals, voice and music.
						</label>
						<label className="check">
							<input type="checkbox" name="verified" />I checked the facts and
							financial claims.
						</label>
						<label>
							Review notes
							<textarea name="notes" maxLength={1000} />
						</label>
						<div className="socialActions">
							<button
								type="submit"
								className="primary"
								value="approve"
								disabled={!choices.length}
							>
								Approve for rehearsal
							</button>
							<button type="submit" className="outline" value="reject">
								Reject with notes
							</button>
						</div>
					</form>
				)}
			</div>
		</details>
	);
}

export function Social({ csrf, page, days, drafts, go }: Props) {
	const cache = useQueryClient();
	const connections = useSocial<Account[]>("connections");
	const analytics = page === "analytics";
	const overview = page === "overview" || analytics;
	const reports = useSocial<Report[]>(`overview?days=${days}`, overview);
	const reviews = ["approvals", "calendar", "system"].includes(page);
	const jobs = useSocial<Jobs>("publish-jobs", reviews);
	const [platform, pick] = useState("");
	const [message, say] = useState(page === "accounts" ? result : "");
	const [error, fail] = useState(page === "accounts" ? authorizationError : "");
	useEffect(() => {
		if (page === "accounts") {
			result = "";
			authorizationError = "";
		}
	}, [page]);
	const [busy, wait] = useState(false);
	async function act(path: string, body: unknown = {}, method = "POST") {
		if (busy) return;
		fail("");
		say("");
		wait(true);
		try {
			const response = await api<{ url?: string; message?: string }>(
				`social/${path}`,
				body,
				csrf,
				method,
			);
			if (response.url) {
				location.assign(response.url);
				return;
			}
			say(
				response.message ||
					(path.endsWith("/sync") ? "Sync queued." : "Changes saved."),
			);
		} catch (err) {
			fail((err as Error).message);
		} finally {
			await cache.invalidateQueries({ queryKey: ["social"] });
			wait(false);
		}
	}
	if (
		connections.error ||
		(overview && reports.error) ||
		(reviews && jobs.error)
	)
		return (
			<section className="panel socialCard">
				<p role="alert">
					Social data is unavailable. Check your session and local server.
				</p>
				<button
					className="outline"
					type="button"
					onClick={() => cache.invalidateQueries({ queryKey: ["social"] })}
				>
					Retry
				</button>
			</section>
		);
	if (
		!connections.data ||
		(overview && !reports.data) ||
		(reviews && !jobs.data)
	)
		return <p role="status">Loading workspace…</p>;
	const all = connections.data;
	const linked = all.filter((a) => a.id);
	const notices = linked.map((a) => ({ a, text: connectionNotice(a) }))
		.filter((item) => item.text);
	const active = linked.find((a) => a.provider === platform) || linked[0];
	return (
		<fieldset disabled={busy} className="social stack">
			{notices.length > 0 && (
				<section className="panel socialCard" role="status">
					<h2>Connection alerts</h2>
					{notices.map(({ a, text }) => (
						<p key={a.id} className="caution">
							<strong>{label(a)} · {a.username || a.name}</strong> — {text}
						</p>
					))}
					{page !== "accounts" && page !== "settings" && (
						<button type="button" className="outline" onClick={() => go("accounts")}>
							Review connections
						</button>
					)}
				</section>
			)}
			{message && <p role="status">{message}</p>}
			{error && (
				<p role="alert" className="error">
					{error}
				</p>
			)}
			{(page === "accounts" || page === "settings") && (
				<>
					<div className="socialGrid">
						{all.map((a) => (
							<Card
								key={a.id || a.provider}
								account={a}
								act={act}
								settings={page === "settings"}
							/>
						))}
					</div>
					<p>
						<ShieldCheck size={17} /> Read-only access · Credentials encrypted
						on this laptop. Automatic refresh requires the local worker.
						Publishing is locked.
					</p>
				</>
			)}
			{overview &&
				(!active ? (
					<section className="panel socialCard">
						<h2>
							<KeyRound size={20} />
							Link your first channel
						</h2>
						<p>
							Connect YouTube or Instagram to see your audience, views and
							recent posts. Reports appear after the first sync.
						</p>
						<div className="socialActions">
							<button
								type="button"
								className="primary"
								onClick={() => go("accounts")}
							>
								Social Accounts <ArrowRight size={15} />
							</button>
						</div>
					</section>
				) : (
					<>
						{analytics && (
							<div className="socialActions">
								{linked.map((a) => (
									<button
										type="button"
										key={a.id}
										aria-pressed={a === active}
										className={a === active ? "primary" : "outline"}
										onClick={() => pick(a.provider)}
									>
										{label(a)}
									</button>
								))}
							</div>
						)}
						<div className={analytics ? "stack" : "socialGrid"}>
							{(analytics ? [active] : linked).map((a) => {
								const r = reports.data?.find((r) => r.provider === a.provider);
								return r ? (
									<Summary
										key={a.id}
										a={a}
										r={r}
										days={days}
										detail={analytics}
									/>
								) : null;
							})}
						</div>
						<small>
							— means unavailable. Reports may be delayed. Public views and
							engaged views differ. Neither establishes monetization
							eligibility.
						</small>
						{analytics ? (
							<Posts a={active} key={active.id} />
						) : (
							<div className="socialActions">
								<button
									type="button"
									className="outline"
									onClick={() => go("analytics")}
								>
									Explore analytics <ArrowRight size={15} />
								</button>
								<button
									type="button"
									className="link"
									onClick={() => go("accounts")}
								>
									Manage accounts
								</button>
							</div>
						)}
					</>
				))}
			{page === "system" &&
				(!linked.length ? (
					<p>No linked accounts.</p>
				) : (
					linked.map((a) => <Activity a={a} act={act} key={a.id} />)
				))}
			{page === "approvals" && (
				<>
					<p>
						Review script revisions and simulate a schedule. No video is
						attached or uploaded. Editing a draft cancels its pending
						rehearsals.
					</p>
					{!drafts.length && <p>Create a draft to start a review.</p>}
					{drafts.map((d) => {
						const review = jobs.data?.reviews[d.id || ""];
						return (
							<DraftReview
								key={`${d.id}-${d.version}-${review?.id}`}
								d={d}
								review={review}
								accounts={linked}
								act={act}
							/>
						);
					})}
					<LocalVideo />
				</>
			)}
			{reviews && (
				<section className="panel socialCard">
					<h2>Publishing rehearsals · IST</h2>
					{!jobs.data?.jobs.length && <p>No dry runs scheduled.</p>}
					{jobs.data?.jobs.map((j) => (
						<p key={j.id}>
							{stamp(j.at)} · {drafts.find((d) => d.id === j.draft)?.title} ·{" "}
							{linked.find((a) => a.id === j.account)?.name} · {human(j.state)}
						</p>
					))}
				</section>
			)}
			{page === "revenue" && (
				<section className="panel socialCard">
					<h2>Estimated ad revenue</h2>
					<p>Unavailable. Monetary access is disabled.</p>
					<h2>Digital sales</h2>
					<p>Storefront not connected.</p>
				</section>
			)}
		</fieldset>
	);
}
