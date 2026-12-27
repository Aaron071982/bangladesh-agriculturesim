// Copies CesiumJS static Workers/Assets/Widgets into public/cesium for CESIUM_BASE_URL.
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(import.meta.url);
const pkgJsonPath = require.resolve("cesium/package.json");
const pkg = dirname(pkgJsonPath);
const src = join(pkg, "Build", "Cesium");
const dest = join(root, "public", "cesium");

if (!existsSync(src)) {
  console.error("Cesium Build/Cesium not found. Run npm ci in apps/web.");
  process.exit(1);
}
mkdirSync(join(root, "public"), { recursive: true });
rmSync(dest, { recursive: true, force: true });
cpSync(src, dest, { recursive: true });
const { version, license } = JSON.parse(readFileSync(pkgJsonPath, "utf8"));
console.log(`Copied Cesium ${version} (${license}) static assets -> ${dest}`);
