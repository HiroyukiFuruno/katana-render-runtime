import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { fixture } from "./validation-template-copy";

export function validationTypescriptPaths(): void {
  test.each([
    ["scripts/untyped-validation.js", true],
    ["crates/demo/html_runtime/probe_test.js", true],
    ["crates/demo/html_runtime/probe.test.js", true],
    ["crates/demo/html_runtime/probe.test.jsx", true],
    ["crates/demo/html_runtime/probe_spec.mjs", true],
    ["crates/demo/html_runtime/probe.spec.cjs", true],
    ["crates/demo/tests/fixtures/browser/action.js", true],
    ["crates/demo/html_runtime/legacy.js", false],
    ["crates/demo/unknown.js", true],
  ] as const)("strict JS scope keeps role and deferred status: %s", (name, mandatory) => {
    const root = fixture();
    write(root, name, "globalThis.ProbeValue = 1;\n");
    writeJson(root, "biome.json", { files: { includes: ["scripts/**", "crates/**"] } });
    const config = z
      .looseObject({ exclude: z.array(z.string()).optional() })
      .parse(JSON.parse(fs.readFileSync(path.join(root, "tsconfig.json"), "utf8")));
    config.exclude = [...(config.exclude ?? []), name];
    writeJson(root, "tsconfig.json", config);
    track(root);
    const report = inspectOwnedValidationContract(root);
    const missing = report.issues.filter(
      (issue) => issue.code === "type-scope-missing" && issue.path === name,
    );
    expect(missing.length > 0).toBe(mandatory);
    expect(report.javascriptTypeCoverage.mandatoryPaths.includes(name)).toBe(mandatory);
    expect(report.javascriptTypeCoverage.deferredProductPaths.includes(name)).toBe(!mandatory);
    expect(report.javascriptTypeCoverage.profileMatchedPaths).not.toContain(name);
    expect(report.javascriptTypeCoverage.verification).toBe("not-executed");
    expect(report.javascriptTypeCoverage.wholeJavaScriptStrict).toBe("not-claimed");
    expect(report.languageCounts.javascript).toBeGreaterThan(0);
    if (name === "crates/demo/unknown.js")
      expect(report.issues).toContainEqual(
        expect.objectContaining({ code: "js-environment-unclassified", path: name }),
      );
  });

  test("an established product JS profile cannot silently become deferred", () => {
    const root = fixture();
    const utility =
      "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/svg_bounds_attrs.js";
    write(root, utility, "function typedUtility(value) { return value; }\n");
    writeJson(root, "biome.json", { files: { includes: ["scripts/**", "crates/**/*.js"] } });
    track(root);
    const report = inspectOwnedValidationContract(root);
    expect(report.javascriptTypeCoverage.profileMatchedPaths).toContain(utility);
    expect(report.javascriptTypeCoverage.mandatoryPaths).toContain(utility);
    expect(report.javascriptTypeCoverage.deferredProductPaths).not.toContain(utility);
    expect(report.issues).toContainEqual(
      expect.objectContaining({ code: "native-product-type-profile-unverified", path: utility }),
    );
  });
}
