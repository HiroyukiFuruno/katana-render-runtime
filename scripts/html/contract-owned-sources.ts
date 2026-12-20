import { expect, test } from "bun:test";
import { fixture, replaceSources } from "./contract-base-fixtures";
import { checkHarnessContract, declaredValidationCode } from "./harness-contract";
import { sourceCode } from "./harness-contract-graph";

export function contractOwnedSources(): void {
  test("accepts registered tracked core and generated TMP output", () => {
    expect(checkHarnessContract(fixture())).toEqual([]);
    expect(
      declaredValidationCode({
        runnerPath: "scripts/html/main.ts",
        outputPath: "tmp/generated-output.ts",
        fixturePath: "tmp/private.html",
      }),
    ).toEqual(["scripts/html/main.ts"]);
  });

  test("rejects the actual TMP runner boundary instead of only checking registered core", () => {
    const snapshot = fixture();
    snapshot.declaredCode = declaredValidationCode({ runnerPath: "/workspace/tmp/runner.py" });
    expect(checkHarnessContract(snapshot)).toContain("misplaced code: /workspace/tmp/runner.py");
    expect(checkHarnessContract(snapshot)).toContain(
      "Python Ruff + strict type check registration unavailable: tmp/runner.py",
    );
  });

  test("rejects code omitted from Git", () => {
    const snapshot = fixture();
    snapshot.tracked.delete("scripts/html/helper.ts");
    expect(checkHarnessContract(snapshot)).toContain("untracked code: scripts/html/helper.ts");
  });

  test("rejects lint and type scope exclusion", () => {
    const snapshot = fixture();
    snapshot.biomeIncludes.push("!scripts/html/helper.ts");
    snapshot.typeExcludes.push("scripts/html/helper.ts");
    expect(checkHarnessContract(snapshot)).toContain("lint scope missing: scripts/html/helper.ts");
    expect(checkHarnessContract(snapshot)).toContain("type scope missing: scripts/html/helper.ts");
  });

  test.each([{ patterns: [] }, { patterns: ["crates/old-renderer/**/*.ts"] }])(
    "rejects absent or stale root static scopes: %j",
    ({ patterns }) => {
      const snapshot = fixture();
      snapshot.biomeIncludes = [...patterns];
      snapshot.typeIncludes = [...patterns];
      const errors = checkHarnessContract(snapshot);
      expect(errors).toContain("lint scope missing: scripts/html/main.ts");
      expect(errors).toContain("type scope missing: scripts/html/main.ts");
    },
  );

  test("accepts generated JSON imports as data rather than executable core", () => {
    const snapshot = fixture();
    replaceSources(snapshot, {
      "scripts/html/main.ts": 'import data from "../../tmp/generated.json"; import "./helper";',
    });
    expect(checkHarnessContract(snapshot)).toEqual([]);
  });

  test("rejects a detached local check bridge", () => {
    const snapshot = fixture();
    replaceSources(snapshot, { [snapshot.policy.localBridge.source]: "" });
    expect(checkHarnessContract(snapshot)).toContain("local bridge missing check-assets");
  });

  test("rejects an untracked policy authority", () => {
    const snapshot = fixture();
    snapshot.authorityFiles = ["scripts/html/harness-contract-policy.json"];
    expect(checkHarnessContract(snapshot)).toContain(
      "untracked contract authority: scripts/html/harness-contract-policy.json",
    );
  });

  test("rejects orphan code absent from both standard execution graphs", () => {
    const snapshot = fixture();
    snapshot.codeFiles.push("scripts/html/orphan.ts");
    snapshot.tracked.add("scripts/html/orphan.ts");
    expect(checkHarnessContract(snapshot)).toContain(
      "local registration missing: scripts/html/orphan.ts",
    );
    expect(checkHarnessContract(snapshot)).toContain(
      "CI registration missing: scripts/html/orphan.ts",
    );
  });

  test("rejects a TMP import and an executable TMP child, while ignoring comments/output", () => {
    const snapshot = fixture();
    replaceSources(snapshot, {
      "scripts/html/main.ts":
        'import "../../tmp/core.ts"; Bun.spawnSync(["python3", "tmp/helper.py"]); // import "tmp/comment.ts"',
    });
    const errors = checkHarnessContract(snapshot);
    expect(errors).toContain("misplaced code: tmp/core.ts");
    expect(errors).toContain("misplaced code: tmp/helper.py");
    expect(errors.some((error) => error.includes("comment.ts"))).toBe(false);
  });

  test("rejects unknown dynamic imports and external repository paths", () => {
    expect(sourceCode("import(variablePath)")).toContain("!unresolved-import");
    const snapshot = fixture();
    snapshot.declaredCode.push("/external/core.ts");
    expect(checkHarnessContract(snapshot)).toContain("misplaced code: /external/core.ts");
  });

  test.each([
    ["import(variablePath)", "unresolved/external code: !unresolved-import"],
    ['import "unregistered-package"', "unknown code dependency: unregistered-package"],
  ])("rejects unresolved executable import through the checker: %s", (source, expected) => {
    const snapshot = fixture();
    replaceSources(snapshot, { "scripts/html/main.ts": source });
    expect(checkHarnessContract(snapshot)).toContain(expected);
  });
}
