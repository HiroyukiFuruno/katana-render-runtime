import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { writeJson } from "./validation-fixture-writer";
import {
  nativeWidthBBoxTracePath,
  nativeWidthProfilePath,
  nativeWidthTraceDirectory,
  nativeWidthTraceFixture,
  nativeWidthTracePath,
} from "./validation-trace-profile";

export function validationTraceBindings(): void {
  test.each([
    nativeWidthTracePath,
    nativeWidthBBoxTracePath,
    `${nativeWidthTraceDirectory}/js_runtime_native_width_helpers.rs`,
    `${nativeWidthTraceDirectory}/js_runtime_native_width_c4_description_tests.rs`,
    `${nativeWidthTraceDirectory}/js_runtime_native_width_ishikawa_tests.rs`,
    `${nativeWidthTraceDirectory}/js_runtime_native_width_oracle_boundary_tests.rs`,
  ])("Rust test trace rejects missing reviewed input: %s", (name) => {
    const root = nativeWidthTraceFixture();
    fs.unlinkSync(path.join(root, name));
    const report = inspectOwnedValidationContract(root);
    if (name !== nativeWidthTracePath) expect(report.nativeWidthTrace.consumerVerified).toBe(false);
    expect(report.issues).toContainEqual(
      expect.objectContaining({
        code: "unsafe-or-missing-source",
        path: name,
      }),
    );
    expect(report.javascriptTypeCoverage.deferredProductPaths).not.toContain(nativeWidthTracePath);
  });

  test("actual Rust test trace cannot fall back to another JS profile", () => {
    const root = nativeWidthTraceFixture();
    const pkg = z
      .looseObject({ scripts: z.record(z.string(), z.string()) })
      .parse(JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8")));
    pkg.scripts.typecheck =
      pkg.scripts.typecheck?.replace(` && tsc --noEmit -p ${nativeWidthProfilePath}`, "") ?? "";
    writeJson(root, "package.json", pkg);
    const report = inspectOwnedValidationContract(root);
    expect(report.javascriptTypeCoverage.mandatoryPaths).toContain(nativeWidthTracePath);
    expect(report.nativeWidthTrace.typeProfileVerified).toBe(false);
    expect(report.issues).toContainEqual(
      expect.objectContaining({
        code: "native-test-trace-type-profile-unverified",
        path: nativeWidthTracePath,
      }),
    );
  });

  test.each([
    ["lib", ["ES2024", "DOM"]],
    ["types", ["node"]],
    ["checkJs", false],
    ["noUncheckedIndexedAccess", false],
    ["exactOptionalPropertyTypes", false],
  ] as const)("Rust test trace cannot weaken isolated %s", (name, value) => {
    const root = nativeWidthTraceFixture();
    const config = z
      .looseObject({ compilerOptions: z.record(z.string(), z.unknown()).optional() })
      .parse(JSON.parse(fs.readFileSync(path.join(root, nativeWidthProfilePath), "utf8")));
    config.compilerOptions = { [name]: value };
    writeJson(root, nativeWidthProfilePath, config);
    const report = inspectOwnedValidationContract(root);
    expect(report.nativeWidthTrace.typeProfileVerified).toBe(false);
    expect(report.issues).toContainEqual(
      expect.objectContaining({
        code: "native-test-trace-type-profile-unverified",
        path: nativeWidthTracePath,
      }),
    );
  });
}
