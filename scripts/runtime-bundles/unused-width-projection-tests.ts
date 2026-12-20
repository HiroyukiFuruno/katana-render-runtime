import { expect, test } from "bun:test";
import { unusedProgramMetadata } from "./runtime-unused-check";
import { verifyUnusedSources } from "./runtime-unused-contexts";
import type { BrowserUnusedProgram } from "./runtime-unused-origin";
import { nativeHelper, nativeRoute, nativeTrace, nativeWidthFixture } from "./unused-width-fixture";

export function unusedWidthProjectionTests(): void {
  test("native width projection consumes actual trace and Rust result literal with source-only route", () => {
    const { nativeRoot, nativeRaw, nativeContext, nativeOrigin } = nativeWidthFixture();
    expect(nativeOrigin.programs.map((program) => program.role)).toEqual([
      "native-test-trace",
      "native-test-trace",
      "rust-result-literal",
    ]);
    expect(nativeContext.codeBytesEqual).toBe(false);
    const program = nativeOrigin.programs.find((entry) => entry.sourcePath === nativeHelper);
    const helper = nativeRaw.get(nativeHelper);
    if (!program || !helper) throw new Error("missing Rust result metadata");
    expect(helper.code.slice(program.start, program.end)).toBe(
      "if (globalThis.__krrActualBBoxTraceOverflow) throw new Error('native width getBBox trace overflow'); if (globalThis.__krrActualBBoxTraceFailure) throw new Error('native width getBBox snapshot failed: ' + globalThis.__krrActualBBoxTraceFailure); JSON.stringify({ calls: globalThis.__krrActualWidths, boxes: globalThis.__krrActualBBoxes, c4DescriptionRows: globalThis.__krrC4DescriptionRows, svg: globalThis.__krrRenderedSvg, probes: nativeWidthProbeResult() })",
    );
    expect(program.consumerRoute?.map(({ sourcePath }) => sourcePath)).toEqual(nativeRoute);
    expect(
      program.consumerRoute?.map(({ sourcePath, sourceSha256 }) => ({ sourcePath, sourceSha256 })),
    ).toEqual(
      nativeRoute.map((sourcePath) => {
        const source = nativeRaw.get(sourcePath);
        if (!source) throw new Error(`missing native route source: ${sourcePath}`);
        return { sourcePath, sourceSha256: source.sha256 };
      }),
    );
    expect(program.sourceSha256).toBe(helper.sha256);
    const metadata = unusedProgramMetadata(nativeContext.name, nativeOrigin.programs);
    expect(metadata.realm).toBe("Rust native-width test, shared V8 classic-script context");
    expect(metadata.externalProgramsUnmapped).not.toContain("options.mermaidJs");
    expect("executionVerified" in metadata && metadata.executionVerified).toBe(false);
    verifyUnusedSources(nativeRoot, nativeRaw);
  });

  const nativeWidthProgramMutations: readonly [
    string,
    (programs: readonly BrowserUnusedProgram[]) => BrowserUnusedProgram[],
  ][] = [
    ["missing bbox trace", (programs) => programs.filter((_, index) => index !== 1)],
    [
      "wrong bbox role",
      (programs) =>
        programs.map((program, index) =>
          index === 1 ? { ...program, role: "rust-result-literal" } : program,
        ),
    ],
    [
      "unexpected extra program",
      (programs) => {
        const first = programs[0];
        if (!first) throw new Error("missing native trace program");
        return [...programs, first];
      },
    ],
    [
      "changed bbox source path",
      (programs) =>
        programs.map((program, index) =>
          index === 1 ? { ...program, sourcePath: nativeTrace } : program,
        ),
    ],
    [
      "changed bbox consumer route",
      (programs) =>
        programs.map((program, index) =>
          index === 1 ? { ...program, consumerRoute: [] } : program,
        ),
    ],
  ];

  test.each(nativeWidthProgramMutations)("native width rejects %s metadata", (_label, mutate) => {
    const { nativeOrigin } = nativeWidthFixture();
    expect(() =>
      unusedProgramMetadata("rust-native-width-test-result", mutate(nativeOrigin.programs)),
    ).toThrow("unknown unused program realm");
  });
}
