import { useState, useEffect } from "react";
import { Film, Download } from "lucide-react";
import type { Idea } from "./demo";

export function LocalVideo() {
	const [src, update] = useState("");
	const [info, setInfo] = useState("");
	const [name, setName] = useState("");
	useEffect(
		() => () => {
			if (src) URL.revokeObjectURL(src);
		},
		[src],
	);
	return (
		<section className="panel viewer">
			<div className="panelHead">
				<h2>
					<Film size={18} />
					Local video check
				</h2>
			</div>
			<p>
				Preview a file directly from this device. It stays in your browser until
				you close this view.
			</p>
			<label>
				Choose a video
				<input
					type="file"
					accept="video/mp4,video/webm"
					onChange={(e) => {
						const file = e.target.files?.[0];
						setName(file?.name || "");
						setInfo("");
						update(file ? URL.createObjectURL(file) : "");
					}}
				/>
			</label>
			{src && (
				<>
					<video
						controls
						playsInline
						preload="metadata"
						src={src}
						aria-label={name}
						onError={() =>
							setInfo("This file cannot be played here. Try H.264 MP4 or WebM.")
						}
						onLoadedMetadata={({ currentTarget: v }) => {
							const { videoWidth: w, videoHeight: h, duration } = v;
							const format =
								w * 16 === h * 9 ? "9∶16 vertical" : "Outside 9∶16";
							const length =
								duration >= 30 && duration <= 60
									? "Within 30–60 s target"
									: "Outside 30–60 s target";
							setInfo(
								w +
									" × " +
									h +
									" · " +
									duration.toFixed(1) +
									" s · " +
									format +
									" · " +
									length,
							);
						}}
					>
						<track kind="captions" label="Embedded captions" />
					</video>
					<p role="status">{info}</p>
					<small>
						Visual check only. No file is saved, scheduled or approved.
					</small>
				</>
			)}
		</section>
	);
}

export function ScriptTools({ idea }: { idea: Idea }) {
	const count = idea.script.trim().split(/\s+/).filter(Boolean).length;
	function download() {
		const url = URL.createObjectURL(
			new Blob([`${idea.title}\n${idea.platform}\n\n${idea.script}`], {
				type: "text/plain;charset=utf-8",
			}),
		);
		const link = document.createElement("a");
		link.href = url;
		link.download = "CreatorOS-script.txt";
		link.click();
		setTimeout(() => URL.revokeObjectURL(url), 1000);
	}
	return (
		<div className="scriptTools">
			<small>
				{count} words · ~{Math.ceil((count * 60) / 145)}s at 145 wpm
			</small>
			<button
				type="button"
				className="link"
				disabled={!count}
				onClick={download}
			>
				<Download size={14} />
				Export text
			</button>
		</div>
	);
}
