import { defineConfig } from "vite";
export default defineConfig({
	build: {
		rolldownOptions: {
			onLog(level, log, handler) {
				if (
					log.code === "MODULE_LEVEL_DIRECTIVE" &&
					log.message.includes("use client")
				)
					return;
				handler(level, log);
			},
			output: {
				codeSplitting: {
					groups: [
						{
							name: "charts",
							test: /node_modules[\\/](recharts|d3-|victory-|@reduxjs|redux|react-redux)/,
						},
					],
				},
			},
		},
	},
});
