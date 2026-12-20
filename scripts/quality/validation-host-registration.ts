import { beforeAll, describe, expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { RUNTIME_QUALITY_LEAVES } from "../html/harness-contract-graph";
import { inspectMathJaxUnusedAuditRoute } from "./owned-validation-contract";
import { REPOSITORY_GRAPH_TEST_TIMEOUT_MS } from "./validation-fixture-state";
import { track } from "./validation-git-track";
import { hostEvidenceRecipeMutations } from "./validation-host-mutators";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import {
  strictUnusedAuditInputPaths,
  strictUnusedRegistrationFixture,
} from "./validation-strict-fixture";
import { mathJaxUnusedTestPath } from "./validation-width-paths";

export function validationHostRegistration(): void {
  describe("host evidence registration mutations", () => {
    beforeAll(() => {
      const root = strictUnusedRegistrationFixture();
      expect(inspectMathJaxUnusedAuditRoute(root).binding.standardCommandVerified).toBe(true);
    }, REPOSITORY_GRAPH_TEST_TIMEOUT_MS);

    test.each(hostEvidenceRecipeMutations)(
      "host evidence registration rejects %s",
      (_label, before, after, recipeName) => {
        const root = strictUnusedRegistrationFixture();
        const body = actualRecipeBody(recipeName);
        expect(body).toContain(before);
        recipes(root, {
          [recipeName]: body.replace(before, after),
        });
        track(root);
        const report = inspectMathJaxUnusedAuditRoute(root);
        expect(report.binding.standardCommandVerified).toBe(false);
        expect(report.issues.map((issue) => issue.code)).toContain(
          "mathjax-host-evidence-registration-unverified",
        );
      },
    );
  });

  test.each(
    RUNTIME_QUALITY_LEAVES.flatMap(([id, testPath]) =>
      ["missing leaf", "bare path", "missing verification", "duplicate verification"].map(
        (mutation) => [id, testPath, mutation] as const,
      ),
    ),
  )("quality cache leaf registration rejects %s / %s / %s", (id, testPath, mutation) => {
    const root = strictUnusedRegistrationFixture();
    const verify = `just runtime-unused-script-verify-run ${id}`;
    const aggregate = actualRecipeBody("runtime-asset-script-aggregate-run");
    const leaf = `${id}-run`;
    const changes: Record<string, string> = {};
    if (mutation === "missing leaf") changes[leaf] = "";
    else if (mutation === "bare path")
      changes[leaf] = `bun test --path-ignore-patterns 'tmp/**' ${testPath}`;
    else if (mutation === "missing verification")
      changes["runtime-asset-script-aggregate-run"] = aggregate.replace(`${verify}\n`, "");
    else changes["runtime-asset-script-aggregate-run"] = `${verify}\n${aggregate}`;
    recipes(root, changes);
    track(root);
    const report = inspectMathJaxUnusedAuditRoute(root);
    expect(report.binding.standardCommandVerified).toBe(false);
    expect(report.issues.map((issue) => issue.code)).toContain(
      "mathjax-host-evidence-registration-unverified",
    );
  });

  test.each([
    ["fabricated report", "const report = evidence.report;", "const report = { messages: [] };"],
    [
      "stale replay",
      "evidence = readMathJaxAuditEvidence(root);",
      "evidence = JSON.parse(fs.readFileSync('tmp/stale-evidence.json', 'utf8'));",
    ],
  ])("MathJax evidence consumer rejects %s substitution", (_label, before, after) => {
    const root = strictUnusedRegistrationFixture();
    expect(inspectMathJaxUnusedAuditRoute(root).binding.standardCommandVerified).toBe(true);
    const file = path.join(root, mathJaxUnusedTestPath);
    const source = fs.readFileSync(file, "utf8");
    expect(source).toContain(before);
    fs.writeFileSync(file, source.replace(before, after));
    track(root);
    const report = inspectMathJaxUnusedAuditRoute(root);
    expect(report.binding.standardCommandVerified).toBe(false);
    expect(report.binding.hostEvidenceExecutionVerified).toBe(false);
  });

  test("official strict registration binds the exact expanded owned inventory and same selected asset command", () => {
    const root = strictUnusedRegistrationFixture(),
      report = inspectMathJaxUnusedAuditRoute(root);
    expect(report.binding.inputPaths).toEqual(strictUnusedAuditInputPaths);
    expect(new Set(report.binding.inputPaths).size).toBe(report.binding.inputPaths.length);
    expect(report.binding).toMatchObject({
      inputSelectionVerified: true,
      commandVerified: false,
      localCheckRegistered: false,
      ciCheckRegistered: false,
      standardCommandVerified: true,
      standardLocalCheckRegistered: true,
      standardCiCheckRegistered: true,
    });
    expect(report.issues.filter((issue) => issue.code.startsWith("mathjax-unused-"))).toEqual([]);
  });

  test("mandatory runtime unused registration rejects omitted standard gate", () => {
    const root = strictUnusedRegistrationFixture();
    const baseline = inspectMathJaxUnusedAuditRoute(root);
    expect(baseline.binding.standardLocalCheckRegistered).toBe(true);
    const body = actualRecipeBody("runtime-asset-script-aggregate-run");
    expect(body).toContain("bun scripts/runtime-bundles/runtime-unused-check.ts --gate");
    recipes(root, {
      "runtime-asset-script-aggregate-run": body.replace(
        "bun scripts/runtime-bundles/runtime-unused-check.ts --gate",
        "bun scripts/runtime-bundles/runtime-unused-check.ts",
      ),
    });
    track(root);
    const report = inspectMathJaxUnusedAuditRoute(root);
    expect(report.binding.standardCommandVerified).toBe(false);
    expect(report.binding.standardLocalCheckRegistered).toBe(false);
    expect(report.binding.standardCiCheckRegistered).toBe(false);
    expect(report.issues.map((issue) => issue.code)).toContain(
      "mathjax-unused-standard-command-unverified",
    );
  });
}
