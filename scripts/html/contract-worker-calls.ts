import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import { nativeRouteProducer, processRouteFixture } from "./contract-route-fixtures";
import { checkHarnessContract } from "./harness-contract";

export function contractWorkerCalls(): void {
  test.each([
    [
      "before guard missing",
      "const build = verifyNativeBuildReceipt(input.buildReceipt, input.binary, input.runtime);",
      "const build = forged;",
    ],
    [
      "guard in false branch",
      "const build = verifyNativeBuildReceipt(input.buildReceipt, input.binary, input.runtime);",
      "let build; if (false) { build = verifyNativeBuildReceipt(input.buildReceipt, input.binary, input.runtime); }",
    ],
    [
      "guard in unrelated callback",
      "const build = verifyNativeBuildReceipt(input.buildReceipt, input.binary, input.runtime);",
      "const build = callback(() => verifyNativeBuildReceipt(input.buildReceipt, input.binary, input.runtime));",
    ],
    [
      "additional wrapper call",
      "return child;",
      "spawnNativeCli(otherBinary, [], 'stdout', 'stderr'); return child;",
    ],
    [
      "additional fixture with unverified binary",
      "for (const fixture of fixtures) await renderFixture(fixture, input, build);",
      "for (const fixture of fixtures) { await renderFixture(fixture, input, build); await renderFixture(fixture, { ...input, binary: unverified }, build); }",
    ],
    [
      "additional fixture batch with unverified binary",
      "return { rows, afterBuild };",
      "await renderFixtures([], { ...input, binary: unverified }, prepared.build); return { rows, afterBuild };",
    ],
    [
      "aliased fixture batch",
      "return { rows, afterBuild };",
      "const other = renderFixtures; await other([], { ...input, binary: unverified }, prepared.build); return { rows, afterBuild };",
    ],
    [
      "additional fixture with unrelated build",
      "for (const fixture of fixtures) await renderFixture(fixture, input, build);",
      "for (const fixture of fixtures) { await renderFixture(fixture, input, build); await renderFixture(fixture, input, unrelatedBuild); }",
    ],
    [
      "additional fixture in another function",
      "function prepareRender(input: Options)",
      "function unverifiedRoute(row: Fixture, input: Options, build: Receipt) { return renderFixture(row, { ...input, binary: unverified }, build); } function prepareRender(input: Options)",
    ],
    [
      "aliased fixture call",
      "for (const fixture of fixtures) await renderFixture(fixture, input, build);",
      "for (const fixture of fixtures) { await renderFixture(fixture, input, build); const other = renderFixture; await other(fixture, { ...input, binary: unverified }, build); }",
    ],
    [
      "spread fixture call",
      "for (const fixture of fixtures) await renderFixture(fixture, input, build);",
      "for (const fixture of fixtures) { await renderFixture(fixture, input, build); await renderFixture(...unverifiedArguments); }",
    ],
    [
      "no fixture call",
      "for (const fixture of fixtures) await renderFixture(fixture, input, build);",
      "for (const fixture of fixtures) unverifiedRoute(fixture);",
    ],
    [
      "aliased wrapper",
      "return child;",
      "const rogue = spawnNativeCli; rogue(otherBinary, [], 'stdout', 'stderr'); return child;",
    ],
    [
      "guard unreachable",
      "const build = verifyNativeBuildReceipt",
      "return forged; const build = verifyNativeBuildReceipt",
    ],
    [
      "wrong binary guard",
      "input.buildReceipt, input.binary, input.runtime",
      "input.buildReceipt, otherBinary, input.runtime",
    ],
    [
      "after guard missing",
      "const afterBuild = verifyNativeBuildReceipt(input.buildReceipt, input.binary, input.runtime);",
      "const afterBuild = forged;",
    ],
    [
      "wrong producer input",
      "renderFixtures([], input, prepared.build)",
      "renderFixtures([], otherInput, prepared.build)",
    ],
    ["unverified wrapper input", "spawnNativeCli(input.binary", "spawnNativeCli(otherBinary"],
    [
      "shadowed verifier",
      "function prepareRender(input: Options)",
      "function prepareRender(input: Options, verifyNativeBuildReceipt: Unknown)",
    ],
    [
      "mutated binary",
      "const child = await spawnNativeCli",
      "input.binary = replacement; const child = await spawnNativeCli",
    ],
  ])("rejects native artifact route %s", (_label, before, after) => {
    const snapshot = processRouteFixture();
    replaceSources(snapshot, {
      "scripts/mermaid/native-render-provenance.ts": nativeRouteProducer.replace(before, after),
    });
    expect(checkHarnessContract(snapshot)).toContain(
      "unresolved/external code: !unresolved-executable",
    );
  });
}
