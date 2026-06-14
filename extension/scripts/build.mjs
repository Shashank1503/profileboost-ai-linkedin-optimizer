// Builds the MV3 extension with esbuild: bundles the background worker, the
// content script, and the React side panel into single files under dist/, then
// copies the manifest and side panel HTML. Pass --watch for incremental rebuilds.

import { build, context } from "esbuild";
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const outdir = resolve(root, "dist");
const watch = process.argv.includes("--watch");

rmSync(outdir, { recursive: true, force: true });
mkdirSync(outdir, { recursive: true });

const common = {
  bundle: true,
  format: "iife",
  target: "chrome114",
  logLevel: "info",
  define: { "process.env.NODE_ENV": '"production"' },
};

const builds = [
  { entryPoints: [resolve(root, "src/background.ts")], outfile: resolve(outdir, "background.js") },
  { entryPoints: [resolve(root, "src/content/index.ts")], outfile: resolve(outdir, "content.js") },
  {
    entryPoints: [resolve(root, "src/sidepanel/main.tsx")],
    outfile: resolve(outdir, "sidepanel.js"),
    loader: { ".css": "css" },
  },
];

function copyStatic() {
  cpSync(resolve(root, "manifest.json"), resolve(outdir, "manifest.json"));
  cpSync(resolve(root, "src/sidepanel/index.html"), resolve(outdir, "sidepanel.html"));
}

if (watch) {
  for (const b of builds) {
    const ctx = await context({ ...common, ...b });
    await ctx.watch();
  }
  copyStatic();
  console.log("watching for changes...");
} else {
  await Promise.all(builds.map((b) => build({ ...common, ...b })));
  copyStatic();
  console.log("build complete -> dist/");
}
