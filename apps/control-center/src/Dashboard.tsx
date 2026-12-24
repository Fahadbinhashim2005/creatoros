import {
	ArrowDownRight,
	ArrowUpRight,
	ChevronRight,
	Clapperboard,
	IndianRupee,
	CalendarClock,
	FileText,
	MonitorPause,
	ShieldCheck,
} from "lucide-react";
import {
	AreaChart,
	Area,
	CartesianGrid,
	XAxis,
	YAxis,
	Tooltip,
	ResponsiveContainer,
} from "recharts";
import { useState } from "react";
import { Platform, Poster } from "./Art";
import { type Video, channels, metrics, colors, type Workspace } from "./demo";

function Spark({ values, color }: { values: number[]; color: string }) {
	const min = Math.min(...values),
		max = Math.max(...values);
	const points = values.map((n, i) => [
		(i * 100) / (values.length - 1),
		32 - (29 * (n - min)) / (max - min || 1),
	]);
	const path = points
		.map(([x, y], i) =>
			i === 0
				? `M0 ${y}`
				: "C" +
					(points[i - 1][0] + 2) +
					" " +
					points[i - 1][1] +
					" " +
					(x - 2) +
					" " +
					y +
					" " +
					x +
					" " +
					y,
		)
		.join(" ");
	return (
		<svg viewBox="0 0 100 40" className="spark" aria-hidden="true">
			<defs>
				<linearGradient id={`s${color.slice(1)}`} x1="0" y1="0" x2="0" y2="1">
					<stop stopColor={color} stopOpacity=".27" />
					<stop offset="1" stopColor={color} stopOpacity="0" />
				</linearGradient>
			</defs>
			<path d={`${path} L100 40H0Z`} fill={`url(#s${color.slice(1)})`} />
			<path
				d={path}
				fill="none"
				stroke={color}
				strokeWidth="2"
				strokeLinecap="round"
			/>
		</svg>
	);
}
export const names = [
	"YouTube views",
	"Instagram views",
	"Product sales",
	"Videos published",
];
export function kpis(days: number) {
	const data = metrics(days);
	return (["YouTube", "Instagram", "sales", "posts"] as const).map((key, i) => {
		const series = data.map((p) => p[key]);
		const sum = (a: number[]) => a.reduce((m, n) => m + n, 0);
		const total = sum(series.slice(days)),
			previous = sum(series.slice(0, days));
		const change = (100 * (total - previous)) / previous;
		const value =
			i === 2
				? `₹${total.toLocaleString("en-IN")}`
				: total >= 1000
					? `${(total / 1000).toFixed(1)}K`
					: String(total);
		return {
			key,
			value,
			total,
			change,
			previous,
			series: series.slice(-Math.min(days, 18)),
		};
	});
}
export function Cards({
	days,
	open,
}: {
	days: number;
	open: (i: number) => void;
}) {
	return (
		<div className="cards">
			{kpis(days).map(({ key, value, change, series }, i) => (
				<button
					type="button"
					className="panel kpi"
					key={key}
					onClick={() => open(i)}
				>
					<span className="metric">
						{i < 2 ? (
							<Platform name={key} />
						) : i === 2 ? (
							<IndianRupee size={17} color={colors[i]} />
						) : (
							<Clapperboard size={16} color={colors[i]} />
						)}
						{names[i]}
					</span>
					<strong>{value}</strong>
					<Spark values={series} color={colors[i]} />
					<span className="compare">
						<b className={change < 0 ? "down" : ""}>
							{change < 0 ? (
								<ArrowDownRight size={14} />
							) : (
								<ArrowUpRight size={14} />
							)}
							{Math.abs(change).toFixed(1)}%
						</b>{" "}
						vs prior {days} days
					</span>
				</button>
			))}
		</div>
	);
}

export function Chart({ days }: { days: number }) {
	const [hidden, hide] = useState("");
	return (
		<section className="panel chart">
			<div className="panelHead">
				<h2>Views over time</h2>
				<div className="legend">
					{channels.map((ch, i) => (
						<button
							type="button"
							key={ch}
							aria-pressed={hidden !== ch}
							onClick={() => hide(hidden === ch ? "" : ch)}
						>
							<i style={{ background: colors[i] }} />
							{ch}
						</button>
					))}
				</div>
			</div>
			<div className="graph">
				<ResponsiveContainer
					width="100%"
					height="100%"
					minWidth={1}
					initialDimension={{ width: 500, height: 240 }}
				>
					<AreaChart
						data={metrics(days).slice(days)}
						margin={{ top: 8, right: 20, left: 0, bottom: 1 }}
					>
						<defs>
							{channels.map((ch, i) => (
								<linearGradient id={ch} key={ch} x1="0" y1="0" x2="0" y2="1">
									<stop offset="0" stopColor={colors[i]} stopOpacity=".2" />
									<stop offset="1" stopColor={colors[i]} stopOpacity="0" />
								</linearGradient>
							))}
						</defs>
						<CartesianGrid
							vertical={false}
							stroke="#2e2e35"
							strokeDasharray="3 5"
						/>
						<XAxis
							dataKey="date"
							interval="preserveStartEnd"
							minTickGap={32}
							tickMargin={12}
							axisLine={false}
							tickLine={false}
							height={32}
							tick={{ fontSize: 11, fill: "#96969f" }}
						/>
						<YAxis
							width={43}
							tickFormatter={(n) => (n ? `${n / 1000}k` : "0")}
							axisLine={false}
							tickLine={false}
							tickMargin={9}
							tick={{ fontSize: 11, fill: "#96969f" }}
						/>
						<Tooltip
							cursor={{ stroke: "#62626a", strokeDasharray: "4" }}
							contentStyle={{
								background: "#1e1e23",
								border: "1px solid #414148",
								borderRadius: 9,
								fontSize: 12,
							}}
						/>
						{channels.map((ch, i) => (
							<Area
								type="monotone"
								key={ch}
								dataKey={ch}
								hide={hidden === ch}
								isAnimationActive={false}
								fill={`url(#${ch})`}
								stroke={colors[i]}
								strokeWidth={2.5}
								dot={false}
							/>
						))}
					</AreaChart>
				</ResponsiveContainer>
			</div>
		</section>
	);
}

export function VideoList({
	items,
	select,
	upcoming = false,
}: {
	items: Video[];
	select: (item: Video) => void;
	upcoming?: boolean;
}) {
	return (
		<div className="videoList">
			{items.map((v) => (
				<button
					className="item"
					type="button"
					key={v.title}
					onClick={() => select(v)}
				>
					<Poster art={v.art} />
					<span className="itemInfo">
						<strong>{v.title}</strong>
						<span>
							<Platform name={v.platform} />
							{v.platform === "Both" ? "Both channels" : v.platform}
							<small>•</small>
							{v.length}
						</span>
					</span>
					{upcoming && <span className="when">{v.note}</span>}
					<ChevronRight size={17} />
				</button>
			))}
		</div>
	);
}

export function Activity({
	data,
	open,
}: {
	data: Workspace;
	open: () => void;
}) {
	return (
		<section className="panel">
			<div className="panelHead">
				<h2>Studio activity</h2>
				<button type="button" className="link" onClick={open}>
					System <ChevronRight size={14} />
				</button>
			</div>
			<div className="activity">
				{data.audit.slice(0, 2).map((a) => (
					<div key={a.created}>
						<FileText />
						{a.action}
						<small>
							{new Date(a.created).toLocaleTimeString([], {
								hour: "2-digit",
								minute: "2-digit",
							})}
						</small>
					</div>
				))}
				<div>
					<ShieldCheck />
					Publishing paused<small>Safety</small>
				</div>
				<div>
					<MonitorPause />
					Render worker offline<small>Local</small>
				</div>
				{!data.audit.length && (
					<div>
						<CalendarClock />
						Sample schedule loaded<small>Demo</small>
					</div>
				)}
			</div>
		</section>
	);
}
