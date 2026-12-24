import { Resvg } from "@resvg/resvg-js";
import { writeFileSync } from "node:fs";
const logo =
	'<path d="M82 29 A36 36 0 1 0 82 71" stroke="#c5ff41" stroke-width="16" fill="none"/><path d="M42 29 78 50 42 71Z" fill="#c5ff41"/>';
for (const size of [192, 512, "maskable"]) {
	const w = size === "maskable" ? 512 : size;
	const svg =
		'<svg xmlns="http://www.w3.org/2000/svg" width="' +
		w +
		'" height="' +
		w +
		'" viewBox="0 0 100 100"><rect width="100" height="100" rx="' +
		(size === "maskable" ? 0 : 20) +
		'" fill="#0c0c0f"/><g transform="translate(10 10) scale(.8)">' +
		logo +
		"</g></svg>";
	writeFileSync(
		"public/icon-" + size + ".png",
		new Resvg(svg).render().asPng(),
	);
}
