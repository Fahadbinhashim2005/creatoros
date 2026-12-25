import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Layers, Plus } from "lucide-react";
import { api, workspaceId } from "./demo";

type Space = { id: string; name: string };
function switchTo(id: string) {
	sessionStorage.setItem("creatoros.workspace", id);
	location.assign("/accounts");
}

export function WorkspaceSwitcher({ csrf }: { csrf: string }) {
	const [adding, setAdding] = useState(false);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const spaces = useQuery({
		queryKey: ["workspaces", csrf],
		queryFn: () => api<Space[]>("social/workspaces"),
	});
	return (
		<div className="workspacePicker">
			<Layers size={18} aria-hidden="true" />
			<select
				aria-label="Active workspace"
				value={workspaceId}
				disabled={!spaces.data || busy}
				onChange={(e) => switchTo(e.target.value)}
			>
				{spaces.data?.map((s) => (
					<option key={s.id} value={s.id}>
						{s.name}
					</option>
				))}
			</select>
			<button
				type="button"
				className="link"
				onClick={() => {
					setAdding(!adding);
					setError("");
				}}
				disabled={busy}
			>
				{adding ? (
					"Cancel"
				) : (
					<>
						<Plus size={16} />
						New workspace
					</>
				)}
			</button>
			{spaces.error && (
				<button
					className="outline"
					type="button"
					onClick={() => spaces.refetch()}
				>
					Retry workspaces
				</button>
			)}
			{adding && (
				<form
					onSubmit={async (e) => {
						e.preventDefault();
						if (busy) return;
						const name = new FormData(e.currentTarget).get("name");
						setBusy(true);
						try {
							const space = await api<Space>(
								"social/workspaces",
								{ name },
								csrf,
							);
							switchTo(space.id);
						} catch (err) {
							setError((err as Error).message);
							setBusy(false);
						}
					}}
				>
					<input
						name="name"
						aria-label="Workspace name"
						placeholder="Channel or brand name"
						required
						maxLength={80}
					/>
					<button type="submit" className="primary" disabled={busy}>
						Create workspace
					</button>
					{error && <p role="alert">{error}</p>}
				</form>
			)}
		</div>
	);
}
