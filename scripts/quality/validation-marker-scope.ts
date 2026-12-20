import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import type { z } from "zod";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import {
  markerRegistrationNegativeCases,
  mutateMarkerRegistration,
} from "./validation-marker-registration";
import { moonRootFixtureConfig, moonRootFixtureTask } from "./validation-moon-configuration";
import { actualRecipeBody } from "./validation-recipe-headers";
import {
  expectRuntimeAssetRegistrationRejected,
  installMoonGraphPolicy,
  strictUnusedRegistrationFixture,
} from "./validation-strict-fixture";

export function validationMarkerScope(): void {
  test.each(markerRegistrationNegativeCases)(
    "runtime asset registration rejects %s marker test mutation: %s",
    (_kind, mutation, target, previous, next) => {
      const recipe = actualRecipeBody("runtime-asset-script-other-run");
      const mutated = mutateMarkerRegistration(recipe, target, previous, next, mutation);
      expect(mutated).not.toBe(recipe);
      expectRuntimeAssetRegistrationRejected(mutated);
    },
  );

  test.each([
    ["runtime-asset-script-preflight", "mathjax-owned-evidence"],
    ["runtime-classic-generation-evidence", "runtime-asset-script-preflight"],
    ["runtime-asset-script-other", "runtime-classic-generation-evidence"],
    ["runtime-unused-fragment-loader-producer", "runtime-classic-generation-evidence"],
    ["runtime-unused-bundle-definitions-producer", "runtime-unused-fragment-loader-producer"],
    ["runtime-unused-check-producer", "runtime-unused-bundle-definitions-producer"],
    ["runtime-unused-tool-fingerprint-producer", "runtime-unused-check-producer"],
    ["runtime-unused-mathjax-producer", "runtime-unused-tool-fingerprint-producer"],
    ["runtime-unused-native-width-producer", "runtime-unused-mathjax-producer"],
    ["runtime-unused-rust-classic-producer", "runtime-unused-native-width-producer"],
    ["runtime-unused-script-regression", "runtime-quality-owned-source-inventory-producer"],
    ["runtime-unused-script-regression", "runtime-quality-owned-validation-contract-producer"],
  ] as const)(
    "Moon runtime asset leaf %s requires its shared predecessor",
    (taskName, dependency) => {
      const root = strictUnusedRegistrationFixture();
      installMoonGraphPolicy(root);
      const config = moonRootFixtureConfig.parse(
        Bun.YAML.parse(fs.readFileSync(path.join(root, "moon.yml"), "utf8")),
      );
      const task = moonRootFixtureTask(config, taskName);
      task.deps = (task.deps ?? []).filter((name) => name !== dependency);
      writeJson(root, "moon.yml", config);
      const issue = inspectOwnedValidationContract(root).issues.find(
        (entry) => entry.code === "execution-graph-contract",
      );
      expect(issue).toBeDefined();
    },
  );

  test.each([
    [
      "producer command bypass",
      (task: z.infer<typeof moonRootFixtureConfig>["tasks"][string]) => {
        task.command = [
          "just",
          "runtime-unused-script-verify-run",
          "runtime-unused-fragment-loader",
        ];
      },
      "runtime unused producer command differs: runtime-unused-fragment-loader",
    ],
    [
      "verify leaf using producer command",
      (task: z.infer<typeof moonRootFixtureConfig>["tasks"][string]) => {
        task.command = [
          "just",
          "runtime-unused-script-producer-run",
          "runtime-unused-tool-fingerprint",
        ];
      },
      "runtime unused producer command differs: runtime-unused-tool-fingerprint",
    ],
    [
      "producer shared predecessor bypass",
      (task: z.infer<typeof moonRootFixtureConfig>["tasks"][string]) => {
        task.deps = [];
      },
      "runtime unused producer dependency differs: runtime-unused-fragment-loader",
    ],
    [
      "producer extra output",
      (task: z.infer<typeof moonRootFixtureConfig>["tasks"][string]) => {
        task.outputs = [
          "tmp/quality/runtime-script-results/runtime-unused-fragment-loader.json",
          "tmp/quality/runtime-script-results/runtime-unused-fragment-loader-current-group-001.xml",
          "tmp/quality/runtime-script-results/extra.xml",
        ];
      },
      "moon contract invalid: runtime unused producer outputs differ",
    ],
    [
      "producer cache mode",
      (task: z.infer<typeof moonRootFixtureConfig>["tasks"][string]) => {
        task.options = { cache: true };
      },
      "moon contract invalid: runtime unused producer cache differs",
    ],
    [
      "producer unknown setting",
      (task: z.infer<typeof moonRootFixtureConfig>["tasks"][string]) => {
        (task as unknown as Record<string, unknown>).env = { PROFILE: "unexpected" };
      },
      "moon contract invalid: runtime bundle cache task contains an unknown setting",
    ],
    [
      "producer fingerprint",
      (task: z.infer<typeof moonRootFixtureConfig>["tasks"][string]) => {
        task.checks = [
          {
            check: "fingerprint",
            script: "just runtime-unused-script-cache-key runtime-unused-check",
            hash: "stdout",
          },
        ];
      },
      "runtime unused producer fingerprint differs: runtime-unused-fragment-loader",
    ],
  ] as const)("Moon cached producer rejects %s", (_label, mutate, _expected) => {
    const root = strictUnusedRegistrationFixture();
    installMoonGraphPolicy(root);
    const config = moonRootFixtureConfig.parse(
      Bun.YAML.parse(fs.readFileSync(path.join(root, "moon.yml"), "utf8")),
    );
    mutate(moonRootFixtureTask(config, "runtime-unused-fragment-loader-producer"));
    writeJson(root, "moon.yml", config);
    track(root);
    expect(inspectOwnedValidationContract(root).issues).toContainEqual(
      expect.objectContaining({ code: "execution-graph-contract" }),
    );
  });
}
