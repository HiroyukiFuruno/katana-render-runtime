import { afterAll } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { RuntimeBundleDefinition } from "#shared/runtime_bundle";
import { RuntimeFragmentLoader } from "./runtime-fragment-loader";
import { collectStandardUnusedRawBiome, inspectStandardUnusedGate } from "./runtime-unused-check";
import { readUnusedPhysicalSource } from "./runtime-unused-contexts";
import { RuntimeUnusedOrigin, sharedSvgCaptureRoute } from "./runtime-unused-origin";
import { repositoryRoot } from "./unused-source-fixture";

const standardGateBase = path.join(
  repositoryRoot,
  "tmp/quality/runtime-unused-standard-gate-fix-r1",
);
fs.mkdirSync(standardGateBase, { recursive: true });
const standardGateSuite = fs.mkdtempSync(path.join(standardGateBase, "unit-"));
afterAll(() => fs.rmSync(standardGateSuite, { recursive: true, force: true }));
function isolatedStandardGateTools(modules: string) {
  fs.mkdirSync(path.join(modules, "@biomejs/biome/bin"), { recursive: true });
  for (const name of fs.readdirSync(path.join(repositoryRoot, "node_modules")))
    if (name !== ".bin" && name !== "@biomejs")
      fs.symlinkSync(path.join(repositoryRoot, "node_modules", name), path.join(modules, name));
  for (const name of fs.readdirSync(path.join(repositoryRoot, "node_modules/@biomejs")))
    if (name !== "biome")
      fs.symlinkSync(
        path.join(repositoryRoot, "node_modules/@biomejs", name),
        path.join(modules, "@biomejs", name),
      );
  for (const name of ["bin/biome", "package.json"])
    fs.copyFileSync(
      path.join(repositoryRoot, "node_modules/@biomejs/biome", name),
      path.join(modules, "@biomejs/biome", name),
    );
  fs.mkdirSync(path.join(modules, ".bin"));
  fs.symlinkSync("../@biomejs/biome/bin/biome", path.join(modules, ".bin/biome"));
}
export function standardGateFixture(
  consumer = "candidate();\n",
  producer = "function candidate() {\n  return 1;\n}\n",
  isolatedTools = false,
) {
  const root = fs.mkdtempSync(path.join(standardGateSuite, "project-")),
    prefix = "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime",
    names = [`${prefix}/gate_producer.js`, `${prefix}/gate_consumer.js`];
  fs.mkdirSync(path.join(root, prefix), { recursive: true });
  fs.writeFileSync(path.join(root, names[0] ?? ""), producer);
  fs.writeFileSync(path.join(root, names[1] ?? ""), consumer);
  fs.writeFileSync(
    path.join(root, "biome.json"),
    fs.readFileSync(path.join(repositoryRoot, "biome.json")),
  );
  fs.writeFileSync(
    path.join(root, "package.json"),
    JSON.stringify({ scripts: { biome: "biome check --error-on-warnings" } }),
  );
  const modules = path.join(root, "node_modules");
  if (!isolatedTools) fs.symlinkSync(path.join(repositoryRoot, "node_modules"), modules);
  else isolatedStandardGateTools(modules);
  for (const { sourcePath } of sharedSvgCaptureRoute) {
    const target = path.join(root, sourcePath);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.copyFileSync(path.join(repositoryRoot, sourcePath), target);
  }
  const raw = new Map(names.map((name) => [name, readUnusedPhysicalSource(root, name)])),
    definition = new RuntimeBundleDefinition(
      "mermaid",
      "fixture.js",
      names.map((sourcePath) => ({ sourcePath, label: sourcePath, transform: "verbatim" })),
      "",
    ),
    provenance = new RuntimeFragmentLoader(root).loadDefinitionWithProvenance(definition),
    context = {
      name: "mermaid",
      origin: new RuntimeUnusedOrigin(provenance, raw),
      stages: ["assembled"] as const,
      codeBytesEqual: true,
    };
  const directory = path.join(root, "tmp/gate"),
    collect = () => collectStandardUnusedRawBiome(root, directory);
  return {
    root,
    names,
    context,
    directory,
    collect,
    inspect: (run: ReturnType<typeof collect>) =>
      inspectStandardUnusedGate(root, path.join(root, "tmp/semantic"), run, [context]),
  };
}
