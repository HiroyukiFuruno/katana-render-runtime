import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { readSource as readPhysicalSource } from "./mathjax-source-files";
import { preSplitRust } from "./pre-split-rust";
import { physicalUnusedSource, type RawUnusedSource } from "./runtime-unused-origin";
import { Lines } from "./runtime-unused-source-map";

const MATHJAX_RUST_FACTS_SCHEMA = "kdr-linter/mathjax-static-facts/v1" as const;
const MATHJAX_RUST_FACT_IDS = [
  "backend-render-entrypoint",
  "backend-runtime-path",
  "default-materialize",
  "default-materializer",
  "explicit-override",
  "global-invocation",
  "include-str-generated",
  "read-render-route",
  "runtime-path-resolver",
  "script-order",
  "v8-compile-order",
  "v8-script-origin-helper",
  "v8-script-private-module",
] as const;
const MATHJAX_RUST_FACT_PATHS: Record<(typeof MATHJAX_RUST_FACT_IDS)[number], string> = {
  "backend-render-entrypoint": "crates/katana-render-runtime/src/renderer/backends/mathjax.rs",
  "backend-runtime-path": "crates/katana-render-runtime/src/renderer/backends/mathjax.rs",
  "default-materialize": "crates/katana-render-runtime/src/markdown/mathjax_renderer/mod.rs",
  "default-materializer": "crates/katana-render-runtime/src/markdown/mathjax_renderer/mod.rs",
  "explicit-override": "crates/katana-render-runtime/src/markdown/mathjax_renderer/mod.rs",
  "global-invocation":
    "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime_scripts.rs",
  "include-str-generated":
    "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime_scripts.rs",
  "read-render-route": "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime.rs",
  "runtime-path-resolver": "crates/katana-render-runtime/src/renderer/runtime_path.rs",
  "script-order":
    "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime_scripts.rs",
  "v8-compile-order": "crates/katana-render-runtime/src/markdown/diagram_js_runtime.rs",
  "v8-script-origin-helper": "crates/katana-render-runtime/src/v8_script.rs",
  "v8-script-private-module": "crates/katana-render-runtime/src/lib.rs",
};
export const MATHJAX_RUST_INPUT_PATHS = [
  "Cargo.lock",
  "Cargo.toml",
  "crates/katana-render-runtime/src/lib.rs",
  "crates/katana-render-runtime/src/markdown/diagram_js_runtime.rs",
  "crates/katana-render-runtime/src/markdown/diagram_runtime/generated/mathjax-runtime.min.js",
  "crates/katana-render-runtime/src/markdown/diagram_runtime/source/mathjax/runtime_definition.ts",
  "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime.rs",
  "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime/render_mathjax.js",
  "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime_scripts.rs",
  "crates/katana-render-runtime/src/markdown/mathjax_renderer/mod.rs",
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/render.rs",
  "crates/katana-render-runtime/src/markdown/runtime_assets.rs",
  "crates/katana-render-runtime/src/markdown/runtime_resource_loader.rs",
  "crates/katana-render-runtime/src/renderer/backends/mathjax.rs",
  "crates/katana-render-runtime/src/renderer/backends/mermaid.rs",
  "crates/katana-render-runtime/src/renderer/runtime_path.rs",
  "crates/katana-render-runtime/src/resource_bytes.rs",
  "crates/katana-render-runtime/src/v8_script.rs",
  "crates/kdr-linter/Cargo.toml",
  "scripts/runtime-bundles/runtime-bundle-definitions.ts",
] as const;

// 分離前の構文回帰にだけ使用する。明示された別ルートの変異は実ファイルで検証する。
function readSource(root: string, name: string): RawUnusedSource {
  if (root === fs.realpathSync(path.resolve(import.meta.dir, "../..")) && name.endsWith(".rs"))
    return physicalUnusedSource(Buffer.from(preSplitRust(name)));
  return readPhysicalSource(root, name);
}

const rustFactRangeSchema = z.strictObject({
  columnEnd: z.number().int().positive(),
  columnStart: z.number().int().positive(),
  lineEnd: z.number().int().positive(),
  lineStart: z.number().int().positive(),
});
const mathJaxRustFactsSchema = z.strictObject({
  facts: z.array(
    z.strictObject({
      id: z.string().min(1),
      path: z.string().min(1),
      range: rustFactRangeSchema,
    }),
  ),
  generatedGlobalVerified: z.literal(false),
  inputSha256: z.record(z.string().min(1), z.string().regex(/^[a-f0-9]{64}$/)),
  overrideContentVerified: z.literal(false),
  parser: z.strictObject({
    crate: z.literal("syn"),
    features: z.tuple([z.literal("full"), z.literal("visit")]),
    resolvedVersion: z.literal("3.0.10"),
    spanLocations: z.literal(true),
  }),
  schema: z.literal(MATHJAX_RUST_FACTS_SCHEMA),
  status: z.literal("verified"),
});
export type MathJaxRustStaticFacts = z.infer<typeof mathJaxRustFactsSchema>;

export function validateMathJaxRustFacts(root: string, value: unknown): MathJaxRustStaticFacts {
  const facts = mathJaxRustFactsSchema.parse(value);
  const actualPaths = Object.keys(facts.inputSha256).sort();
  const expectedPaths = [...MATHJAX_RUST_INPUT_PATHS].sort();
  if (JSON.stringify(actualPaths) !== JSON.stringify(expectedPaths))
    throw new Error("MathJax Rust facts input inventory drift");
  for (const name of MATHJAX_RUST_INPUT_PATHS)
    if (readSource(root, name).sha256 !== facts.inputSha256[name])
      throw new Error(`MathJax Rust facts input hash drift: ${name}`);
  const ids = facts.facts.map((fact) => fact.id).sort();
  if (JSON.stringify(ids) !== JSON.stringify([...MATHJAX_RUST_FACT_IDS].sort()))
    throw new Error("MathJax Rust facts ID inventory drift");
  if (new Set(ids).size !== ids.length) throw new Error("duplicate MathJax Rust fact ID");
  for (const fact of facts.facts)
    if (MATHJAX_RUST_FACT_PATHS[fact.id as (typeof MATHJAX_RUST_FACT_IDS)[number]] !== fact.path)
      throw new Error(`MathJax Rust fact path drift: ${fact.id}`);
  for (const fact of facts.facts) validateMathJaxRustFactRange(root, fact);
  return facts;
}

function validateMathJaxRustFactRange(
  root: string,
  fact: MathJaxRustStaticFacts["facts"][number],
): void {
  const source = readSource(root, fact.path);
  const lines = new Lines(source.code);
  const start = lines.offset(fact.range.lineStart, fact.range.columnStart - 1);
  const end = lines.offset(fact.range.lineEnd, fact.range.columnEnd - 1);
  if (end <= start) throw new Error(`MathJax Rust fact range is reversed or empty: ${fact.id}`);
  if (source.code.slice(start, end).trim().length === 0)
    throw new Error(`MathJax Rust fact range has no source text: ${fact.id}`);
}

export function parseMathJaxRustFactsOutput(root: string, stdout: string): MathJaxRustStaticFacts {
  if (!stdout.trim()) throw new Error("MathJax Rust facts command returned no JSON");
  try {
    return validateMathJaxRustFacts(root, JSON.parse(stdout));
  } catch (error) {
    throw new Error(`MathJax Rust facts output is invalid: ${String(error)}`);
  }
}

export function inspectMathJaxRustFacts(root: string): MathJaxRustStaticFacts {
  const repositoryRoot = fs.realpathSync(root);
  const child = Bun.spawnSync(["just", "mathjax-consumer-facts", repositoryRoot], {
    cwd: repositoryRoot,
    timeout: 120_000,
  });
  const stdout = Buffer.from(child.stdout).toString("utf8").trim();
  const stderr = Buffer.from(child.stderr).toString("utf8");
  if (child.exitCode !== 0)
    throw new Error(`MathJax Rust facts command failed (${child.exitCode}): ${stderr}`);
  return parseMathJaxRustFactsOutput(repositoryRoot, stdout);
}

export {
  bindMathJaxOwnedDiagnostics,
  MATHJAX_OWNED_DIAGNOSTIC_NAME,
  type MathJaxDiagnosticsResult,
  type MathJaxDiagnosticsRunner,
  type MathJaxOwnedRawBinding,
  type MathJaxOwnedRawReport,
} from "./mathjax-diagnostic-contract";
export { createMathJaxModuleInspector, inspectMathJaxModule } from "./mathjax-module-inspection";
export {
  MATHJAX_GLOBAL,
  MATHJAX_MODULE_ENTRY,
  MATHJAX_SOURCE_PATH,
  MATHJAX_STATIC_IMPORTS,
  type MathJaxGlobalBinding,
  type MathJaxModuleInspectionInput,
  type MathJaxModuleInspector,
  type MathJaxModuleOrigin,
  type MathJaxModuleSource,
} from "./mathjax-module-schema";
export {
  auditMathJaxOwnedSource,
  readMathJaxOwnedAuditEvidence,
} from "./mathjax-owned-diagnostics";
