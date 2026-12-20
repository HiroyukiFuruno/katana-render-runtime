import { expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { z } from "zod";
import { NATIVE_WIDTH_CONSUMER_PINS } from "../runtime-bundles/native-width-consumer-contract";
import { preSplitRust } from "../runtime-bundles/pre-split-rust";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { fixtures } from "./validation-fixture-state";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { fixture } from "./validation-template-copy";

export const nativeWidthTraceDirectory =
  "crates/katana-render-runtime/src/markdown/mermaid_renderer";

export const nativeWidthTracePath = `${nativeWidthTraceDirectory}/js_runtime_native_width_trace.js`;

export const nativeWidthBBoxTracePath = `${nativeWidthTraceDirectory}/js_runtime_native_width_bbox_trace.js`;

export const nativeWidthHostPath = `${nativeWidthTraceDirectory}/js_runtime_native_width_trace_host.d.ts`;

export const nativeWidthProfilePath = "scripts/quality/tsconfig-owned-native-width-trace.json";

export function nativeWidthTraceFixture(): string {
  const root = fixture();
  const actual = path.resolve(import.meta.dir, "../..");
  for (const name of [
    nativeWidthTracePath,
    nativeWidthBBoxTracePath,
    nativeWidthHostPath,
    `${nativeWidthTraceDirectory}/js_runtime.rs`,
    `${nativeWidthTraceDirectory}/js_runtime_native_width_tests.rs`,
    `${nativeWidthTraceDirectory}/js_runtime_native_width_c4_description_tests.rs`,
    `${nativeWidthTraceDirectory}/js_runtime_native_width_c4_tests.rs`,
    `${nativeWidthTraceDirectory}/js_runtime_native_width_ishikawa_tests.rs`,
    `${nativeWidthTraceDirectory}/js_runtime_native_width_oracle_boundary_tests.rs`,
    `${nativeWidthTraceDirectory}/js_runtime_native_width_helpers.rs`,
    nativeWidthProfilePath,
    "scripts/quality/tsconfig-owned-native-pure-utilities.json",
  ])
    write(
      root,
      name,
      name.startsWith(`${nativeWidthTraceDirectory}/`) && name.endsWith(".rs")
        ? preSplitRust(name)
        : fs.readFileSync(path.join(actual, name), "utf8"),
    );
  const pkg = z
    .looseObject({ scripts: z.record(z.string(), z.string()) })
    .parse(JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8")));
  pkg.scripts.typecheck += ` && tsc --noEmit -p ${nativeWidthProfilePath}`;
  writeJson(root, "package.json", pkg);
  writeJson(root, "biome.json", { files: { includes: ["scripts/**", "crates/**", "tests/**"] } });
  track(root);
  return root;
}
export function validationTraceProfile(): void {
  test("native width isolated compiler rejects wrong bridge, node and DOM contracts", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "native-width-types-"));
    fixtures.push(root);
    const actual = path.resolve(import.meta.dir, "../..");
    const negative = path.join(root, "negative.js");
    write(
      root,
      "negative.js",
      [
        '__katanaMeasureText = () => "wrong";',
        "__katanaMeasureSvgTextMetrics = () => ({ advance: 1, ascent: 2 });",
        "document.body;",
        'setProbeFont(1, "bold");',
      ].join("\n"),
    );
    writeJson(root, "tsconfig.json", {
      extends: path.join(actual, nativeWidthProfilePath),
      files: [
        path.join(actual, nativeWidthTracePath),
        path.join(actual, nativeWidthBBoxTracePath),
        path.join(actual, nativeWidthHostPath),
        negative,
      ],
    });
    let diagnostics = "";
    try {
      execFileSync(
        "bunx",
        ["--no-install", "tsc", "--noEmit", "-p", path.join(root, "tsconfig.json")],
        {
          cwd: actual,
          encoding: "utf8",
          stdio: ["ignore", "pipe", "pipe"],
        },
      );
    } catch (error) {
      const failed = z.object({ status: z.number(), stdout: z.string() }).parse(error);
      expect(failed.status).toBeGreaterThan(0);
      diagnostics = failed.stdout;
    }
    for (const line of [1, 2, 3, 4]) expect(diagnostics).toContain(`negative.js(${line},`);
    expect(diagnostics).toContain("NativeWidthSvgMetrics");
    expect(diagnostics).toContain("NativeWidthTraceDocument");
    expect(diagnostics).toContain("NativeWidthTraceNode");
  });

  test("actual Rust native width test trace remains mandatory with isolated strict types", () => {
    const report = inspectOwnedValidationContract(nativeWidthTraceFixture());
    expect(report.nativeWidthTrace).toMatchObject({
      present: true,
      consumerVerified: true,
      typeProfileVerified: true,
    });
    const consumerPaths = [
      `${nativeWidthTraceDirectory}/js_runtime.rs`,
      `${nativeWidthTraceDirectory}/js_runtime_native_width_tests.rs`,
      `${nativeWidthTraceDirectory}/js_runtime_native_width_c4_description_tests.rs`,
      `${nativeWidthTraceDirectory}/js_runtime_native_width_c4_tests.rs`,
      `${nativeWidthTraceDirectory}/js_runtime_native_width_ishikawa_tests.rs`,
      `${nativeWidthTraceDirectory}/js_runtime_native_width_helpers.rs`,
      nativeWidthBBoxTracePath,
      `${nativeWidthTraceDirectory}/js_runtime_native_width_oracle_boundary_tests.rs`,
    ] as const;
    expect(report.nativeWidthTrace.consumerSources).toEqual(
      consumerPaths.map((path) => ({ path, sha256: NATIVE_WIDTH_CONSUMER_PINS[path] })),
    );
    expect(report.javascriptTypeCoverage.mandatoryPaths).toContain(nativeWidthTracePath);
    expect(report.javascriptTypeCoverage.mandatoryPaths).toContain(nativeWidthBBoxTracePath);
    expect(report.javascriptTypeCoverage.deferredProductPaths).not.toContain(nativeWidthTracePath);
    expect(report.issues.filter((issue) => issue.code.startsWith("native-test-trace-"))).toEqual(
      [],
    );
  });

  test.each([
    [
      "js_runtime.rs",
      '#[cfg(test)]\n#[path = "js_runtime_native_width_tests.rs"]',
      '#[path = "js_runtime_native_width_tests.rs"]',
    ],
    [
      "js_runtime_native_width_tests.rs",
      '#[path = "js_runtime_native_width_helpers.rs"]',
      '#[path = "unreviewed_helpers.rs"]',
    ],
    [
      "js_runtime_native_width_ishikawa_tests.rs",
      "use helpers::render_fixture_with_font_audit;",
      "use helpers::render_fixture_with_font_audit_without_trace;",
    ],
    [
      "js_runtime_native_width_helpers.rs",
      'include_str!("js_runtime_native_width_trace.js")',
      'include_str!("unreviewed_trace.js")',
    ],
    ["js_runtime_native_width_helpers.rs", "probes: nativeWidthProbeResult()", "probes: {}"],
    [
      "js_runtime_native_width_oracle_boundary_tests.rs",
      "script_label,\n            RAW_BRIDGE_SCRIPT,",
      '"unreviewed-native-width.js",\n            RAW_BRIDGE_SCRIPT,',
    ],
    [
      "js_runtime_native_width_oracle_boundary_tests.rs",
      "const cssArgs = ['AV', 'Noto Sans', 16, 400, false];",
      "const cssArgs = ['AV', 'Noto Sans', 17, 400, false];",
    ],
  ] as const)("Rust test trace rejects actual consumer drift: %s %s", (name, original, changed) => {
    const root = nativeWidthTraceFixture();
    const filename = `${nativeWidthTraceDirectory}/${name}`;
    const source = fs.readFileSync(path.join(root, filename), "utf8");
    expect(source).toContain(original);
    write(root, filename, source.replace(original, changed));
    const report = inspectOwnedValidationContract(root);
    expect(report.nativeWidthTrace.consumerVerified).toBe(false);
    expect(report.javascriptTypeCoverage.deferredProductPaths).not.toContain(nativeWidthTracePath);
    expect(report.issues).toContainEqual(
      expect.objectContaining({
        code: "native-test-trace-consumer-unverified",
        path: nativeWidthTracePath,
      }),
    );
  });
}
