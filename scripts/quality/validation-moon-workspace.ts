import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { readRootJustfile } from "../html/harness-contract-graph";
import {
  inspectOwnedValidationContract,
  inspectParserBodyOnloadRoute,
} from "./owned-validation-contract";
import { updateFixtureTypecheck, write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import { parserFixture } from "./validation-template-copy";

export function validationMoonWorkspace(): void {
  test("the scoped parser route rejects a missing required profile registration", () => {
    const root = parserFixture();
    const profile = "scripts/quality/tsconfig-owned-native-html-parser.json";
    updateFixtureTypecheck(root, (script) => script.replace(` && tsc -p ${profile} --noEmit`, ""));
    track(root);

    const report = inspectParserBodyOnloadRoute(root);
    expect(report.binding.canonicalTypeScope).toBe(false);
    expect(report.issues).toContainEqual(
      expect.objectContaining({
        code: "parser-body-onload-type-scope-unverified",
        path: report.binding.canonical,
      }),
    );
  });

  test("parser output binding fingerprints exact bytes and keeps byte verification explicit", () => {
    const root = parserFixture();
    const before = inspectOwnedValidationContract(root);
    expect(before.issues.filter((issue) => issue.code.startsWith("parser-body-onload-"))).toEqual(
      [],
    );
    expect(before.parserBodyOnload.producerVerified).toBe(true);
    expect(before.parserBodyOnload.byteVerification).toBe("not-executed");
    write(root, before.parserBodyOnload.path, "const parserBodyOnload = false;\n");
    track(root);
    const after = inspectOwnedValidationContract(root);
    expect(after.parserBodyOnload.outputSha256).not.toBe(before.parserBodyOnload.outputSha256);
    expect(after.parserBodyOnload.inputDigest).not.toBe(before.parserBodyOnload.inputDigest);
    expect(after.sourceDigest).not.toBe(before.sourceDigest);
    expect(after.parserBodyOnload.byteVerification).toBe("not-executed");
  });

  test.each([
    ["write command", "bun scripts/runtime-bundles/parser-body-onload-generation.ts --write"],
    ["commented command", "# bun scripts/runtime-bundles/parser-body-onload-generation.ts --check"],
    [
      "shebang conditional command",
      "#!/bin/sh\nif false; then\nbun scripts/runtime-bundles/parser-body-onload-generation.ts --check;\nfi",
    ],
    [
      "extra successful no-op command",
      "bun -e 'process.exit(0)'\nbun scripts/runtime-bundles/parser-body-onload-generation.ts --check",
    ],
  ])("parser output binding rejects a check route changed to a %s", (_label, replacement) => {
    const root = parserFixture();
    const justfile = readRootJustfile(root);
    write(
      root,
      "Justfile",
      justfile.replace(
        "bun scripts/runtime-bundles/parser-body-onload-generation.ts --check",
        replacement,
      ),
    );
    track(root);
    expect(codes(root)).toContain("parser-body-onload-check-unregistered:runtime-bundle-check");
  });

  test.each([
    [
      "exported entry initializer exits successfully before the entry",
      "if (import.meta.main) {",
      "export const earlySuccess = import.meta.main && process.exit(0);\n\nif (import.meta.main) {",
    ],
    [
      "generated output is compared with itself instead of the checked-in reference",
      "checkParserBodyOnload(generateParserBodyOnload(canonical, root), expected);",
      "checkParserBodyOnload(generateParserBodyOnload(canonical, root), generateParserBodyOnload(canonical, root) || expected);",
    ],
    [
      "top-level main guard exits before the check",
      "if (import.meta.main) {",
      "if (import.meta.main) {\n  process.exit(0);\n}\n\nif (import.meta.main) {",
    ],
    [
      "generation check function returns before its assertion",
      "export function checkParserBodyOnload(generated: string, expected: string): void {",
      "export function checkParserBodyOnload(generated: string, expected: string): void {\n  return;",
    ],
  ])("parser producer rejects early-success structure: %s", (_label, before, after) => {
    const root = parserFixture();
    const producer = "scripts/runtime-bundles/parser-body-onload-generation.ts";
    const source = fs.readFileSync(path.join(root, producer), "utf8");
    write(root, producer, source.replace(before, after));
    track(root);
    expect(codes(root)).toContain(
      "parser-body-onload-producer-unverified:crates/katana-render-runtime/src/renderer/backends/html_runtime/parser_body_onload.js",
    );
  });

  test("parser output binding rejects removal of the canonical TypeScript scope", () => {
    const root = parserFixture();
    writeJson(root, "scripts/quality/tsconfig-owned-native-html-parser.json", {
      compilerOptions: {
        strict: true,
        noImplicitAny: true,
        strictNullChecks: true,
        noUnusedLocals: true,
        noUnusedParameters: true,
        useUnknownInCatchVariables: true,
        lib: ["ES2024"],
        allowJs: true,
        checkJs: true,
      },
      files: ["../tool.ts"],
    });
    track(root);
    const report = inspectOwnedValidationContract(root);
    expect(report.issues).toContainEqual(
      expect.objectContaining({
        code: "parser-body-onload-type-scope-unverified",
        path: report.parserBodyOnload.canonical,
      }),
    );
    expect(report.issues).toContainEqual(
      expect.objectContaining({ code: "type-scope-missing", path: report.parserBodyOnload.path }),
    );
  });
}
