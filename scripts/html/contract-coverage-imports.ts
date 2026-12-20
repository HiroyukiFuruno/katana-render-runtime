import fs from "node:fs";
import path from "node:path";
import { parseSync } from "@swc/core";
import { justRecipes, readRootJustfile, shellWords } from "./harness-contract-graph";

export function canonicalBunTestSourcePaths(root: string): Set<string> {
  const paths = new Set<string>();
  const recipes = justRecipes(readRootJustfile(root));
  for (const body of recipes.values()) {
    for (const line of body.split("\n")) {
      const words = shellWords(line);
      const bun = words.indexOf("bun");
      if (bun < 0 || words[bun + 1] !== "test") continue;
      for (const word of words.slice(bun + 2)) {
        if (/^\.?\/?(?:scripts|crates)\/.*\.[cm]?[jt]sx?$/.test(word))
          paths.add(word.replace(/^\.\//, ""));
      }
    }
  }
  return paths;
}

export function finitePinnedImportClosure(
  root: string,
  roots: Iterable<string>,
  synthetic: ReadonlySet<string>,
  historical: ReadonlyMap<string, string>,
): Set<string> {
  const pending = [...roots];
  const closure = new Set<string>();
  while (pending.length > 0) {
    const name = pending.pop();
    if (!name || closure.has(name) || synthetic.has(name)) continue;
    const file = path.join(root, name);
    if (historical.has(name) && name.endsWith(".rs")) {
      closure.add(name);
      continue;
    }
    if (!fs.existsSync(file)) throw new Error(`pinned source missing: ${name}`);
    closure.add(name);
    for (const target of pinnedImportTargets(root, name, synthetic)) pending.push(target);
  }
  return closure;
}

export function pinnedImportTargets(
  root: string,
  name: string,
  synthetic: ReadonlySet<string>,
): string[] {
  if (!/\.[cm]?[jt]sx?$/.test(name)) return [];
  const loader = name.endsWith(".tsx")
    ? "tsx"
    : name.endsWith(".jsx")
      ? "jsx"
      : /\.[cm]?ts$/.test(name)
        ? "ts"
        : "js";
  const file = path.join(root, name);
  const scanner = new Bun.Transpiler({ loader });
  const source = fs.readFileSync(file, "utf8");
  return pinnedImportReferences(source, scanner).flatMap((reference) =>
    resolvePinnedImport(root, file, reference, synthetic),
  );
}

export function pinnedImportReferences(
  source: string,
  scanner: InstanceType<typeof Bun.Transpiler>,
): string[] {
  const references = new Set(scanner.scanImports(source).map((imported) => imported.path));
  const parsed = parseSync(source, { syntax: "typescript", tsx: true });
  for (const raw of parsed.body) {
    const node = raw as {
      type?: string;
      source?: { value?: unknown };
    };
    if (
      !["ImportDeclaration", "ExportNamedDeclaration", "ExportAllDeclaration"].includes(
        node.type ?? "",
      )
    )
      continue;
    if (typeof node.source?.value === "string") references.add(node.source.value);
  }
  return [...references];
}

export function resolvePinnedImport(
  root: string,
  file: string,
  reference: string,
  synthetic: ReadonlySet<string>,
): string[] {
  if (!reference.startsWith(".") && !reference.startsWith("#")) return [];
  const resolved = fs.realpathSync(Bun.resolveSync(reference, path.dirname(file)));
  if (!resolved.startsWith(`${root}${path.sep}`))
    throw new Error(`pinned import escaped repository: ${reference}`);
  const target = path.relative(root, resolved).replaceAll(path.sep, "/");
  if (!target.startsWith("scripts/") && !target.startsWith("crates/"))
    throw new Error(`pinned import outside code roots: ${target}`);
  return synthetic.has(target) ? [] : [target];
}
