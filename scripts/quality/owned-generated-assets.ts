import fs from "node:fs";
import { compositeActionPaths } from "../html/ci-action-sources";
import { shellWords } from "../html/harness-contract-graph";
import {
  generatedRuntimeRustAssetInputPaths,
  generatedRuntimeRustAssetPaths,
} from "../runtime-assets/runtime-package-asset-compressor";
import { add, type ContractContext } from "./owned-context";
import { generatedRustCandidates, recordGeneratedRustSet } from "./owned-maintained-sources";
import { sha } from "./owned-source-safety";
import { safeFile } from "./owned-type-projects";

function generatedRustCheckRoute(context: ContractContext): { local: boolean; ci: boolean } {
  const recipe = "runtime-package-asset-check";
  const expectedBody = [
    'bun run scripts/runtime-assets/svg-engine-provenance.ts "{{REPO_ROOT}}"',
    "bun run scripts/runtime-assets/runtime-package-asset-compressor.ts --check",
    "python3 -B scripts/release/module_packages.py assets",
  ];
  const actualBody = (context.recipes.get(recipe) ?? "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const expectedCommand = [
    "bun",
    "run",
    "scripts/runtime-assets/svg-engine-provenance.ts",
    "{{REPO_ROOT}}",
  ];
  const checkCommandPresent =
    actualBody.length === expectedBody.length &&
    actualBody.every((line, index) => line === expectedBody[index]) &&
    shellWords(actualBody[0] ?? "").join("\0") === expectedCommand.join("\0");
  if (!checkCommandPresent)
    add(context, "generated-rust-check-command-unverified", "Justfile", recipe);
  const local = checkCommandPresent && (context.localRecipes?.has(recipe) ?? false);
  const ci = checkCommandPresent && (context.ciRecipes?.has(recipe) ?? false);
  if (!local) add(context, "generated-rust-check-unregistered", recipe, "local");
  if (!ci) add(context, "generated-rust-check-unregistered", recipe, "CI");
  return { local, ci };
}

function generatedRustFingerprint(
  context: ContractContext,
  existing: string[],
): { digest: string[]; inputCount: number; inputDigest: string } {
  const inputRecords = generatedRuntimeRustAssetInputPaths(context.root).map((name) => {
    if (!context.visible.has(name)) add(context, "generated-rust-input-missing", name);
    else if (!context.tracked.has(name)) add(context, "untracked-generated-rust-input", name);
    try {
      return `${name}\0${sha(fs.readFileSync(safeFile(context.root, name)))}\n`;
    } catch (error) {
      add(
        context,
        "unsafe-or-missing-source",
        name,
        error instanceof Error ? error.message : String(error),
      );
      return `${name}\0unsafe\n`;
    }
  });
  const inputDigest = sha(inputRecords.join(""));
  const actionPaths = compositeActionPaths(
    Bun.YAML.parse(context.read(context.policy.ciWorkflow)),
    context.read,
  );
  const digest = [
    "scripts/runtime-assets/runtime-package-asset-compressor.ts",
    "scripts/runtime-assets/runtime-asset-common.ts",
    "scripts/runtime-assets/runtime-asset-catalog-reader.ts",
    "scripts/runtime-assets/runtime-asset-paths.ts",
    "scripts/runtime-assets/runtime-asset-checksum.ts",
    "scripts/html/harness-contract-policy.json",
    "Justfile",
    context.policy.ciWorkflow,
    ...actionPaths,
    context.policy.localBridge.source,
    ...(context.policy.moon ? [context.policy.moon.config, context.policy.moon.workspace] : []),
  ].map((name) => {
    safeFile(context.root, name);
    return `${name}\0${sha(context.read(name))}\n`;
  });
  for (const name of existing) {
    try {
      digest.push(`${name}\0${sha(fs.readFileSync(safeFile(context.root, name)))}\n`);
    } catch (error) {
      add(
        context,
        "unsafe-or-missing-source",
        name,
        error instanceof Error ? error.message : String(error),
      );
    }
  }
  digest.push(`generated-rust-inputs\0${inputDigest}\n`);
  return { digest, inputCount: inputRecords.length, inputDigest };
}

export function generatedRustContract(
  context: ContractContext,
  visible: Set<string>,
): {
  paths: string[];
  existing: string[];
  local: boolean;
  ci: boolean;
  digest: string[];
  inputCount: number;
  inputDigest: string;
} {
  const paths = generatedRuntimeRustAssetPaths(context.root);
  const candidates = generatedRustCandidates(visible);
  recordGeneratedRustSet(context, paths, candidates, visible);
  const route = generatedRustCheckRoute(context);
  const existing = paths.filter((name) => visible.has(name));
  const fingerprint = generatedRustFingerprint(context, existing);
  return { paths, existing, ...route, ...fingerprint };
}
