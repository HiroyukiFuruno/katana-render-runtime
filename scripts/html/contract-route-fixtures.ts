import { replaceSources } from "./contract-base-fixtures";
import { moonFixture } from "./contract-moon-fixtures";
import type { HarnessSnapshot } from "./harness-contract";

export const nativeRouteProducer = `
import { verifyNativeBuildReceipt } from "./native-build-receipt";
import { spawnNativeCli } from "./native-cli-process";
function prepareRender(input: Options) {
  const build = verifyNativeBuildReceipt(input.buildReceipt, input.binary, input.runtime);
  return { build };
}
async function run(input: Options) {
  const prepared = prepareRender(input);
  const rows = await renderFixtures([], input, prepared.build);
  const afterBuild = verifyNativeBuildReceipt(input.buildReceipt, input.binary, input.runtime);
  return { rows, afterBuild };
}
async function renderFixtures(fixtures: Fixture[], input: Options, build: Receipt) {
  for (const fixture of fixtures) await renderFixture(fixture, input, build);
}
async function renderFixture(fixture: Fixture, input: Options, build: Receipt) {
  const child = await spawnNativeCli(input.binary, [], "stdout", "stderr");
  return child;
}`;

export const nativeRouteProcess = `import { spawn } from "node:child_process";
export async function spawnNativeCli(binary: string, argv: string[]) {
  const child = spawn(binary, argv.slice(1));
  return child;
}`;

export const observerRouteSource = `
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { physicalFileIdentity } from "./raster-comparison-binding";
export function collectorPath() {
  return path.join(path.dirname(fileURLToPath(import.meta.url)), "browser-process-observe.py");
}
function requireApprovedBrowserObservationRoute(observerPython: string) {
  physicalFileIdentity(observerPython);
  physicalFileIdentity(collectorPath());
}
export function observeActualBrowserIdentity(browser: Browser, request: Request) {
  requireApprovedBrowserObservationRoute(request.observerPython);
  const result = spawnSync(request.observerPython, [collectorPath(), "1", "2"]);
  return result;
}`;

export function processRouteFixture(): HarnessSnapshot {
  const snapshot = moonFixture();
  const sources = {
    "scripts/html/main.ts":
      'import "./helper"; import "../mermaid/native-render-provenance"; import "../mermaid/raster-browser-observation";',
    "scripts/mermaid/native-cli-process.ts": nativeRouteProcess,
    "scripts/mermaid/native-render-provenance.ts": nativeRouteProducer,
    "scripts/mermaid/native-build-receipt.ts": "export function verifyNativeBuildReceipt() {}",
    "scripts/mermaid/raster-browser-observation.ts": observerRouteSource,
    "scripts/mermaid/raster-comparison-binding.ts": "export function physicalFileIdentity() {}",
    "scripts/mermaid/browser-process-observe.py": "def observe() -> None: pass",
  };
  for (const name of Object.keys(sources)) snapshot.tracked.add(name);
  replaceSources(snapshot, sources);
  return snapshot;
}
