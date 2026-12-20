import path from "node:path";
import { verifySvgEngineProvenance } from "../runtime-assets/svg-engine-provenance";
import { LOCAL_FILES as SVG_ENGINE_LOCAL_FILES } from "../runtime-assets/svg-engine-provenance-schema";
import { PRIVATE_V8_VENDOR_ROOT, SVG_ENGINE_VENDOR_ROOT } from "./owned-asset-paths";
import { add, type ContractContext, relative } from "./owned-context";
import type { OwnedValidationReport } from "./owned-report";
import { checksumAsset } from "./owned-source-safety";

export function maintainedSources(
  context: ContractContext,
  excludes: string[],
  all: string[],
  upstream: Map<string, string>,
  generated: Set<string>,
  report: OwnedValidationReport,
): string[] {
  return all.filter((file) => {
    const name = relative(context.root, file);
    if (upstream.has(file)) {
      report.verifiedAssets += 1;
      return false;
    }
    if (generated.has(file)) return false;
    if (SVG_ENGINE_LOCAL_FILES.some((path) => name === `${SVG_ENGINE_VENDOR_ROOT}/${path}`)) {
      return true;
    }
    // WHY: KRRに一時同梱したrusty_v8のRustファイルはKRRと一緒にコンパイルする。
    if (name.startsWith(PRIVATE_V8_VENDOR_ROOT) && name.endsWith(".rs")) return true;
    if (
      !name
        .split("/")
        .slice(1)
        .some((part) => excludes.includes(part))
    )
      return true;
    if (checksumAsset(context, name)) {
      report.verifiedAssets += 1;
      return false;
    }
    add(context, "unbound-excluded-source", name);
    return true;
  });
}

export function verifiedSvgEngineSources(
  context: ContractContext,
  all: string[],
): Map<string, string> {
  const prefix = `${SVG_ENGINE_VENDOR_ROOT}/`;
  if (!all.some((file) => relative(context.root, file).startsWith(prefix))) return new Map();
  try {
    const paths = verifySvgEngineProvenance(context.root);
    const absolute = paths.map((name) => path.resolve(context.root, name));
    if (absolute.some((file) => !all.includes(file))) {
      add(context, "svg-engine-provenance-source-unregistered", SVG_ENGINE_VENDOR_ROOT);
      return new Map();
    }
    const local = new Set(
      SVG_ENGINE_LOCAL_FILES.map((file) =>
        path.resolve(context.root, SVG_ENGINE_VENDOR_ROOT, file),
      ),
    );
    return new Map(
      absolute.filter((file) => !local.has(file)).map((file) => [file, "svg-engine-provenance"]),
    );
  } catch (error) {
    add(
      context,
      "svg-engine-provenance-invalid",
      SVG_ENGINE_VENDOR_ROOT,
      error instanceof Error ? error.message : String(error),
    );
    return new Map();
  }
}

const GENERATED_RUST_OUTPUT_DIRS = [
  "crates/katana-render-runtime/src/markdown/drawio_renderer/generated/",
  "crates/katana-render-runtime/src/markdown/generated/",
];

export function generatedRustCandidates(visible: Set<string>): string[] {
  return [...visible]
    .filter(
      (name) =>
        GENERATED_RUST_OUTPUT_DIRS.some((directory) => name.startsWith(directory)) &&
        name.endsWith(".rs"),
    )
    .sort();
}

export function recordGeneratedRustSet(
  context: ContractContext,
  paths: string[],
  candidates: string[],
  visible: Set<string>,
): void {
  const expected = new Set(paths);
  for (const name of paths) {
    if (!visible.has(name)) add(context, "generated-rust-output-missing", name);
    else if (!context.tracked.has(name)) add(context, "untracked-generated-rust-output", name);
  }
  for (const name of candidates)
    if (!expected.has(name)) add(context, "generated-rust-output-unexpected", name);
}
