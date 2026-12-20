import { expect, test } from "bun:test";
import {
  factsPositionCases,
  nativeWidthFactsCaller,
  nativeWidthFactsRead,
  nativeWidthFactsSource,
} from "./contract-width-fixtures";
import { sourceCode } from "./harness-contract-graph";

export function contractFactsPositions(): void {
  test.each(factsPositionCases)(
    "%s facts caller ignores leading source position",
    (_name, source, inspect) => {
      expect(inspect(source)).not.toContain("!unresolved-executable");
      expect(inspect(`\n/* position only */\n${source}`)).not.toContain("!unresolved-executable");
    },
  );

  test.each(factsPositionCases)(
    "%s facts caller rejects semantic changes",
    (_name, source, inspect, before, changes) => {
      expect(inspect(source)).not.toContain("!unresolved-executable");
      expect(source).toContain(before);
      for (const after of changes) {
        const changed = source.replace(before, after);
        expect(changed).not.toBe(source);
        expect(inspect(changed)).toContain("!unresolved-executable");
      }
    },
  );

  test("recognizes only the reviewed NativeWidth facts caller process route", () => {
    expect(
      sourceCode(nativeWidthFactsSource, {
        name: nativeWidthFactsCaller,
        read: nativeWidthFactsRead,
      }),
    ).not.toContain("!unresolved-executable");
    expect(
      sourceCode(nativeWidthFactsSource, {
        name: "scripts/runtime-bundles/unreviewed-facts.ts",
        read: nativeWidthFactsRead,
      }),
    ).toContain("!unresolved-executable");
  });
}
