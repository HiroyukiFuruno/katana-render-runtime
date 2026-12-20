import fs from "node:fs";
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
    '@package_files="$({{CARGO}} package -p katana-render-runtime --locked --allow-dirty --list)"; \\',
    'for kind_file in "mermaid/{{MERMAID_JS_VERSION}}/mermaid.min.js"; do \\',
    'if ! printf \'%s\\n\' "$package_files" | grep -qx "vendor/$kind_file.br"; then \\',
    'echo "missing compressed runtime package asset: vendor/$kind_file.br" >&2; \\',
    "exit 1; \\",
    "fi; \\",
    'if printf \'%s\\n\' "$package_files" | grep -qx "vendor/$kind_file"; then \\',
    'echo "raw runtime asset must not be included in the crates.io package: vendor/$kind_file" >&2; \\',
    "exit 1; \\",
    "fi; \\",
    "done",
    '@runtime_package_files="$({{CARGO}} package -p katana-render-runtime --locked --allow-dirty --list)"; \\',
    'asset_package_files="$({{CARGO}} package -p katana-render-runtime-assets --locked --allow-dirty --list)"; \\',
    'if ! printf \'%s\\n\' "$runtime_package_files" | grep -qx "vendor/drawio/{{DRAWIO_JS_VERSION}}/LICENSE"; then \\',
    'echo "missing Draw.io license from runtime crate package" >&2; exit 1; \\',
    "fi; \\",
    'if ! printf \'%s\\n\' "$asset_package_files" | grep -qx "assets/drawio.min.js.br"; then \\',
    'echo "missing compressed Draw.io asset package file" >&2; exit 1; \\',
    "fi; \\",
    'if ! printf \'%s\\n\' "$asset_package_files" | grep -qx "assets/licenses/drawio/LICENSE"; then \\',
    'echo "missing Draw.io license from assets crate package" >&2; exit 1; \\',
    "fi; \\",
    "if printf '%s\\n' \"$runtime_package_files\" | grep -Eq '^vendor/drawio/{{DRAWIO_JS_VERSION}}/drawio\\.min\\.js(\\.br)?$'; then \\",
    'echo "Draw.io source and compressed asset belong to the assets package" >&2; exit 1; \\',
    "fi",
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
  const digest = [
    "scripts/runtime-assets/runtime-package-asset-compressor.ts",
    "scripts/runtime-assets/runtime-asset-common.ts",
    "scripts/html/harness-contract-policy.json",
    "Justfile",
    context.policy.ciWorkflow,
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
