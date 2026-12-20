import fs from "node:fs";
import path from "node:path";
import { justRecipes } from "../html/harness-contract-graph";

export function actualRecipeBody(name: string, preserveSilentPrefix = false): string {
  const actualRoot = path.resolve(import.meta.dir, "../..");
  const actualRecipes = justRecipes(fs.readFileSync(path.join(actualRoot, "Justfile"), "utf8"));
  return (
    actualRecipes.get(
      name === "runtime-asset-script-test" || name === "runtime-asset-script-test-run"
        ? "runtime-asset-script-other-run"
        : name,
    ) ?? ""
  )
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => (preserveSilentPrefix ? line : line.replace(/^@/, "")))
    .join("\n");
}
