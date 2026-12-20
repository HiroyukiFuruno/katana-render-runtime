import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { writeJson } from "./validation-fixture-writer";
import {
  type MoonRootFixtureConfig,
  moonRootFixtureConfig,
  moonRootFixtureTask,
} from "./validation-moon-configuration";
import { fixture } from "./validation-template-copy";

export function validationMoonInvalidation(): void {
  test.each([
    [
      "dependency",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "lint").deps = ["fmt-check"];
      },
    ],
    [
      "leaf",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "typecheck").command = ["just", "biome"];
      },
    ],
    [
      "unit task does not use guarded shared root producer",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "unit-test").command = ["just", "unit-test"];
      },
    ],
    [
      "root collection no longer follows performance collection",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "unit-test").deps = ["runtime-asset-script-test"];
      },
    ],
    [
      "coverage leaf does not invoke independent performance producer",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "coverage").command = ["just", "coverage"];
      },
    ],
    [
      "package checks must precede final root coverage without a cycle",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "runtime-package-asset-check").deps = ["unit-test"];
      },
    ],
    [
      "options",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "typecheck").options = { shell: true };
      },
    ],
    [
      "extra task",
      (config: MoonRootFixtureConfig) => {
        config.tasks["unreviewed-static"] = { command: ["just", "biome"] };
        moonRootFixtureTask(config, "static").deps = [
          "source-static",
          "dependency-leak",
          "unreviewed-static",
        ];
      },
    ],
    [
      "missing task",
      (config: MoonRootFixtureConfig) => {
        delete config.tasks.typecheck;
      },
    ],
    [
      "unsafe options",
      (config: MoonRootFixtureConfig) => {
        config.taskOptions.expectFailure = true;
      },
    ],
    [
      "invalid options",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "typecheck").options = "unsupported";
      },
    ],
    [
      "extra leaf arguments",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "typecheck").args = ["--unreviewed"];
      },
    ],
    [
      "cycle",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "fmt-check").deps = ["static"];
      },
    ],
    [
      "unknown option",
      (config: MoonRootFixtureConfig) => {
        moonRootFixtureTask(config, "typecheck").options = { unreviewed: false };
      },
    ],
  ] as const)("Moon owner rejects root-only scheduler drift: %s", (_label, mutate) => {
    const root = fixture();
    const config = moonRootFixtureConfig.parse(
      Bun.YAML.parse(fs.readFileSync(path.join(root, "moon.yml"), "utf8")),
    );
    mutate(config);
    writeJson(root, "moon.yml", config);
    const report = inspectOwnedValidationContract(root);
    expect(report.moonCacheFixture.ownerAstVerified).toBe(true);
    expect(report.moonCacheFixture.ownerVerified).toBe(false);
    expect(report.moonCacheFixture.rootDagVerified).toBe(false);
    expect(report.issues).toContainEqual(
      expect.objectContaining({ code: "moon-cache-fixture-root-dag-unverified", path: "moon.yml" }),
    );
  });
}
