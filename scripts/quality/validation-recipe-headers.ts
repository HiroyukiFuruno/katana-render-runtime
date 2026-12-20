import fs from "node:fs";
import path from "node:path";
import { justRecipes } from "../html/harness-contract-graph";
import { fixtureRecipeBodies } from "./validation-asset-recipes";
import { fixtureJustDefinitions } from "./validation-fixture-playwright";
import { write } from "./validation-fixture-writer";

export function recipes(root: string, overrides: Record<string, string> = {}): void {
  const bodies = { ...fixtureRecipeBodies(), ...overrides };
  const strictRuntimeFixture =
    fs.existsSync(path.join(root, "scripts/runtime-bundles/runtime-rust-facts-host.ts")) ||
    fs.existsSync(path.join(root, "scripts/runtime-bundles/runtime-unused-check.ts"));
  bodies["runtime-asset-script-other-run"] =
    overrides["runtime-asset-script-other-run"] ??
    overrides["runtime-asset-script-test"] ??
    bodies["runtime-asset-script-other-run"] ??
    "";
  if (strictRuntimeFixture) {
    bodies["check-standard"] =
      `${bodies["check-standard"] ?? ""}\njust rust-facts-host-prebuild\njust mathjax-owned-evidence`;
  } else {
    for (const recipe of ["runtime-asset-script-other-run", "runtime-asset-script-preflight-run"]) {
      bodies[recipe] = (bodies[recipe] ?? "")
        .split("\n")
        .filter(
          (line) =>
            !line.startsWith("bun scripts/runtime-bundles/runtime-rust-facts-host.ts verify ") &&
            line !==
              "NODE_ENV=test bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts verify",
        )
        .join("\n");
    }
  }
  bodies["runtime-asset-script-test"] = strictRuntimeFixture
    ? "bun run moon exec krr:runtime-asset-script-test"
    : "just runtime-asset-script-preflight-run\njust runtime-asset-script-other-run\njust runtime-unused-script-regression-run";
  write(
    root,
    "Justfile",
    `${fixtureJustDefinitions}\n\n${Object.entries(bodies)
      .map(
        ([name, body]) =>
          `${["native-width-hash-facts", "native-width-classic-facts", "mermaid-classic-script-facts"].includes(name) ? `${name} root=REPO_ROOT source_root=REPO_ROOT:` : ["mathjax-consumer-facts", "rust-facts-host-build", "rust-facts-host-metadata"].includes(name) ? `${name} root=REPO_ROOT:` : `${name}:`}\n${body
            .split("\n")
            .map((line) => `    ${line}`)
            .join("\n")}\n`,
      )
      .join("\n")}`,
  );
}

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
