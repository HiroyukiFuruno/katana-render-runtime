import { expect, test } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fixture } from "./contract-base-fixtures";
import { nativeHtmlSourceFixture } from "./contract-native-fixtures";
import { executionGraph } from "./harness-contract-graph";
import { tocBinaryFromBuildReport } from "./toc-fidelity";

export function contractNativeEntry(): void {
  test("diagnostic build reports accept the current HTML lib test target", () => {
    const directory = fs.mkdtempSync(path.join(os.tmpdir(), "native-entry-contract-"));
    const report = path.join(directory, "build.jsonl");
    try {
      fs.writeFileSync(
        report,
        `${JSON.stringify({ reason: "compiler-artifact", executable: process.execPath, target: { name: "katana_render_html", kind: ["lib"] }, profile: { test: true } })}\n`,
      );
      expect(tocBinaryFromBuildReport(report)).toBe(process.execPath);
    } finally {
      fs.rmSync(directory, { recursive: true, force: true });
    }
  });

  test("diagnostic build reports reject mixed runtime and HTML targets before file filtering", () => {
    const directory = fs.mkdtempSync(path.join(os.tmpdir(), "native-entry-mixed-"));
    const report = path.join(directory, "build.jsonl");
    try {
      const row = (name: string, executable: string) =>
        JSON.stringify({
          reason: "compiler-artifact",
          executable,
          target: { name, kind: ["lib"] },
          profile: { test: true },
        });
      fs.writeFileSync(
        report,
        `${row("katana_render_runtime", "/missing/runtime")}\n${row("katana_render_html", process.execPath)}\n`,
      );
      expect(() => tocBinaryFromBuildReport(report)).toThrow("Mixed diagnostic build targets");
    } finally {
      fs.rmSync(directory, { recursive: true, force: true });
    }
  });

  test("native example target override cannot silently choose a different source", () => {
    const actual = nativeHtmlSourceFixture("scripts/html/fidelity-suite.ts");
    actual.files.set(
      "crates/katana-render-runtime/Cargo.toml",
      '[package]\nname="katana-render-runtime"\n[[example]]\nname="html_fidelity_probe"\npath="examples/other.rs"',
    );
    expect(actual.inspect()).toContain("!unresolved-executable");
    expect(actual.records).toEqual([]);
  });

  test("native classification does not certify nonce or hash guards", () => {
    const actual = nativeHtmlSourceFixture("scripts/html/dynamic-fidelity.ts");
    const changed = actual.source.replace("value.executionNonce !== nonce", "false");
    expect(changed).not.toBe(actual.source);
    expect(actual.inspect(changed)).not.toContain("!unresolved-executable");
    expect(actual.records[0]?.executionVerified).toBe(false);
  });

  test("native source records and Cargo entrypoints remain separate in both lanes", () => {
    const actual = nativeHtmlSourceFixture("scripts/html/dynamic-fidelity.ts");
    const snapshot = fixture();
    const source =
      'import { randomUUID } from "node:crypto"; import { sha256File } from "./reference-capture"; ' +
      "export function captureKrrState(binary:string, fixture:string, expression:string, output:string, caseId:string, viewport:{width:number;height:number}) {" +
      "const sourceSha256=sha256File(fixture); const binarySha256=sha256File(binary); const nonce=randomUUID(); " +
      'Bun.spawnSync([binary,"writes_fixture_feature_state_interactive","--nocapture"],{env:{...process.env,KRR_HTML_FEATURE_INPUT:fixture,KRR_HTML_FEATURE_EXPRESSION:expression,KRR_HTML_FEATURE_NONCE:nonce,KRR_HTML_FEATURE_CASE:caseId,KRR_HTML_FEATURE_BINARY_SHA256:binarySha256,KRR_HTML_FEATURE_WIDTH:String(viewport.width),KRR_HTML_FEATURE_HEIGHT:String(viewport.height),KRR_HTML_FEATURE_OUTPUT:output}}); } ' +
      "export function captureKrrCatalogCondition(binary:string, fixture:string, expression:string, output:string, request:{caseId:string;viewport:{width:number;height:number}}) {" +
      'const sourceSha256=sha256File(fixture); const binarySha256=sha256File(binary); const nonce=randomUUID(); const operation={schema:"krr-html84-operation-v1"}; ' +
      'Bun.spawnSync([binary,"writes_fixture_feature_state_interactive","--nocapture"],{env:{...process.env,KRR_HTML_FEATURE_INPUT:fixture,KRR_HTML_FEATURE_EXPRESSION:expression,KRR_HTML_FEATURE_NONCE:nonce,KRR_HTML_FEATURE_CASE:request.caseId,KRR_HTML_FEATURE_BINARY_SHA256:binarySha256,KRR_HTML_FEATURE_WIDTH:String(request.viewport.width),KRR_HTML_FEATURE_HEIGHT:String(request.viewport.height),KRR_HTML_FEATURE_OUTPUT:output,KRR_HTML_FEATURE_OPERATION_JSON:JSON.stringify(operation)}}); }';
    actual.files.set(
      "scripts/html/reference-capture.ts",
      "export function sha256File(value:string): string { return value; }",
    );
    actual.files.set("scripts/html/main.ts", 'import "./dynamic-fidelity";');
    actual.files.set("scripts/html/dynamic-fidelity.ts", source);
    const graph = executionGraph(
      { ...snapshot.policy, codeRoots: ["scripts/", "crates/"] },
      (name) => actual.files.get(name) ?? snapshot.read(name),
      {},
      new Set(),
    );
    expect(graph.errors).toEqual([]);
    const entrypoint = "crates/katana-render-runtime/src/lib.rs";
    expect(graph.local.has(entrypoint)).toBe(true);
    expect(graph.ci.has(entrypoint)).toBe(true);
    expect(
      graph.nativeConsumerBindings?.map(({ lane, artifactVerified, executionVerified }) => ({
        lane,
        artifactVerified,
        executionVerified,
      })),
    ).toEqual([
      { lane: "local", artifactVerified: false, executionVerified: false },
      { lane: "ci", artifactVerified: false, executionVerified: false },
    ]);
    expect(
      graph.local.has(
        "crates/katana-render-runtime/src/renderer/backends/html_interactive/tests/feature_diagnostic.rs",
      ),
    ).toBe(false);
  });
}
