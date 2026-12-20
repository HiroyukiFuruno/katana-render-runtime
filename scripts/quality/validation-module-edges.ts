import path from "node:path";
import { parseSync } from "@swc/core";

type Loader = (name: string) => string | undefined;

function runtimeDependencies(name: string, source: string) {
  return parseSync(source, { syntax: "typescript" }).body.flatMap((node) => {
    if (
      node.type !== "ImportDeclaration" &&
      node.type !== "ExportNamedDeclaration" &&
      node.type !== "ExportAllDeclaration"
    )
      return [];
    if (("typeOnly" in node && node.typeOnly) || !node.source?.value.startsWith(".")) return [];
    if (
      "specifiers" in node &&
      node.specifiers.length > 0 &&
      node.specifiers.every((item) => "isTypeOnly" in item && item.isTypeOnly)
    )
      return [];
    if (node.source.value.endsWith(".json")) return [];
    const base = path.posix.join(path.posix.dirname(name), node.source.value);
    return [base.endsWith(".ts") ? base : `${base}.ts`];
  });
}

export function validationCycles(entries: string[], read: Loader): string[][] {
  const active: string[] = [];
  const visited = new Set<string>();
  const cycles: string[][] = [];
  function visit(name: string): void {
    const index = active.indexOf(name);
    if (index >= 0) {
      cycles.push([...active.slice(index), name]);
      return;
    }
    if (visited.has(name)) return;
    visited.add(name);
    const source = read(name);
    if (source === undefined) return;
    active.push(name);
    for (const dependency of runtimeDependencies(name, source)) visit(dependency);
    active.pop();
  }
  for (const entry of entries) visit(entry);
  return cycles;
}
