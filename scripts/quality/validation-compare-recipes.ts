import { expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { readRootJustfile } from "../html/harness-contract-graph";
import {
  inspectNativeWidthHashRoute,
  inspectOwnedValidationContract,
} from "./owned-validation-contract";
import {
  cargoCapacityGuardPath,
  fixtureCargoBuildDefinition,
  fixtureJustDefinitions,
} from "./validation-fixture-playwright";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { fixture } from "./validation-template-copy";
import { nativeWidthHashFixture } from "./validation-width-fixture";

export const managedFullCompareRecipe = "mermaid-compare-full-managed";

export const managedFullCompareCommand =
  'python3 scripts/hooks/run_locked_command.py --protect-root-producer -- bun run scripts/mermaid/managed-full-compare.ts --request "{{request}}" --request-sha256 "{{request_sha256}}"';

export function expectManagedFullCompareRouteRejected(mutate: (body: string) => string): void {
  const root = fixture();
  const current = actualRecipeBody(managedFullCompareRecipe);
  recipes(root, { [managedFullCompareRecipe]: mutate(current) });
  track(root);
  expect(inspectOwnedValidationContract(root).issues.map((issue) => issue.code)).toContain(
    "managed-full-compare-lock-unverified",
  );
}

export const nativeWidthJustMutations = [
  ["shell mode", fixtureJustDefinitions.split("\n")[0] ?? "", 'set shell := ["sh", "-c"]'],
  ["repository root", "REPO_ROOT := justfile_directory()", 'REPO_ROOT := "."'],
  [
    "RTK environment default",
    'RTK := env_var_or_default("RTK", `command -v rtk 2> /dev/null || true`)',
    'RTK := env_var_or_default("RTK", "rtk")',
  ],
  [
    "RTK proxy command changed",
    'RTK_PROXY_CMD := if RTK == "" { "" } else { RTK + " proxy " }',
    'RTK_PROXY_CMD := RTK + " proxy "',
  ],
  [
    "CARGO environment chain",
    'export CARGO := env_var_or_default("CARGO", RTK_PROXY_CMD + "cargo")',
    'export CARGO := env_var_or_default("CARGO", "cargo")',
  ],
  [
    "CARGO export removed",
    'export CARGO := env_var_or_default("CARGO", RTK_PROXY_CMD + "cargo")',
    'CARGO := env_var_or_default("CARGO", RTK_PROXY_CMD + "cargo")',
  ],
  ["guard command replaced with cargo", fixtureCargoBuildDefinition, 'CARGO_BUILD := "cargo"'],
  [
    "guard command replaced with shell",
    fixtureCargoBuildDefinition,
    'CARGO_BUILD := "sh -c echo forged"',
  ],
  [
    "guard profile changed",
    fixtureCargoBuildDefinition,
    fixtureCargoBuildDefinition.replace("debug --", "release --"),
  ],
  [
    "guard separator removed",
    fixtureCargoBuildDefinition,
    fixtureCargoBuildDefinition.replace("debug -- ", "debug "),
  ],
  ["missing CARGO_BUILD definition", fixtureCargoBuildDefinition, ""],
  [
    "duplicate CARGO_BUILD definition",
    fixtureCargoBuildDefinition,
    `${fixtureCargoBuildDefinition}\n${fixtureCargoBuildDefinition}`,
  ],
] as const;

export function validationCompareRecipes(): void {
  test("managed full compare uses the root producer lock wrapper exactly once", () => {
    expect(actualRecipeBody(managedFullCompareRecipe)).toBe(managedFullCompareCommand);
  });

  test.each([
    [
      "direct Bun invocation",
      (body: string) =>
        body.replace("python3 scripts/hooks/run_locked_command.py --protect-root-producer -- ", ""),
    ],
    [
      "a different lock mode",
      (body: string) => body.replace("--protect-root-producer", "--performance-coverage"),
    ],
  ] as const)("managed full compare rejects %s", (_name, mutate) => {
    expectManagedFullCompareRouteRejected(mutate);
  });

  test.each(nativeWidthJustMutations)(
    "scoped NativeWidth binding rejects unsafe Just configuration: %s",
    (_name, before, after) => {
      const root = nativeWidthHashFixture();
      const baseline = inspectNativeWidthHashRoute(root);
      expect(baseline.facts.factRecipeVerified).toBe(true);
      expect(baseline.facts.localCheckRegistered).toBe(true);
      expect(baseline.facts.ciCheckRegistered).toBe(true);
      expect(baseline.facts.nativeExecutionVerified).toBe(false);
      const justfile = readRootJustfile(root);
      expect(justfile).toContain(before);
      write(root, "Justfile", justfile.replace(before, after));
      track(root);
      const report = inspectNativeWidthHashRoute(root);
      expect(report.facts.factRecipeVerified).toBe(false);
      expect(report.facts.localCheckRegistered).toBe(false);
      expect(report.facts.ciCheckRegistered).toBe(false);
      expect(report.facts.nativeExecutionVerified).toBe(false);
      expect(report.issues.map((issue) => issue.code)).toContain(
        "native-width-hash-fact-recipe-unverified",
      );
    },
  );

  test.each(["missing", "untracked"] as const)(
    "scoped NativeWidth binding requires the physical tracked guard source: %s",
    (kind) => {
      const root = nativeWidthHashFixture();
      const baseline = inspectNativeWidthHashRoute(root);
      expect(baseline.facts.factRecipeVerified).toBe(true);
      if (kind === "missing") {
        fs.unlinkSync(path.join(root, cargoCapacityGuardPath));
        track(root);
      } else {
        execFileSync("git", ["rm", "--cached", "--", cargoCapacityGuardPath], { cwd: root });
      }
      const report = inspectNativeWidthHashRoute(root);
      expect(report.facts.factRecipeVerified).toBe(false);
      expect(report.facts.localCheckRegistered).toBe(false);
      expect(report.facts.ciCheckRegistered).toBe(false);
    },
  );
}
