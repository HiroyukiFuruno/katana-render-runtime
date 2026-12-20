import path from "node:path";
import { parseSync } from "@swc/core";
import { macosBrowserRecipeInput } from "./graph-child-process";
import type {
  ContractPolicy,
  ExecutionGraph,
  ExternalToolBinding,
  ExternalToolResolver,
  ManagedCodeResolver,
  NativeConsumerBinding,
  UnitExecutableBinding,
} from "./graph-foundation";
import { managedReferences, referenceImporter } from "./graph-managed-references";
import { biomeBootstrapDispatchVerified } from "./graph-moon-barrier";
import { recipeRoots } from "./graph-moon-roots";
import { hostEvidenceSourceVerified } from "./graph-process-escapes";
import {
  dispatchedRecipes,
  RUNTIME_QUALITY_LEAVES,
  RUNTIME_UNUSED_LEAF_IDS,
  runtimeUnusedLeafRunRecipe,
  sourceTarget,
} from "./graph-recipe-imports";
import { justRecipes, readJustfile, shellWords } from "./graph-shell-syntax";
import { commands } from "./graph-source-code";

export function executionGraph(
  policy: ContractPolicy,
  readSource: (name: string) => string | undefined,
  scripts: Record<string, string>,
  dependencies: Set<string>,
  inventory: string[] = [],
  resolveCode?: ManagedCodeResolver,
  resolveExternalTool?: ExternalToolResolver,
): ExecutionGraph {
  const justfile = readJustfile(readSource);
  const read = (name: string) => (name === "Justfile" ? justfile : readSource(name));
  const recipes = justRecipes(justfile);
  const errors: string[] = [];
  const roots = recipeRoots(policy, read, recipes, errors);
  const unitExecutableBindings: Array<UnitExecutableBinding & { lane: "local" | "ci" }> = [];
  const externalToolBindings: Array<ExternalToolBinding & { lane: "local" | "ci" }> = [];
  const nativeConsumerBindings: Array<NativeConsumerBinding & { lane: "local" | "ci" }> = [];
  const parsedModules = new Map<string, ReturnType<typeof parseSync>>();
  const parseModule = (source: string): ReturnType<typeof parseSync> => {
    const cached = parsedModules.get(source);
    if (cached !== undefined) return cached;
    const parsed = parseSync(source, { syntax: "typescript", tsx: true });
    parsedModules.set(source, parsed);
    return parsed;
  };
  const collect = (
    roots: string[],
    lane: "local" | "ci",
  ): { code: Set<string>; recipes: Set<string> } => {
    const code = new Set<string>();
    const seen = new Set<string>();
    const sourceEdges = new Set<string>();
    const walkSource = (name: string, importer?: string, importerSource?: string): void => {
      const target = sourceTarget(name, importer, dependencies, errors, resolveCode);
      if (!target) return;
      const edge = `${target}\0${importer ?? ""}`;
      if (sourceEdges.has(edge)) return;
      sourceEdges.add(edge);
      code.add(target);
      if (!policy.codeRoots.some((root) => target.startsWith(root))) return;
      const analyzed = managedReferences(
        target,
        importer,
        importerSource,
        read,
        errors,
        (binding) => unitExecutableBindings.push({ ...binding, lane }),
        resolveExternalTool,
        (binding) => externalToolBindings.push({ ...binding, lane }),
        (binding) => nativeConsumerBindings.push({ ...binding, lane }),
        parseModule,
      );
      if (
        target === "scripts/runtime-bundles/runtime-rust-facts-host.ts" &&
        hostEvidenceSourceVerified(target, analyzed.source ?? "")
      )
        ["rust-facts-host-build", "rust-facts-host-metadata"].forEach(walkRecipe);
      analyzed.references.forEach((reference) => {
        if (reference === "!unresolved-executable")
          errors.push(`unresolved executable source: ${target}`);
        const referenceParent = referenceImporter(reference, target);
        walkSource(
          reference,
          referenceParent,
          referenceParent === target ? analyzed.source : undefined,
        );
      });
    };
    const walkSpecialRecipeDependencies = (name: string, body: string): void => {
      if (name === "biome" && biomeBootstrapDispatchVerified(recipes))
        ["rust-facts-host-prebuild", "biome-run"].forEach(walkRecipe);
      if (name === "macos-browser-contract-test") {
        const input = macosBrowserRecipeInput(justfile, body);
        if (input === undefined) errors.push("unverified macOS browser conditional recipe");
        else walkSource(`!execute:${input}`);
      }
      if (
        name === "runtime-asset-script-test" &&
        body.trim() === "bun run moon exec krr:runtime-asset-script-test"
      ) {
        [
          "runtime-asset-script-preflight-run",
          "runtime-classic-generation-evidence",
          "runtime-asset-script-other-run",
          ...RUNTIME_QUALITY_LEAVES.map(([id]) => `${id}-run`),
          ...new Set(RUNTIME_UNUSED_LEAF_IDS.map(runtimeUnusedLeafRunRecipe)),
        ].forEach(walkRecipe);
      }
    };
    const walkRecipe = (name: string): void => {
      if (seen.has(name)) return;
      seen.add(name);
      const body = recipes.get(name);
      if (body === undefined) {
        errors.push(`missing recipe: ${name}`);
        return;
      }
      walkSpecialRecipeDependencies(name, body);
      const words = shellWords(body);
      words.forEach((word, index) => {
        if (word === "just" && recipes.has(words[index + 1] ?? ""))
          walkRecipe(words[index + 1] ?? "");
      });
      dispatchedRecipes(name, body, policy, read, errors).forEach(walkRecipe);
      commands
        .commandCode(words, scripts)
        .map((file) => file.replace(/^\.\//, ""))
        .flatMap((file) => {
          if (file.includes("*")) return inventory.filter((name) => new Bun.Glob(file).match(name));
          if (file === "scripts/html")
            return inventory.filter((name) => /[_.]test\.ts$/.test(name));
          return [file];
        })
        .filter(
          (file) =>
            name.startsWith("html-") ||
            policy.codeRoots.some((root) => file.startsWith(root)) ||
            file.startsWith("tmp/") ||
            file.startsWith("../") ||
            path.isAbsolute(file),
        )
        .forEach((file) => {
          walkSource(`!execute:${file}`);
        });
    };
    roots.forEach(walkRecipe);
    return { code, recipes: seen };
  };
  const local = collect(roots.local, "local");
  const ci = collect(roots.ci, "ci");
  return {
    local: local.code,
    ci: ci.code,
    errors,
    localRecipes: local.recipes,
    ciRecipes: ci.recipes,
    unitExecutableBindings,
    externalToolBindings,
    nativeConsumerBindings,
  };
}
