import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import { nativeWidthPhysicalMutations } from "./contract-facts-file-mutations";
import { nativeRouteProducer, processRouteFixture } from "./contract-route-fixtures";
import {
  nativeWidthFactsCaller,
  nativeWidthFactsRead,
  nativeWidthFactsSource,
} from "./contract-width-fixtures";
import { checkHarnessContract } from "./harness-contract";
import { sourceCode } from "./harness-contract-graph";

export function contractVerifiedCallers(): void {
  test.each(nativeWidthPhysicalMutations)(
    "NativeWidth AST route rejects physical mutation: %s",
    (_name, before, after) => {
      expect(
        sourceCode(nativeWidthFactsSource, {
          name: nativeWidthFactsCaller,
          read: nativeWidthFactsRead,
        }),
      ).not.toContain("!unresolved-executable");
      expect(nativeWidthFactsSource).toContain(before);
      const changed = nativeWidthFactsSource.replace(before, after);
      expect(changed).not.toBe(nativeWidthFactsSource);
      expect(
        sourceCode(changed, { name: nativeWidthFactsCaller, read: nativeWidthFactsRead }),
      ).toContain("!unresolved-executable");
    },
  );

  test("requires normal source registration for verifier and collector dependencies", () => {
    const snapshot = processRouteFixture();
    expect(checkHarnessContract(snapshot)).toEqual([]);
    for (const name of [
      "scripts/mermaid/native-render-provenance.ts",
      "scripts/mermaid/native-build-receipt.ts",
      "scripts/mermaid/browser-process-observe.py",
    ]) {
      expect(snapshot.graph.local.has(name)).toBe(true);
      expect(snapshot.graph.ci.has(name)).toBe(true);
      snapshot.tracked.delete(name);
      expect(checkHarnessContract(snapshot)).toContain(`untracked code: ${name}`);
      snapshot.tracked.add(name);
    }
    snapshot.biomeIncludes = ["scripts/html/**/*.ts", "scripts/quality/**/*.ts"];
    expect(checkHarnessContract(snapshot)).toContain(
      "lint scope missing: scripts/mermaid/native-render-provenance.ts",
    );
  });

  test("accepts multiple fixture calls when every call uses the same input/build binding", () => {
    const snapshot = processRouteFixture();
    const call = "for (const fixture of fixtures) await renderFixture(fixture, input, build);";
    replaceSources(snapshot, {
      "scripts/mermaid/native-render-provenance.ts": nativeRouteProducer.replace(
        call,
        `${call} ${call}`,
      ),
    });
    expect(checkHarnessContract(snapshot)).toEqual([]);
  });

  test("accepts the verified batch result rows projection", () => {
    const snapshot = processRouteFixture();
    replaceSources(snapshot, {
      "scripts/mermaid/native-render-provenance.ts": nativeRouteProducer.replace(
        "const rows = await renderFixtures([], input, prepared.build);",
        "const renderedResult = await renderFixtures([], input, prepared.build); const rows = renderedResult.rows;",
      ),
    });
    expect(checkHarnessContract(snapshot)).toEqual([]);
  });

  test.each([
    ["verified result rows", "const rows = renderedResult.rows;", true],
    ["unrelated result rows", "const rows = unrelatedResult.rows;", false],
    ["unverified result rows", "const rows = forged;", false],
  ])("validates native batch result binding: %s", (_label, extraction, accepted) => {
    const snapshot = processRouteFixture();
    replaceSources(snapshot, {
      "scripts/mermaid/native-render-provenance.ts": nativeRouteProducer.replace(
        "const rows = await renderFixtures([], input, prepared.build);",
        `const renderedResult = await renderFixtures([], input, prepared.build); ${extraction}`,
      ),
    });
    const issues = checkHarnessContract(snapshot);
    if (accepted) expect(issues).toEqual([]);
    else expect(issues).toContain("unresolved/external code: !unresolved-executable");
  });
}
