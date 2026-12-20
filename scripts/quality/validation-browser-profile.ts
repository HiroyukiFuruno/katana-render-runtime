import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { fixture } from "./validation-template-copy";

export const browserReferenceDirectory =
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime";

export const browserReferenceHelpers = [`${browserReferenceDirectory}/mermaid_zenuml_bridge.js`];

export const browserReferenceHost = `${browserReferenceDirectory}/browser_reference_host.d.ts`;

export const browserReferenceLeaf = "scripts/mermaid/official-renderer-browser-globals.d.ts";

export const browserReferenceProfile = "scripts/quality/tsconfig-owned-browser-reference.json";

export function browserReferenceFixture(): string {
  const root = fixture();
  const actual = path.resolve(import.meta.dir, "../..");
  for (const name of [
    ...browserReferenceHelpers,
    browserReferenceHost,
    browserReferenceLeaf,
    browserReferenceProfile,
    "scripts/quality/tsconfig-owned-native-pure-utilities.json",
    "scripts/mermaid/official-renderer-i18n.ts",
    "scripts/mermaid/official-renderer.ts",
    `${browserReferenceDirectory}/dom_text_metrics.js`,
  ])
    write(root, name, fs.readFileSync(path.join(actual, name), "utf8"));
  const pkg = z
    .looseObject({ scripts: z.record(z.string(), z.string()) })
    .parse(JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8")));
  pkg.scripts.typecheck += ` && tsc --noEmit -p ${browserReferenceProfile}`;
  writeJson(root, "package.json", pkg);
  writeJson(root, "biome.json", { files: { includes: ["scripts/**", "crates/**", "tests/**"] } });
  track(root);
  return root;
}

export function browserReferenceIssue(root: string, code: string): void {
  const report = inspectOwnedValidationContract(root);
  expect(report.issues).toContainEqual(
    expect.objectContaining({ code, path: browserReferenceProfile }),
  );
  for (const name of browserReferenceHelpers)
    expect(report.javascriptTypeCoverage.deferredProductPaths).not.toContain(name);
}
export function validationBrowserProfile(): void {
  test("browser reference adapters bind real consumers and exact isolated compiler closure", () => {
    const report = inspectOwnedValidationContract(browserReferenceFixture());
    expect(report.browserReferenceHelpers).toMatchObject({
      consumerVerified: true,
      typeProfileVerified: true,
      closureVerified: true,
      compilerLibraryCount: 69,
      compiledOwnedSources: [
        ...browserReferenceHelpers,
        browserReferenceHost,
        browserReferenceLeaf,
      ].sort(),
    });
    for (const name of browserReferenceHelpers)
      expect(report.javascriptTypeCoverage.mandatoryPaths).toContain(name);
    expect(report.issues.filter((issue) => issue.code.startsWith("browser-reference-"))).toEqual(
      [],
    );
  });
}
