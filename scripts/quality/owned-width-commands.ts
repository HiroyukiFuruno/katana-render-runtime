import fs from "node:fs";
import path from "node:path";
import {
  guardedFactsRecipeVerified,
  FACTS_CARGO_GUARD_SOURCE as NATIVE_WIDTH_CARGO_GUARD_SOURCE,
  sourceCode,
} from "../html/harness-contract-graph";
import {
  isPublishedMermaidInput,
  publishedMermaidInputs,
} from "../runtime-bundles/published-mermaid";
import {
  reviewedSplitRuntimeAssetTestCommands,
  runtimeAssetTestCommands,
} from "./owned-asset-commands";
import { unconditionalRecipeCommands } from "./owned-asset-pipeline";
import { runtimeUnusedRecipeBody } from "./owned-asset-recipes";
import { add, type ContractContext, relative } from "./owned-context";
import {
  NATIVE_WIDTH_HASH_INPUTS,
  NATIVE_WIDTH_HASH_RECIPE,
  NATIVE_WIDTH_HASH_SOURCE,
  NATIVE_WIDTH_HASH_TEST,
} from "./owned-input-sets";
import { sha } from "./owned-source-safety";
import { strictInputCallVerified } from "./owned-strict-selection";
import { safeFile } from "./owned-type-projects";
import { unitCommand } from "./owned-unit-commands";

export function nativeWidthHashProcessRouteVerified(context: ContractContext): boolean {
  try {
    const source = context.read(NATIVE_WIDTH_HASH_SOURCE);
    const references = sourceCode(source, {
      name: NATIVE_WIDTH_HASH_SOURCE,
      read: (name) =>
        fs.existsSync(path.join(context.root, name)) ? context.read(name) : undefined,
    });
    const verified =
      !references.includes("!unresolved-executable") &&
      strictInputCallVerified(
        context.root,
        NATIVE_WIDTH_HASH_SOURCE,
        'Bun.spawnSync(["just", "native-width-hash-facts", repositoryRoot, actualSourceRoot], { cwd: repositoryRoot, timeout: 120_000 })',
      ) &&
      strictInputCallVerified(
        context.root,
        NATIVE_WIDTH_HASH_SOURCE,
        'Bun.spawnSync(["just", "native-width-classic-facts", repositoryRoot, actualSourceRoot], { cwd: repositoryRoot, timeout: 120_000 })',
      );
    if (!verified)
      add(context, "native-width-hash-process-route-unverified", NATIVE_WIDTH_HASH_SOURCE);
    return verified;
  } catch (error) {
    add(
      context,
      "native-width-hash-process-route-unverified",
      NATIVE_WIDTH_HASH_SOURCE,
      String(error),
    );
    return false;
  }
}

export function nativeWidthHashInputDigest(context: ContractContext): string {
  const inputRecords: string[] = [];
  let owner: ReturnType<typeof publishedMermaidInputs> | undefined;
  for (const name of NATIVE_WIDTH_HASH_INPUTS) {
    if (isPublishedMermaidInput(context.root, name)) {
      owner ??= publishedMermaidInputs();
      inputRecords.push(`${name}\0${owner(name).sha256}\n`);
      continue;
    }
    if (!context.visible.has(name)) {
      add(context, "native-width-hash-input-missing", name);
      inputRecords.push(`${name}\0missing\n`);
      continue;
    }
    if (!context.tracked.has(name)) add(context, "untracked-authority", name);
    try {
      inputRecords.push(`${name}\0${sha(fs.readFileSync(safeFile(context.root, name)))}\n`);
    } catch (error) {
      add(context, "native-width-hash-input-unsafe", name, String(error));
      inputRecords.push(`${name}\0unsafe\n`);
    }
  }
  return sha(inputRecords.join(""));
}

export function nativeWidthHashRecipeVerified(context: ContractContext): boolean {
  if (!guardedFactsRecipeVerified(context.read("Justfile"), NATIVE_WIDTH_HASH_RECIPE)) return false;
  if (
    !context.visible.has(NATIVE_WIDTH_CARGO_GUARD_SOURCE) ||
    !context.tracked.has(NATIVE_WIDTH_CARGO_GUARD_SOURCE)
  )
    return false;
  try {
    const guard = safeFile(context.root, NATIVE_WIDTH_CARGO_GUARD_SOURCE);
    return (
      relative(context.root, guard) === NATIVE_WIDTH_CARGO_GUARD_SOURCE &&
      fs.lstatSync(guard).isFile()
    );
  } catch {
    return false;
  }
}

export function nativeWidthHashAuditCommands(context: ContractContext): string[] {
  return runtimeAssetTestCommands(context) ?? [];
}

export function nativeWidthHashTestCommandVerified(context: ContractContext): boolean {
  const unusedCommands = unconditionalRecipeCommands(runtimeUnusedRecipeBody(context));
  const registered = unusedCommands.reduce(
    (count, line) =>
      count + unitCommand(line).filter((word) => word === `./${NATIVE_WIDTH_HASH_TEST}`).length,
    0,
  );
  return reviewedSplitRuntimeAssetTestCommands(context) !== undefined && registered === 1;
}
