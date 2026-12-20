import { isBuiltin } from "node:module";
import path from "node:path";
import type { ContractPolicy, ManagedCodeResolver } from "./graph-foundation";
import { isCode, object } from "./graph-foundation";

export function resolvedImport(
  name: string,
  importer: string | undefined,
  resolveCode: ManagedCodeResolver,
  errors: string[],
): string | undefined {
  try {
    const target = resolveCode(name, importer);
    if (!isCode(target) || target.startsWith("../") || path.posix.isAbsolute(target))
      throw new Error("resolved source is not repository-relative managed code");
    return target;
  } catch (error) {
    errors.push(
      `code resolution failed: ${name}: ${error instanceof Error ? error.message : String(error)}`,
    );
    return undefined;
  }
}

export function dependencyOrDataImport(name: string, dependencies: Set<string>): boolean {
  const packageName = name.startsWith("@")
    ? name.split("/").slice(0, 2).join("/")
    : name.split("/")[0];
  return (
    name === "bun" ||
    isBuiltin(name) ||
    dependencies.has(packageName ?? "") ||
    /\.(json|png|svg|html)$/.test(name)
  );
}

export function sourceTarget(
  name: string,
  importer: string | undefined,
  dependencies: Set<string>,
  errors: string[],
  resolveCode?: ManagedCodeResolver,
): string | undefined {
  const childImport = name.startsWith("!child-import:");
  const childPathError = childImportPathError(name);
  if (childPathError) {
    errors.push(childPathError);
    return undefined;
  }
  if (childImport) name = name.slice("!child-import:".length);
  const marker = /^!execute(?:-local)?:/.exec(name)?.[0];
  const execution = marker !== undefined;
  if (marker) name = name.slice(marker.length);
  if (!execution && name.startsWith("#") && resolveCode)
    return resolvedImport(name, importer, resolveCode, errors);
  if (!execution && dependencyOrDataImport(name, dependencies)) return undefined;
  if (!execution && !isCode(name) && !name.startsWith(".") && !name.startsWith("!")) {
    errors.push(`unknown code dependency: ${name}`);
    return undefined;
  }
  const target = path.posix.normalize(
    importer ? path.posix.join(path.posix.dirname(importer), name) : name.replace(/^\.\//, ""),
  );
  if (target.startsWith("../") || path.posix.isAbsolute(target) || target.startsWith("!")) {
    errors.push(`unresolved/external code: ${name}`);
    return undefined;
  }
  return execution || isCode(target) ? target : `${target}.ts`;
}

export function childImportPathError(name: string): string | undefined {
  if (!name.startsWith("!child-import:")) return undefined;
  const pathName = name.slice("!child-import:".length);
  return pathName.startsWith(".") ||
    path.posix.isAbsolute(pathName) ||
    path.win32.isAbsolute(pathName)
    ? `unresolved/external code: child eval path ${pathName}`
    : undefined;
}

export function dispatchedRecipes(
  name: string,
  body: string,
  policy: ContractPolicy,
  read: (name: string) => string | undefined,
  errors: string[],
): string[] {
  const dispatch = policy.recipeDispatch[name];
  if (!dispatch) return [];
  const selector = read(dispatch.source) ?? "";
  if (!body.includes(dispatch.source)) errors.push(`missing recipe dispatcher: ${name}`);
  return dispatch.recipes.filter((selected) => {
    if (selector.includes(`"${selected}"`)) return true;
    errors.push(`missing dispatched recipe: ${selected}`);
    return false;
  });
}

export interface MoonTask {
  deps: string[];
  leaf: string | undefined;
  options: Record<string, unknown>;
  command: string[];
}

export const RUNTIME_UNUSED_REGRESSION_TESTS = [
  "scripts/runtime-bundles/runtime-fragment-loader_test.ts",
  "scripts/runtime-bundles/runtime-bundle-definitions_test.ts",
  "scripts/runtime-bundles/runtime-unused-check_test.ts",
  "scripts/runtime-bundles/runtime-bundle-tool-fingerprint_test.ts",
  "scripts/runtime-bundles/runtime-unused-mathjax_test.ts",
  "scripts/runtime-bundles/runtime-unused-native-width-hash_test.ts",
  "scripts/runtime-bundles/runtime-unused-rust-classic_test.ts",
] as const;

export const RUNTIME_UNUSED_LEAF_IDS = [
  "runtime-unused-fragment-loader",
  "runtime-unused-bundle-definitions",
  "runtime-unused-check",
  "runtime-unused-tool-fingerprint",
  "runtime-unused-mathjax",
  "runtime-unused-native-width",
  "runtime-unused-rust-classic",
] as const;

export const RUNTIME_QUALITY_LEAVES = [
  ["runtime-quality-owned-source-inventory", "scripts/quality/owned-source-inventory_test.ts"],
  [
    "runtime-quality-owned-validation-contract",
    "scripts/quality/owned-validation-contract_test.ts",
  ],
] as const;

export const RUNTIME_UNUSED_VERIFY_RUN_RECIPE = "runtime-unused-script-verify-run";

export const RUNTIME_UNUSED_PRODUCER_RUN_RECIPE = "runtime-unused-script-producer-run";

export function runtimeUnusedLeafRunRecipe(id: string): string {
  if (
    !(RUNTIME_UNUSED_LEAF_IDS as readonly string[]).includes(id) &&
    !RUNTIME_QUALITY_LEAVES.some(([quality]) => quality === id)
  )
    throw new Error(`unknown runtime unused producer profile ${id}`);
  return RUNTIME_UNUSED_VERIFY_RUN_RECIPE;
}

export const RUNTIME_UNUSED_FINAL_VERIFY_COMMAND =
  "python3 scripts/release/runtime_script_cache_cli.py ensure-all --repo {{ quote(REPO_ROOT) }}";

export interface MoonSchedulerTask {
  deps: string[];
  leaf: string | null;
  options: Record<string, unknown>;
}

export function moonDependencies(value: unknown, name: string, project: string): string[] {
  const deps = value ?? [];
  if (!Array.isArray(deps) || !deps.every((dep) => typeof dep === "string"))
    throw new Error(`non-required moon dependency ${name}`);
  const normalized = deps.map((dep: string) => dep.replace(new RegExp(`^(?:${project}|~):`), ""));
  if (normalized.some((dep) => dep.includes(":")))
    throw new Error(`external moon dependency ${name}`);
  return normalized;
}

export function yamlRecord(source: string | undefined): Record<string, unknown> {
  const value = object(Bun.YAML.parse(source ?? ""));
  if (!value) throw new Error("missing/invalid moon YAML object");
  return value;
}
