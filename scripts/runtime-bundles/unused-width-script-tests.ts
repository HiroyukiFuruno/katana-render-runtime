import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { preSplitFactBytes } from "./pre-split-facts";
import { nativeWidthUnusedContext } from "./runtime-unused-contexts";
import { BrowserUnusedOrigin, physicalUnusedSource } from "./runtime-unused-origin";
import { MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS } from "./unused-mathjax-fixture";
import { nativeScripts, nativeScriptTests, nativeWidthFixture } from "./unused-width-fixture";

export function unusedWidthScriptTests(): void {
  test(
    "native width keeps live source binding but ignores unrelated script test edits",
    () => {
      const { nativeRoot, nativeRaw, nativeOrigin } = nativeWidthFixture();
      const target = path.join(nativeRoot, nativeScriptTests);
      expect(fs.existsSync(target)).toBe(false);
      const before = preSplitFactBytes(nativeScriptTests);
      const parentTarget = path.join(nativeRoot, nativeScripts);
      const parentBefore = fs.readFileSync(parentTarget);
      const original = before.toString();
      const changed = original.replace(
        'assert!(scripts.iter().any(|it| it.name == "render-mermaid.js"));',
        'assert!(scripts.iter().any(|it| it.name == "mermaid-runtime.min.js"));',
      );
      expect(changed).not.toBe(original);
      try {
        fs.mkdirSync(path.dirname(target), { recursive: true });
        fs.writeFileSync(target, changed);
        expect(fs.readFileSync(target, "utf8")).toBe(changed);
        const source = nativeRaw.get(nativeScripts);
        expect(nativeRaw.has(nativeScriptTests)).toBe(false);
        expect(source?.sha256).toBe(
          physicalUnusedSource(fs.readFileSync(path.join(nativeRoot, nativeScripts))).sha256,
        );
        expect(source?.sha256).toBe(physicalUnusedSource(preSplitFactBytes(nativeScripts)).sha256);
        const program = nativeOrigin.programs.find((entry) => entry.role === "rust-result-literal");
        expect(
          program?.consumerRoute?.find((entry) => entry.sourcePath === nativeScripts)?.sourceSha256,
        ).toBe(source?.sha256);
        expect(
          program?.consumerRoute?.some((entry) => entry.sourcePath === nativeScriptTests),
        ).toBe(false);

        const parentChanged = Buffer.concat([
          parentBefore,
          Buffer.from("\n#[cfg(test)]\nfn unrelated_script_test_fixture_marker() {}\n"),
        ]);
        fs.writeFileSync(parentTarget, parentChanged);
        expect(fs.readFileSync(parentTarget).equals(parentBefore)).toBe(false);
        const changedParentSha = physicalUnusedSource(fs.readFileSync(parentTarget)).sha256;
        expect(changedParentSha).not.toBe(nativeRaw.get(nativeScripts)?.sha256);

        const changedRaw = new Map<string, ReturnType<typeof physicalUnusedSource>>();
        const changedContext = nativeWidthUnusedContext(nativeRoot, changedRaw);
        const changedOrigin = changedContext.origin;
        if (!(changedOrigin instanceof BrowserUnusedOrigin))
          throw new Error("missing native width origin after unrelated test helper edit");
        expect(changedOrigin.assembled).toBe(nativeOrigin.assembled);
        expect(changedRaw.has(nativeScriptTests)).toBe(false);
        expect(changedRaw.get(nativeScripts)?.sha256).toBe(changedParentSha);
        const changedProgram = changedOrigin.programs.find(
          (entry) => entry.role === "rust-result-literal",
        );
        expect(
          changedProgram?.consumerRoute?.find((entry) => entry.sourcePath === nativeScripts)
            ?.sourceSha256,
        ).toBe(changedParentSha);
        expect(
          changedProgram?.consumerRoute?.some((entry) => entry.sourcePath === nativeScriptTests),
        ).toBe(false);
      } finally {
        fs.writeFileSync(parentTarget, parentBefore);
        fs.rmSync(target, { force: true });
      }
    },
    MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS,
  );
}
