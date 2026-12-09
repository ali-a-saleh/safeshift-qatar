// MapLibre 6 runs map work in a Web Worker loaded from a separate file, which bundlers
// can't follow. Copy it into public/ so it is served at /maplibre/maplibre-gl-worker.mjs.
// Runs before dev and build (see package.json); the copy is git-ignored.

import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const pkg = createRequire(import.meta.url).resolve("maplibre-gl/package.json");
const src = join(dirname(pkg), "dist", "maplibre-gl-worker.mjs");
const dest = join(here, "..", "public", "maplibre");
mkdirSync(dest, { recursive: true });
copyFileSync(src, join(dest, "maplibre-gl-worker.mjs"));
