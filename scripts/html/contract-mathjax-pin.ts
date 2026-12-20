import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { hostEvidenceSourceVerified, sourceCode } from "./harness-contract-graph";

export function contractMathjaxPin(): void {
  test("MathJax import scanner source pin rejects resolver drift", () => {
    const name = "scripts/runtime-bundles/runtime-unused-import-scan.ts";
    const source = fs.readFileSync(
      path.resolve(import.meta.dir, "../runtime-bundles/runtime-unused-import-scan.ts"),
      "utf8",
    );
    const changed = source.replace("path.dirname(checked)", "root");
    expect(changed).not.toBe(source);
    expect(hostEvidenceSourceVerified(name, source)).toBe(true);
    expect(hostEvidenceSourceVerified(name, changed)).toBe(false);
    expect(sourceCode(changed, { name, read: () => undefined })).toContain(
      "!unresolved-executable",
    );
  });
}
