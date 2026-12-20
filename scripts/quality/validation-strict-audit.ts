import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import {
  inspectMathJaxUnusedAuditRoute,
  inspectOwnedValidationContract,
} from "./owned-validation-contract";
import { writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import {
  type MoonRootFixtureConfig,
  moonRootFixtureConfig,
  moonRootFixtureTask,
} from "./validation-moon-configuration";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import {
  installMoonGraphPolicy,
  strictUnusedAuditInputPaths,
  strictUnusedRegistrationFixture,
} from "./validation-strict-fixture";

export function validationStrictAudit(): void {
  test.each([
    [
      "missing leaf task",
      (config: MoonRootFixtureConfig) => delete config.tasks["runtime-unused-check-producer"],
    ],
    [
      "legacy producer remains",
      (config: MoonRootFixtureConfig) => {
        config.tasks["runtime-unused-script-regression-producer"] = {
          command: ["just", "runtime-unused-script-producer-run"],
        };
      },
    ],
    [
      "final verify task removed",
      (config: MoonRootFixtureConfig) => delete config.tasks["runtime-unused-script-regression"],
    ],
  ] as const)("Moon runtime unused graph rejects %s", (_label, mutate) => {
    const root = strictUnusedRegistrationFixture();
    installMoonGraphPolicy(root);
    const config = moonRootFixtureConfig.parse(
      Bun.YAML.parse(fs.readFileSync(path.join(root, "moon.yml"), "utf8")),
    );
    mutate(config);
    writeJson(root, "moon.yml", config);
    track(root);
    expect(inspectOwnedValidationContract(root).issues).toContainEqual(
      expect.objectContaining({ code: "execution-graph-contract" }),
    );
  });

  test.each([
    [
      "duplicate leaf argv",
      (root: string) => {
        const body = actualRecipeBody("runtime-unused-check-run");
        recipes(root, {
          "runtime-unused-check-run": `${body} ./scripts/runtime-bundles/runtime-unused-check_test.ts`,
        });
      },
    ],
    [
      "missing final verify recipe",
      (root: string) => recipes(root, { "runtime-unused-script-final-verify-run": "" }),
    ],
    [
      "wrong profile fingerprint",
      (root: string) => {
        const config = moonRootFixtureConfig.parse(
          Bun.YAML.parse(fs.readFileSync(path.join(root, "moon.yml"), "utf8")),
        );
        const task = moonRootFixtureTask(config, "runtime-unused-check-producer");
        task.checks = [
          {
            check: "fingerprint",
            script: "just runtime-unused-script-cache-key runtime-unused-mathjax",
            hash: "stdout",
          },
        ];
        writeJson(root, "moon.yml", config);
      },
    ],
  ] as const)("Moon runtime unused contract rejects %s", (_label, mutate) => {
    const root = strictUnusedRegistrationFixture();
    installMoonGraphPolicy(root);
    mutate(root);
    track(root);
    expect(inspectOwnedValidationContract(root).issues).toContainEqual(
      expect.objectContaining({ code: "execution-graph-contract" }),
    );
  });

  test("unused-script leaf keeps all seven regressions before the aggregate strict gate", () => {
    const root = strictUnusedRegistrationFixture();
    const body = actualRecipeBody("runtime-unused-script-regression-run");
    recipes(root, {
      "runtime-unused-script-regression-run": body.replace(
        "./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts",
        "./scripts/runtime-bundles/runtime-unused-mathjax_test.ts",
      ),
    });
    track(root);
    const report = inspectMathJaxUnusedAuditRoute(root);
    expect(report.binding.standardCommandVerified).toBe(false);
    expect(report.binding.standardLocalCheckRegistered).toBe(false);
    expect(report.binding.standardCiCheckRegistered).toBe(false);
  });

  test.each(["semantic-adapter", "semantic-node", "semantic-adapter_test", "entrypoint-owner"])(
    "shared semantic registration rejects missing %s source",
    (role) => {
      const root = strictUnusedRegistrationFixture();
      const source = `scripts/runtime-bundles/runtime-unused-${role}.ts`;
      expect(strictUnusedAuditInputPaths).toContain(source);
      fs.unlinkSync(path.join(root, source));
      track(root);
      const report = inspectMathJaxUnusedAuditRoute(root);
      expect(report.issues).toContainEqual(
        expect.objectContaining({ code: "mathjax-unused-input-missing", path: source }),
      );
    },
  );
}
