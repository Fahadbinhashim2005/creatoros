import { createRoot } from "react-dom/client";
import {
	useState,
	useEffect,
	useRef,
	type ReactNode,
	type FormEvent,
} from "react";
import {
	QueryClient,
	QueryClientProvider,
	useQuery,
} from "@tanstack/react-query";
import {
	LayoutDashboard,
	ChartNoAxesCombined,
	Clapperboard,
	CalendarDays,
	CheckCheck,
	Radio,
	Wallet,
	Inbox,
	Settings,
	Activity as Pulse,
	Search,
	Bell,
	ChevronRight,
	ChevronDown,
	ArrowRight,
	Pause,
	Plus,
	LogOut,
	X,
	LockKeyhole,
	Ellipsis,
	FlaskConical,
	Monitor,
	FileText,
	PanelLeft,
} from "lucide-react";
import { Brand, Platform, Poster } from "./Art";
import { Cards, Chart, Activity, VideoList, kpis, names } from "./Dashboard";
import {
	empty,
	api,
	initial,
	reviews,
	schedule,
	channels,
	type Idea,
	type Workspace,
	type Video,
} from "./demo";
import { LocalVideo, ScriptTools } from "./LocalVideo";
import "./style.css";
import { WorkspaceSwitcher } from "./WorkspaceSwitcher";
import { Social, finishAuthorization } from "./Social";

const cloud = import.meta.env.VITE_CREATOROS_CLOUD === "1";
const workspace = cloud ? "Cloud workspace" : "Local workspace";

const menu = [
	["overview", "Overview", LayoutDashboard],
	["studio", "Content Studio", Clapperboard],
	["approvals", "Approvals", CheckCheck],
	["calendar", "Calendar", CalendarDays],
	["analytics", "Analytics", ChartNoAxesCombined],
	["revenue", "Revenue", Wallet],
	["accounts", "Social Accounts", Radio],
	["inbox", "Inbox", Inbox],
	["system", "System", Pulse],
	["settings", "Settings", Settings],
] as const;
const queryClient = new QueryClient({
	defaultOptions: { queries: { retry: false } },
});
type Owner = { email: string; csrf: string };
type Modal =
	| "new"
	| "search"
	| "more"
	| "pause"
	| "metric"
	| "video"
	| "demo"
	| "alerts"
	| "range"
	| "profile"
	| "details";
function Dialog({
	title,
	close,
	children,
}: {
	title: string;
	close: () => void;
	children: ReactNode;
}) {
	const ref = useRef<HTMLDialogElement>(null);
	useEffect(() => {
		ref.current?.showModal();
		ref.current?.querySelector<HTMLInputElement>("input")?.focus();
	}, [title]);
	return (
		<dialog ref={ref} onCancel={close} aria-label={title}>
			<div className="panelHead">
				<h2>{title}</h2>
				<button
					type="button"
					className="icon"
					aria-label="Close"
					onClick={close}
				>
					<X size={20} />
				</button>
			</div>
			{children}
		</dialog>
	);
}

function App() {
	const [page, setPage] = useState(location.pathname.slice(1) || "overview");
	const [modal, show] = useState<Modal | null>(null);
	const [days, period] = useState(30);
	const [search, find] = useState("");
	const [metric, pick] = useState(0);
	const [video, choose] = useState(reviews[0]);
	const [idea, setIdea] = useState<Idea>(empty);
	const [sample, change] = useState(initial);
	const [error, report] = useState("");
	const [busy, wait] = useState(false);
	const [collapse, toggle] = useState(false);
	const [seen, mark] = useState(false);
	const me = useQuery({
		queryKey: ["profile"],
		queryFn: async () => {
			try {
				return await api<Owner>("me");
			} catch (err) {
				if ((err as Error).message.startsWith("Sign in")) return null;
				throw err;
			}
		},
		refetchInterval: cloud ? false : 60000,
	});
	const owner = me.data;
	const local = !!owner && !cloud;
	const db = useQuery({
		queryKey: ["workspace", owner?.csrf],
		queryFn: () => api<Workspace>("overview"),
		enabled: !!owner,
		refetchInterval: cloud ? false : 15000,
	});
	const data = owner ? db.data || initial : sample;
	const current = menu.find((m) => m[0] === page) || menu[0];
	const home = current[0] === "overview";
	const go = (path: string) => {
		history.pushState({}, "", `/${path}`);
		setPage(path);
		show(null);
		report("");
		window.scrollTo(0, 0);
	};
	const open = (what: Modal | null) => {
		report("");
		find("");
		show(what);
	};
	useEffect(() => {
		function back() {
			setPage(location.pathname.slice(1) || "overview");
			show(null);
			report("");
		}
		function keys(e: KeyboardEvent) {
			if ((e.ctrlKey || e.metaKey) && e.key === "k") {
				e.preventDefault();
				find("");
				show("search");
			}
		}
		window.addEventListener("popstate", back);
		window.addEventListener("keydown", keys);
		return () => {
			window.removeEventListener("popstate", back);
			window.removeEventListener("keydown", keys);
		};
	}, []);
	useEffect(() => {
		if (me.data === null) {
			setIdea(empty);
			show(null);
			queryClient.removeQueries({ queryKey: ["workspace"] });
			queryClient.removeQueries({ queryKey: ["social"] });
		}
	}, [me.data]);
	async function run(fn: () => Promise<void>) {
		if (busy) return;
		wait(true);
		report("");
		try {
			await fn();
		} catch (err) {
			report((err as Error).message);
		} finally {
			wait(false);
		}
	}
	const alert = error && (
		<p className="error" role="alert">
			{error}
		</p>
	);
	function signIn(e: FormEvent<HTMLFormElement>) {
		e.preventDefault();
		const credentials = Object.fromEntries(new FormData(e.currentTarget));
		run(async () => {
			await api("auth/login", credentials);
			const result = await me.refetch();
			if (!result.data) throw Error("Allow site cookies to sign in.");
			change(initial);
			go("overview");
		});
	}
	function signOut() {
		run(async () => {
			await api("auth/logout", {}, owner?.csrf);
			sessionStorage.removeItem("creatoros.workspace");
			queryClient.clear();
			location.replace("/login");
		});
	}
	function draft(value = empty) {
		setIdea(value);
		open("new");
	}
	function save(e: FormEvent) {
		e.preventDefault();
		if (!idea.title.trim()) {
			report("Enter a title.");
			return;
		}
		run(async () => {
			if (owner) {
				const { title, script, platform, version, id } = idea;
				await api(
					id ? `content/${id}` : "content",
					{ title: title.trim(), script, platform, version },
					owner.csrf,
					id ? "PUT" : "POST",
				);
				await db.refetch();
			} else {
				const saved = {
					...idea,
					id: idea.id || crypto.randomUUID(),
					version: (idea.version || 0) + 1,
					updated: new Date().toISOString(),
				};
				change({
					...sample,
					drafts: [saved, ...sample.drafts.filter((d) => d.id !== saved.id)],
				});
			}
			setIdea(empty);
			go("studio");
		});
	}
	function connect(provider: "youtube" | "instagram") {
		run(async () => {
			if (!owner) {
				change({ ...sample, [provider]: !sample[provider] });
				return;
			}
			await api(
				`connections/${provider}`,
				{ version: data.version, connected: !data[provider] },
				owner.csrf,
			);
			await db.refetch();
		});
	}
	const examine = (v: Video) => {
		choose(v);
		open("video");
	};
	const inspect = (i: number) => {
		pick(i);
		open("metric");
	};
	const nav = menu.map(([key, label, Icon], i) => (
		<div key={key}>
			{[0, 4, 8].includes(i) && (
				<div className="group">
					{i === 0 ? "Workspace" : i === 4 ? "Insights" : "Manage"}
				</div>
			)}
			<button
				type="button"
				className={key === current[0] ? "active" : ""}
				aria-current={key === current[0] ? "page" : undefined}
				onClick={() => go(key)}
				title={label}
			>
				<Icon size={18} />
				<span>{label}</span>
				{key === "approvals" && !local && <em>3</em>}
			</button>
		</div>
	));
	const notices = (
		<div className="stack">
			<p>
				{local
					? "Review your saved scripts and check rehearsal status."
					: "Three sample videos are waiting for review."}
			</p>
			<button type="button" className="outline" onClick={() => go("approvals")}>
				{local ? "Open approvals" : "Review samples"} <ArrowRight size={16} />
			</button>
			<p>
				Publishing is paused. This build has no external posting, paid AI or
				checkout connections.
			</p>
		</div>
	);
	const profile = (
		<div className="stack">
			<p>
				{owner
					? owner.email
					: "Explore the sample workspace. Sign in to keep drafts on this laptop."}
			</p>
			<button
				disabled={busy}
				type="button"
				className="primary"
				onClick={owner ? signOut : () => go("login")}
			>
				{owner ? "Sign out" : "Owner sign in"}
				<ArrowRight size={16} />
			</button>
		</div>
	);
	const stats = kpis(days)[metric];
	const draftRows = (list: Idea[]) =>
		list.map((d) => (
			<button
				className="item"
				key={d.id}
				type="button"
				onClick={() => draft(d)}
			>
				<FileText size={20} />
				<span className="itemInfo">
					<strong>{d.title}</strong>
					<span>
						{d.platform} · Edit {d.version} ·{" "}
						{new Date(d.updated || "").toLocaleDateString()}
					</span>
				</span>
				<ChevronRight size={16} />
			</button>
		));
	const matches = (name: string) =>
		name.toLowerCase().includes(search.toLowerCase().trim());
	const found = local
		? []
		: [...reviews, ...schedule].filter((v) => matches(v.title));
	const matchingDrafts = data.drafts.filter((d) => matches(d.title));
	const matchingPages = menu.filter((m) => matches(m[1]));
	if (me.isPending || (owner && db.isPending))
		return (
			<main className="center">
				<Brand />
			</main>
		);
	if (me.error || (owner && db.error))
		return (
			<main className="center">
				<Brand />
				<p>
					{cloud
						? "Cloud workspace unavailable. Check your connection."
						: "Local workspace unavailable. Check that CreatorOS is running."}
				</p>
				<button
					className="primary"
					type="button"
					onClick={() => location.reload()}
				>
					Reconnect
				</button>
			</main>
		);
	if (page === "login" && location.port === "4173")
		return (
			<main className="center login">
				<section className="panel pad stack">
					<Brand />
					<h2>Open your private workspace</h2>
					<p>
						Double-click Start CreatorOS.cmd on this laptop.
						<br />
						Owner sign-in opens in a separate window.
					</p>
					<button type="button" className="outline" onClick={() => go("demo")}>
						Back to preview
					</button>
				</section>
			</main>
		);
	if ((cloud || page === "login") && !owner)
		return (
			<main className="center login">
				<form className="panel stack" onSubmit={signIn}>
					<Brand />
					<h1>Owner sign in</h1>
					<p>
						{cloud
							? "Sign in to access your private cloud drafts."
							: "Open your private workspace on this laptop."}
					</p>
					<label>
						Email
						<input name="email" type="email" required autoComplete="username" />
					</label>
					<label>
						Password
						<input
							name="password"
							type="password"
							required
							autoComplete="current-password"
						/>
					</label>
					{alert}
					<button type="submit" className="primary" disabled={busy}>
						Sign in <ArrowRight size={17} />
					</button>
					{!cloud && (
						<>
							<button className="link" type="button" onClick={() => go("demo")}>
								Explore the demo
							</button>
							<small>
								First time? Run Start CreatorOS.cmd to create your local login.
							</small>
						</>
					)}
				</form>
			</main>
		);
	return (
		<div className={collapse ? "app compact" : "app"}>
			<aside>
				<Brand />
				<nav>{nav}</nav>
				<button
					type="button"
					className="person"
					onClick={() => open("profile")}
				>
					<span className="avatar">
						{owner ? owner.email.slice(0, 2).toUpperCase() : "DS"}
					</span>
					<span>
						<strong>{owner ? owner.email.split("@")[0] : "Demo Studio"}</strong>
						<small>
							{owner
								? cloud
									? "Cloud owner"
									: "Local owner"
								: "Owner sign in"}
						</small>
					</span>
					{owner ? <LogOut size={16} /> : <ChevronRight size={16} />}
				</button>
			</aside>
			<div className="shell">
				<header>
					<button
						className="icon fold"
						type="button"
						aria-label="Toggle sidebar"
						onClick={() => toggle(!collapse)}
					>
						<PanelLeft size={18} />
					</button>
					<div className="mobile">
						<Brand />
					</div>
					<button
						type="button"
						className="search"
						aria-label="Search workspace"
						onClick={() => open("search")}
					>
						<Search size={16} />
						<span>Search workspace...</span>
						<kbd>Ctrl K</kbd>
					</button>
					<div className="tools">
						{!local && (
							<button
								type="button"
								className="demo"
								onClick={() => open("demo")}
							>
								<FlaskConical size={14} />
								Demo mode
							</button>
						)}
						<button
							type="button"
							className="pause"
							aria-label="Publishing paused"
							onClick={() => open("pause")}
						>
							<Pause size={13} fill="currentColor" />
							<span>Publishing paused</span>
						</button>
						<button
							type="button"
							className="icon bell"
							aria-label="Notifications"
							onClick={() => {
								mark(true);
								open("alerts");
							}}
						>
							<Bell size={19} />
							{!seen && <i />}
						</button>
					</div>
				</header>
				<main className="content">
					{local && <WorkspaceSwitcher csrf={owner.csrf} />}
					<div className="pagehead">
						<div>
							<h1>{current[1]}</h1>
							<p>
								{local && page !== "studio"
									? home || page === "analytics"
										? "Provider reports · Updated by your local worker"
										: "Private workspace · Asia/Kolkata"
									: home
										? "Your content, performance and upcoming posts."
										: page === "studio"
											? owner
												? cloud
													? "Saved to your cloud workspace. Refresh for the latest edits."
													: "Drafts saved on this laptop."
												: "Temporary drafts disappear on reload. Sign in to keep them."
											: "Demo mode · Sample data only"}
							</p>
						</div>
						<div className="actions">
							{(home ||
								page === "analytics" ||
								(!local && page === "revenue")) && (
								<button
									type="button"
									className="outline"
									onClick={() => open("range")}
								>
									<CalendarDays size={16} />
									Last {days} days
									<ChevronDown size={14} />
								</button>
							)}
							<button type="button" className="primary" onClick={() => draft()}>
								<Plus size={18} />
								New draft
							</button>
						</div>
					</div>
					{!modal && alert}
					{!local && (home || page === "analytics") && (
						<Cards days={days} open={inspect} />
					)}
					<div className={home && !local ? "grid" : "stack"}>
						{local && page !== "studio" && page !== "inbox" && (
							<Social
								key={current[0]}
								csrf={owner.csrf}
								page={current[0]}
								days={days}
								drafts={data.drafts}
								go={go}
							/>
						)}
						{!local && (home || page === "analytics") && <Chart days={days} />}
						{!local && (home || page === "approvals") && (
							<section className="panel">
								<div className="panelHead">
									<h2>
										Pending approvals <em>3</em>
									</h2>
									{home && (
										<button
											type="button"
											className="link"
											onClick={() => go("approvals")}
										>
											View all <ArrowRight size={14} />
										</button>
									)}
								</div>
								<VideoList items={reviews} select={examine} />
							</section>
						)}
						{!local && (home || page === "calendar") && (
							<section className="panel">
								<div className="panelHead">
									<h2>Upcoming schedule</h2>
									{home ? (
										<button
											type="button"
											className="link"
											onClick={() => go("calendar")}
										>
											Calendar <ArrowRight size={14} />
										</button>
									) : (
										<small>Sample · IST</small>
									)}
								</div>
								<VideoList upcoming items={schedule} select={examine} />
							</section>
						)}
						{!local && (home || page === "system") && (
							<Activity
								data={data}
								open={() => open(home ? "details" : "pause")}
							/>
						)}
						{page === "studio" && (
							<section className="panel">
								<div className="panelHead">
									<h2>
										Drafts <em>{data.drafts.length}</em>
									</h2>
									{!owner && (
										<button
											type="button"
											className="link"
											onClick={() => go("login")}
										>
											Sign in
										</button>
									)}
								</div>
								{draftRows(data.drafts)}
								{!data.drafts.length && (
									<div className="empty">
										<Clapperboard />
										<h2>Plan your first short</h2>
										<p>Capture an idea, write a script and choose a channel.</p>
										<button
											type="button"
											className="outline"
											onClick={() => draft()}
										>
											Create a draft
										</button>
									</div>
								)}
							</section>
						)}
						{page === "studio" && <LocalVideo />}
						{!local && page === "accounts" && (
							<section className="panel">
								{(["youtube", "instagram"] as const).map((ch, i) => (
									<div className="item" key={ch}>
										<Platform name={channels[i]} />
										<span className="itemInfo">
											<strong>{channels[i]}</strong>
											<span>
												{data[ch] ? "Demo connected" : "Disconnected"}
											</span>
										</span>
										<button
											type="button"
											className="outline"
											disabled={busy}
											onClick={() => connect(ch)}
										>
											{data[ch] ? "Disconnect" : "Connect demo"}
										</button>
									</div>
								))}
								<p className="note">
									These are mock accounts. Historical sample metrics stay
									visible when disconnected.
								</p>
							</section>
						)}
						{page === "inbox" && (
							<section className="panel pad">{notices}</section>
						)}
						{page === "settings" && (
							<section className="panel pad">
								<h2>{workspace}</h2>
								{profile}
								<p className="note">
									Paid AI off · Budget ₹0 · Live payments off · Publishing
									paused
								</p>
							</section>
						)}
						{!local && page === "revenue" && (
							<section className="panel pad">
								<h2>Sample product sales</h2>
								<p>
									Illustrative gross sales at ₹199 per item. Fees and refunds
									are excluded.
								</p>
								<button
									type="button"
									className="outline"
									onClick={() => inspect(2)}
								>
									{kpis(days)[2].value} · See breakdown
								</button>
							</section>
						)}
					</div>
					<footer>
						<Monitor size={14} />
						{cloud ? "Cloud drafts" : "This laptop"} <span>·</span>{" "}
						{local ? "Read-only social access" : "Demo metrics and schedules"}{" "}
						<span>·</span> {owner ? "Signed in" : "Preview only"}
					</footer>
				</main>
			</div>
			<nav className="bottom">
				{[0, 1, 2, 4].map((n, i) => {
					const [key, , Icon] = menu[n];
					return (
						<button
							type="button"
							key={key}
							className={current[0] === key ? "selected" : ""}
							onClick={() => go(key)}
						>
							<Icon size={19} />
							{["Home", "Studio", "Review", "Analytics"][i]}
						</button>
					);
				})}
				<button type="button" onClick={() => open("more")}>
					<Ellipsis size={19} />
					More
				</button>
			</nav>
			{modal && (
				<Dialog
					title={
						{
							new: idea.id ? "Edit draft" : "New draft",
							search: "Search workspace",
							more: "Workspace",
							pause: "Publishing paused",
							metric: names[metric],
							video: video.title,
							demo: "Demo mode",
							alerts: "Notifications",
							range: "Date range",
							profile: workspace,
							details: "System status",
						}[modal]
					}
					close={() => open(null)}
				>
					{alert}
					{modal === "new" && (
						<form className="stack" onSubmit={save}>
							<label>
								Title
								<input
									required
									maxLength={120}
									placeholder="What’s your video about?"
									value={idea.title}
									onChange={(e) => setIdea({ ...idea, title: e.target.value })}
								/>
							</label>
							<label>
								Channel
								<select
									value={idea.platform}
									onChange={(e) =>
										setIdea({ ...idea, platform: e.target.value })
									}
								>
									<option value="Both">YouTube and Instagram</option>
									<option>YouTube</option>
									<option>Instagram</option>
								</select>
							</label>
							<label>
								Script or notes
								<textarea
									rows={6}
									value={idea.script}
									maxLength={12000}
									onChange={(e) => setIdea({ ...idea, script: e.target.value })}
									placeholder="Start with your opening line…"
								/>
							</label>
							<ScriptTools idea={idea} />
							<small>
								{owner
									? cloud
										? "Saved to your private cloud workspace."
										: "Saved privately on this laptop."
									: "Demo drafts last until you reload or sign in."}
							</small>
							<button type="submit" className="primary" disabled={busy}>
								{owner ? "Save draft" : "Save demo draft"}
							</button>
						</form>
					)}
					{modal === "range" &&
						[7, 30, 90].map((d) => (
							<button
								type="button"
								className="item"
								key={d}
								onClick={() => {
									period(d);
									show(null);
								}}
							>
								Last {d} days {d === days && <CheckCheck size={18} />}
							</button>
						))}
					{modal === "more" && (
						<>
							<nav>{nav}</nav>
							{profile}
						</>
					)}
					{modal === "search" && (
						<>
							<input
								type="search"
								aria-label="Search"
								placeholder="Find pages, drafts and videos…"
								value={search}
								onChange={(e) => find(e.target.value)}
							/>
							{matchingPages.map(([key, name, Icon]) => (
								<button
									key={key}
									type="button"
									className="item"
									onClick={() => go(key)}
								>
									<Icon size={17} />
									{name}
								</button>
							))}
							{draftRows(matchingDrafts)}
							<VideoList items={found} select={examine} />
							{!matchingDrafts.length &&
								!matchingPages.length &&
								!found.length && <p>No matches found.</p>}
						</>
					)}
					{modal === "video" && (
						<div className="stack">
							<div className="item">
								<Poster art={video.art} />
								<Platform name={video.platform} />
								{video.platform} · {video.length}
							</div>
							<p>{video.note}</p>
							<small>
								Sample brief only. No playable file is attached. Approvals and
								publishing are disabled.
							</small>
							<button
								type="button"
								className="primary"
								onClick={() =>
									draft({
										...empty,
										title: video.title,
										platform: video.platform,
										script: reviews.includes(video) ? video.note : "",
									})
								}
							>
								Use as draft
							</button>
						</div>
					)}
					{modal === "metric" && (
						<div className="stack">
							<h1>{stats.value}</h1>
							<p>
								Last {days} days · {stats.total.toLocaleString("en-IN")}{" "}
								{metric === 2 ? "INR" : metric === 3 ? "videos" : "views"}
							</p>
							<p>
								Previous {days} days · {stats.previous.toLocaleString("en-IN")}
							</p>
							<small>Illustrative sample data. No provider sync.</small>
						</div>
					)}
					{modal === "alerts" && notices}
					{modal === "profile" && profile}
					{modal === "demo" && (
						<>
							<p>
								Charts, sales, review items and schedules are examples. No
								social accounts or payment services are connected.
							</p>
							{profile}
						</>
					)}
					{(modal === "pause" || modal === "details") && (
						<div className="stack">
							<LockKeyhole color="#c5ff41" />
							<p>
								{workspace}. Publishing is locked.{" "}
								{local
									? "Scheduled rehearsals never send content to providers."
									: "No scheduler, render worker or paid services are active."}
							</p>
							<small>Paid AI budget ₹0 · Payments disabled</small>
						</div>
					)}
				</Dialog>
			)}
		</div>
	);
}
if (!cloud) await finishAuthorization();
createRoot(document.getElementById("root") as HTMLElement).render(
	<QueryClientProvider client={queryClient}>
		<App />
	</QueryClientProvider>,
);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");
