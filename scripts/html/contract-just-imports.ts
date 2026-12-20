import { expect, test } from "bun:test";
import { readJustfile } from "./graph-shell-syntax";

const source = (files: Record<string, string>) => (name: string) => files[name];

export function contractJustImports(): void {
  test("expands declared Justfile imports in source order", () => {
    const files = {
      Justfile: "root\nimport 'scripts/just/first.just'\nimport 'scripts/just/second.just'\nafter",
      "scripts/just/first.just": "first",
      "scripts/just/second.just": "second",
    };
    expect(readJustfile(source(files))).toBe("root\nfirst\nsecond\nafter");
  });

  test.each([
    ["optional import", { Justfile: "import? 'scripts/just/missing.just'" }],
    [
      "nested import",
      {
        Justfile: "import 'scripts/just/first.just'",
        "scripts/just/first.just": "import 'scripts/just/second.just'",
        "scripts/just/second.just": "second",
      },
    ],
    ["unknown import", { Justfile: "import 'scripts/just/missing.just'" }],
    ["arbitrary path", { Justfile: "import '../Justfile'" }],
    [
      "duplicate import",
      {
        Justfile: "import 'scripts/just/shared.just'\nimport 'scripts/just/shared.just'",
        "scripts/just/shared.just": "shared",
      },
    ],
    [
      "recursive import",
      {
        Justfile: "import 'scripts/just/a.just'",
        "scripts/just/a.just": "import 'scripts/just/a.just'",
      },
    ],
  ] as const)("fails closed for %s", (_label, files) => {
    expect(() => readJustfile(source(files))).toThrow();
  });

  test("keeps import-free virtual Justfile fixtures compatible", () => {
    expect(readJustfile(source({ Justfile: "check:\n    bun test" }))).toBe("check:\n    bun test");
  });
}
