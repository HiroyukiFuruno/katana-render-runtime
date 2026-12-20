import { expect, test } from "bun:test";
import fs from "node:fs";
import { sourceCode } from "./harness-contract-graph";

export const bunSpyFixture = `import { spyOn } from "bun:test";
function fixture() {
  const spy = spyOn(Bun, "spawn").mockImplementation(() => { throw new Error("fixture"); });
  spy.mockRestore();
}`;
export function contractSpawnSpy(): void {
  test.each([
    ["qualified import", bunSpyFixture],
    [
      "import alias",
      bunSpyFixture
        .replace("{ spyOn }", "{ spyOn as observe }")
        .replace("spyOn(Bun", "observe(Bun"),
    ],
  ])("standard Bun spy is setup rather than process execution: %s", (_name, source) => {
    expect(sourceCode(source)).not.toContain("!unresolved-executable");
  });

  test.each([
    ["spy invocation", "spy.mockRestore();", 'spy(["bun", "unbound"]); spy.mockRestore();'],
    ["spy alias", "spy.mockRestore();", "const alias = spy; spy.mockRestore();"],
    ["spy return", "spy.mockRestore();", "spy.mockRestore(); return spy;"],
    ["spy argument escape", "spy.mockRestore();", "consume(spy); spy.mockRestore();"],
    ["restore alias", "spy.mockRestore();", "const restore = spy.mockRestore; restore();"],
    ["restore args", "spy.mockRestore();", "spy.mockRestore(unbound);"],
    ["unknown method", "spy.mockRestore();", "spy.getMockName();"],
    ["mutable spy", "const spy =", "let spy ="],
    ["spy assignment", "spy.mockRestore();", "spy = unbound; spy.mockRestore();"],
    ["wrong module", 'from "bun:test"', 'from "./fake"'],
    ["type-only import", "import { spyOn }", "import { type spyOn }"],
    ["shadow import", "function fixture()", "function fixture(spyOn)"],
    ["unknown target", '"spawn")', '"spawnSync")'],
    ["variable target", '"spawn")', "method)"],
    ["spread args", 'spyOn(Bun, "spawn")', 'spyOn(Bun, ...["spawn"])'],
    ["computed namespace", "spyOn(Bun,", 'spyOn(globalThis["Bun"],'],
  ])("standard Bun spy keeps unknown use failclosed: %s", (_name, needle, replacement) => {
    expect(bunSpyFixture).toContain(needle);
    expect(sourceCode(bunSpyFixture.replace(needle, replacement))).toContain(
      "!unresolved-executable",
    );
  });

  test("standard spy recognition preserves actual mock callback process edges", () => {
    const source = bunSpyFixture.replace(
      '() => { throw new Error("fixture"); }',
      '() => Bun.spawn(["bun", "scripts/hidden.ts"])',
    );
    expect(sourceCode(source)).toContain("!execute:scripts/hidden.ts");
    const changed = source.replace('["bun", "scripts/hidden.ts"]', "[unbound]");
    expect(sourceCode(changed)).toContain("!unresolved-executable");
  });

  test("B default runner unit only uses Bun.spawn as a compile-time type", () => {
    const source = fs.readFileSync("scripts/runtime-assets/depends-update-all_test.ts", "utf8");
    expect(source).toContain("new Proxy<typeof Bun.spawn>(");
    expect(sourceCode(source)).not.toContain("!unresolved-executable");
    expect(
      sourceCode('const target: typeof Bun.spawn = () => {throw new Error("fixture");};'),
    ).not.toContain("!unresolved-executable");
    expect(sourceCode("new Proxy(Bun.spawn, {});")).toContain("!unresolved-executable");
  });
}
