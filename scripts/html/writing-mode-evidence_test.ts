import { describe, expect, test } from "bun:test";
import { verifyWritingModeEvidence, type WritingModeOracle } from "./writing-mode-evidence";

const source = "a".repeat(64);
const binary = "b".repeat(64);
const oracle: WritingModeOracle = {
  root: { x: 10, y: 20, width: 120, height: 82 },
  elements: {
    first: { x: 100, y: 20, width: 23, height: 20 },
    second: { x: 100, y: 40, width: 23, height: 20 },
    third: { x: 77, y: 20, width: 23, height: 20 },
    fourth: { x: 77, y: 40, width: 23, height: 20 },
  },
};

const expected = {
  sourceSha256: source,
  binarySha256: binary,
  currentBinarySha256: binary,
  executionNonce: "run-1",
  viewport: { width: 120, height: 82, scale: 1 },
  elementIds: ["first", "second", "third", "fourth"],
  writingMode: "vertical-rl" as const,
  columnDirection: "rtl" as const,
};

function report(overrides: Record<string, unknown> = {}): unknown {
  return {
    schema: "krr-html-writing-mode-geometry-v1",
    sourceSha256: source,
    binarySha256: binary,
    executionNonce: "run-1",
    viewport: expected.viewport,
    root: { x: 10, y: 20, width: 120, height: 82 },
    elements: {
      first: { x: 101, y: 20, width: 20, height: 20 },
      second: { x: 101, y: 40, width: 20, height: 20 },
      third: { x: 78, y: 20, width: 20, height: 20 },
      fourth: { x: 78, y: 40, width: 20, height: 20 },
    },
    ...overrides,
  };
}

describe("writing-mode evidence", () => {
  test("accepts the dedicated Rust geometry shape against Chrome oracle", () => {
    expect(() => verifyWritingModeEvidence(report(), oracle, expected)).not.toThrow();
  });

  test("requires source, binary, run, and viewport identity", () => {
    for (const change of [
      { sourceSha256: "c".repeat(64) },
      { binarySha256: "d".repeat(64) },
      { executionNonce: "prior-run" },
      { viewport: { width: 1, height: 1, scale: 1 } },
    ]) {
      expect(() => verifyWritingModeEvidence(report(change), oracle, expected)).toThrow();
    }
  });

  test("requires exact stable IDs and rejects wrong column direction", () => {
    expect(() =>
      verifyWritingModeEvidence(
        report({ elements: { first: oracle.elements.first } }),
        oracle,
        expected,
      ),
    ).toThrow("IDs");
    expect(() =>
      verifyWritingModeEvidence(report(), oracle, {
        ...expected,
        writingMode: "vertical-lr",
        columnDirection: "ltr",
      }),
    ).toThrow("vertical-lr");
  });
});
