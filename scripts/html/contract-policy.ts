import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { fixture, withModulePackage } from "./contract-base-fixtures";
import { moonFixture } from "./contract-moon-fixtures";
import { checkHarnessContract } from "./harness-contract";
import { repositorySnapshot } from "./harness-contract-cli";
import { executionGraph, policyContract } from "./harness-contract-graph";

export const invalidPolicyShapes: Array<[string, Record<string, unknown>]> = [
  ["dispatch array", { recipeDispatch: [] }],
  ["Python array", { python: [] }],
  ["Rust array", { rust: [] }],
  ["Moon null", { moon: null }],
  ["missing local recipes", { localRecipes: undefined }],
  ["missing bridge", { localBridge: undefined }],
  ["missing workflow", { ciWorkflow: undefined }],
  ["missing dispatch", { recipeDispatch: undefined }],
  ["missing roots", { codeRoots: undefined }],
  ["roots wrong type", { codeRoots: "scripts/" }],
  ["root member wrong type", { codeRoots: [1] }],
  ["schema mismatch", { schema: 2 }],
];
export function contractPolicy(): void {
  for (const [name, changes] of invalidPolicyShapes) {
    test(`contract policy boundary rejects ${name} before repository setup`, () => {
      const raw = { ...fixture().policy, ...changes };
      expect(policyContract.safeParse(raw).success).toBe(false);
      withModulePackage((root) => {
        fs.writeFileSync(
          path.join(root, "scripts/html/harness-contract-policy.json"),
          JSON.stringify(raw),
        );
        expect(() => repositorySnapshot(root, [])).toThrow(z.ZodError);
      });
    });
  }

  test("contract policy boundary preserves actual policy and existing fixture graphs", () => {
    const raw = JSON.parse(fs.readFileSync("scripts/html/harness-contract-policy.json", "utf8"));
    expect(policyContract.parse(raw)).toEqual(raw);
    for (const snapshot of [fixture(), moonFixture()]) {
      const parsed = policyContract.parse(snapshot.policy);
      expect(parsed).toEqual(snapshot.policy);
      const graph = executionGraph(parsed, snapshot.read, {}, new Set(), snapshot.codeFiles);
      expect(graph).toEqual(snapshot.graph);
      expect(checkHarnessContract({ ...snapshot, policy: parsed, graph })).toEqual(
        checkHarnessContract(snapshot),
      );
    }
  });

  test("contract policy boundary normalizes unknown fields with shared policy schema", () => {
    const snapshot = fixture();
    const raw = {
      ...snapshot.policy,
      unknown: true,
      localBridge: { ...snapshot.policy.localBridge, unknown: true },
      recipeDispatch: { sample: { source: "scripts/sample.py", recipes: [], unknown: true } },
    };
    const parsed = policyContract.parse(raw);
    expect(parsed).toEqual({
      ...snapshot.policy,
      recipeDispatch: { sample: { source: "scripts/sample.py", recipes: [] } },
    });
  });

  test("contract policy boundary preserves roots semantics and supported-root rejection", () => {
    const snapshot = fixture();
    const duplicate = policyContract.parse({
      ...snapshot.policy,
      codeRoots: ["scripts/", "scripts/"],
    });
    expect(executionGraph(duplicate, snapshot.read, {}, new Set())).toEqual(snapshot.graph);
    const empty = policyContract.parse({ ...snapshot.policy, codeRoots: [] });
    const graph = executionGraph(empty, snapshot.read, {}, new Set());
    expect(checkHarnessContract({ ...snapshot, policy: empty, graph })).toContain(
      "misplaced code: scripts/html/main.ts",
    );
    withModulePackage((root) => {
      fs.writeFileSync(
        path.join(root, "scripts/html/harness-contract-policy.json"),
        JSON.stringify({ ...snapshot.policy, codeRoots: ["other/"] }),
      );
      expect(() => repositorySnapshot(root, [])).toThrow("invalid contract policy");
    });
  });
}
