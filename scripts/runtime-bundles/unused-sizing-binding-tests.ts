import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { unusedProgramMetadata } from "./runtime-unused-check";
import { sharedSvgCaptureUnusedContext, verifyUnusedSources } from "./runtime-unused-contexts";
import {
  BrowserUnusedOrigin,
  eraseCallbackTypes,
  inspectSharedSvgCaptureCallback,
  physicalUnusedSource,
  sharedSvgCaptureRoute,
} from "./runtime-unused-origin";
import { browserPrograms } from "./unused-browser-fixture";
import {
  liveSharedSvgRoute,
  sizingContext,
  sizingHelper,
  sizingOrigin,
  sizingProgram,
  sizingRaw,
  sizingRoot,
} from "./unused-sizing-fixture";
import { diagnosticAt } from "./unused-source-fixture";

export function unusedSizingBindingTests(): void {
  test("shared sizing binds one real exported callback to both actual mode callers and Page ABI", () => {
    expect(sizingOrigin.programs).toHaveLength(1);
    const liveRoute = liveSharedSvgRoute(sizingRaw);
    expect(sizingProgram.consumerRoute).toEqual(liveRoute);
    expect(sizingProgram.captureCallers?.map((caller) => caller.mode)).toEqual([
      "officialFallback",
      "strictViewBox",
    ]);
    expect(sizingProgram.captureCallers?.map((caller) => caller.strictSource)).toEqual([
      "strict",
      'this.options.referenceMode === "strictVendorOriginal"',
    ]);
    expect(sizingProgram.data).toBe("{ strict, mode, rawSvg: null }");
    expect(sizingProgram.mode).toBe("shared-svg-capture");
    const metadata = unusedProgramMetadata(sizingContext.name, sizingOrigin.programs);
    expect("executionVerified" in metadata && metadata.executionVerified).toBe(false);
    expect("fullSourceClosure" in metadata && metadata.fullSourceClosure).toBe(false);
    expect(sizingContext.codeBytesEqual).toBe(false);
    expect(sizingOrigin.coverage("assembled")[0]?.sourceClosureComplete).toBe(false);
    expect(
      browserPrograms.filter((program) => program.role === "callback").length +
        sizingOrigin.programs.length,
    ).toBe(8);
    verifyUnusedSources(sizingRoot, sizingRaw);
  });

  test.each([sharedSvgCaptureRoute[1], sharedSvgCaptureRoute[3]])(
    "shared sizing accepts unrelated suffix changes while retaining live hash for %s",
    ({ sourcePath }) => {
      const file = path.join(sizingRoot, sourcePath);
      const before = fs.readFileSync(file);
      try {
        fs.writeFileSync(file, Buffer.concat([before, Buffer.from("\n// unrelated suffix\n")]));
        const raw = new Map<string, ReturnType<typeof physicalUnusedSource>>();
        const context = sharedSvgCaptureUnusedContext(sizingRoot, raw);
        const origin = context.origin;
        if (!(origin instanceof BrowserUnusedOrigin))
          throw new Error("missing shared sizing origin");
        const program = origin.programs[0];
        const source = raw.get(sourcePath);
        if (!program || !source) throw new Error("missing live shared sizing provenance");
        const expectedRoute = liveSharedSvgRoute(raw);
        const expectedSource = expectedRoute.find((entry) => entry.sourcePath === sourcePath);
        if (!expectedSource) throw new Error("missing shared sizing route entry");
        expect(program.consumerRoute).toEqual(expectedRoute);
        expect(
          program.consumerRoute?.find((entry) => entry.sourcePath === sourcePath)?.sourceSha256,
        ).toBe(physicalUnusedSource(fs.readFileSync(file)).sha256);
        expect(source.sha256).toBe(expectedSource.sourceSha256);
      } finally {
        fs.writeFileSync(file, before);
      }
    },
  );

  test.each(["dimensionAt", "getBoundingClientRect", "strict", "mode"])(
    "shared callback maps full actual %s span",
    (marker) => {
      const code = sizingOrigin.assembled,
        start = code.indexOf(marker);
      const mapped = sizingOrigin.resolve(diagnosticAt(code, start, marker.length), "assembled");
      expect(mapped.sourcePath).toBe(sharedSvgCaptureRoute[2].sourcePath);
      expect(sizingHelper.code.slice(mapped.start, mapped.end)).toBe(marker);
      expect(() =>
        sizingOrigin.resolve(diagnosticAt(code, start, marker.length), "normalized"),
      ).toThrow();
    },
  );

  test("shared sizing callback erases nested parameter and return annotations", () => {
    const inspected = inspectSharedSvgCaptureCallback(sizingHelper.code);
    expect(inspected.data).toBe("{ strict, mode, rawSvg: null }");
    for (const [index, range] of inspected.removals.entries()) {
      const previous = inspected.removals[index - 1];
      if (previous) expect(range.start).toBeGreaterThanOrEqual(previous.end);
    }
  });

  test("callback type erasure still rejects partial overlap", () => {
    const code = "function capture() { return 1; }";
    expect(() =>
      eraseCallbackTypes(code, 0, code.length, [
        { start: 10, end: 18 },
        { start: 15, end: 21 },
      ]),
    ).toThrow("overlapping/unknown callback type erasure");
  });
}
