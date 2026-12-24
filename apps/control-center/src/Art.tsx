import { useId } from "react";

export function Brand() {
	return (
		<div className="brand">
			<svg viewBox="0 0 100 100" width="36" aria-hidden="true">
				<path
					d="M82 29 A36 36 0 1 0 82 71"
					stroke="currentColor"
					strokeWidth="16"
					fill="none"
				/>
				<path d="M42 29 78 50 42 71Z" fill="currentColor" />
			</svg>
			CreatorOS
		</div>
	);
}
export function Platform({ name }: { name: string }) {
	const id = useId();
	return (
		<span className="platform">
			{name !== "Instagram" && (
				<svg width="18" viewBox="0 0 24 18" role="img" aria-label="YouTube">
					<title>YouTube</title>
					<rect width="24" height="17" y=".5" rx="5" fill="#ff3945" />
					<path d="M10 5v8l7-4" fill="white" />
				</svg>
			)}
			{name !== "YouTube" && (
				<svg width="16" viewBox="0 0 24 24" role="img" aria-label="Instagram">
					<title>Instagram</title>
					<defs>
						<linearGradient id={id} x2=".8" y1="1" y2="0">
							<stop stopColor="#ffca47" />
							<stop offset=".48" stopColor="#ff396e" />
							<stop offset="1" stopColor="#a046ff" />
						</linearGradient>
					</defs>
					<rect width="24" height="24" rx="7" fill={`url(#${id})`} />
					<g stroke="#fff" strokeWidth="1.85" fill="none">
						<rect x="4.4" y="4.4" width="15.2" height="15.2" rx="4.7" />
						<circle cx="12" cy="12" r="3.65" />
					</g>
					<circle cx="17.1" cy="6.9" r="1.12" fill="white" />
				</svg>
			)}
		</span>
	);
}

const loops = Array.from({ length: 340 }, (_, i) => {
	const t = (i * Math.PI * 2) / 340,
		r = 28 + 12 * Math.cos(3 * t);
	return {
		i,
		x: 50 + r * Math.cos(2 * t + 0.3),
		y: 57 + r * Math.sin(2 * t + 0.3),
		z: Math.sin(3 * t),
	};
}).sort((a, b) => a.z - b.z);
export function Poster({ art }: { art: string }) {
	const id = useId();
	const hues: Record<string, string[]> = {
		knot: ["#351e70", "#0d071b", "#a775ff", "#e9d9ff"],
		desert: ["#ffb04c", "#9d1d2a", "#ff6232", "#fff1a6"],
		cube: ["#0d5959", "#06181d", "#34d9af", "#bbffdc"],
		wave: ["#304ded", "#100944", "#45bcff", "#b1f7ff"],
	};
	const [a, b, c, d] = hues[art];
	return (
		<svg
			className="poster"
			viewBox="0 0 100 116"
			preserveAspectRatio="xMidYMid slice"
			aria-hidden="true"
		>
			<defs>
				<radialGradient id={id}>
					<stop stopColor={a} />
					<stop offset="1" stopColor={b} />
				</radialGradient>
				<radialGradient id={`${id}m`} cx=".36" cy=".2" r=".85">
					<stop stopColor={d} />
					<stop offset=".2" stopColor={c} />
					<stop offset=".63" stopColor={a} />
					<stop offset=".82" stopColor={b} />
					<stop offset="1" stopColor={c} />
				</radialGradient>
				<linearGradient id={`${id}c`} x2=".7" y2="1">
					<stop stopColor={d} />
					<stop offset=".55" stopColor={c} />
					<stop offset="1" stopColor={a} />
				</linearGradient>
			</defs>
			<rect width="100" height="116" fill={`url(#${id})`} />
			{art === "knot" &&
				loops.map((p) => (
					<circle
						key={p.i}
						cx={p.x}
						cy={p.y}
						r={12 + p.z * 2}
						fill={`url(#${id}m)`}
					/>
				))}
			{art === "desert" && (
				<>
					<circle cx="57" cy="48" r="26" fill={d} />
					{["#fc8933", "#ec4c22", "#9e2220", "#4c1121", "#170f1b"].map(
						(fill, i) => (
							<path
								key={fill}
								fill={fill}
								transform={
									"translate(0 " +
									(i * 10 + 39) +
									")" +
									(i % 2 ? " translate(100 0) scale(-1 1)" : "")
								}
								d="M0 0 Q23 5 45 21 T100 5V90H0Z"
							/>
						),
					)}
				</>
			)}
			{art === "cube" &&
				[2, 1, 0].map((i) => (
					<g
						key={i}
						transform={`translate(50 ${34 + i * 18})`}
						stroke={d}
						strokeWidth=".6"
					>
						<path d="M-39 0 0-20 39 0 0 20Z" fill={`url(#${id}c)`} />
						<path d="M-39 0 0 20V31L-39 10Z" fill={a} />
						<path d="M0 20 39 0V10L0 31Z" fill={b} />
					</g>
				))}
			{art === "wave" &&
				Array.from({ length: 56 }, (_, i) => (
					<path
						key={i.toString()}
						d={
							"M-5 " +
							(20 + i) +
							" C30 " +
							(135 - i) +
							" 78 " +
							(-50 + i * 2) +
							" 110 " +
							(44 + i)
						}
						fill="none"
						stroke={i % 3 ? c : d}
						strokeWidth="1.2"
					/>
				))}
		</svg>
	);
}
