import { expect, test } from "bun:test";
import {
  BrowserUnusedOrigin,
  inspectSharedSvgCaptureProgram,
  sharedSvgCaptureRoute,
} from "./runtime-unused-origin";
import {
  liveSharedSvgRoute,
  sizingOrigin,
  sizingProgram,
  sizingRaw,
} from "./unused-sizing-fixture";
import { diagnosticAt } from "./unused-source-fixture";

export function unusedSizingMappingTests(): void {
  test.each([0, 1, 2, 3])(
    "shared sizing ignores forged extra raw path on route %s",
    (routeIndex) => {
      const binding = sharedSvgCaptureRoute[routeIndex];
      if (!binding) throw new Error("missing shared sizing route");
      const source = sizingRaw.get(binding.sourcePath);
      if (!source) throw new Error("missing shared sizing raw source");
      const forgedPath = "forged.js";
      const poisoned = { ...source, sourcePath: forgedPath };
      const raw = new Map(sizingRaw);
      raw.set(binding.sourcePath, poisoned);
      raw.set(forgedPath, poisoned);

      const program = inspectSharedSvgCaptureProgram(raw);
      const helperRoute = liveSharedSvgRoute(sizingRaw)[2];
      if (!helperRoute) throw new Error("missing shared sizing helper route");
      expect(program.sourcePath).toBe(sharedSvgCaptureRoute[2].sourcePath);
      expect(program.sourceSha256).toBe(helperRoute.sourceSha256);
      expect(program.consumerRoute).toEqual(liveSharedSvgRoute(sizingRaw));
      expect(
        program.captureCallers?.map(({ sourcePath, sourceSha256 }) => ({
          sourcePath,
          sourceSha256,
        })),
      ).toEqual(
        liveSharedSvgRoute(sizingRaw)
          .slice(0, 2)
          .map(({ sourcePath, sourceSha256 }) => ({
            sourcePath,
            sourceSha256,
          })),
      );

      const origin = new BrowserUnusedOrigin(
        sizingOrigin.assembled,
        sizingOrigin.map,
        [program],
        raw,
        "shared-svg-capture",
      );
      const marker = "dimensionAt";
      const start = origin.assembled.indexOf(marker);
      expect(
        origin.resolve(diagnosticAt(origin.assembled, start, marker.length), "assembled")
          .sourcePath,
      ).toBe(sharedSvgCaptureRoute[2].sourcePath);
    },
  );

  test.each([0, 1, 2, 3])("shared sizing rejects forged raw SHA on route %s", (routeIndex) => {
    const binding = sharedSvgCaptureRoute[routeIndex];
    if (!binding) throw new Error("missing shared sizing route");
    const source = sizingRaw.get(binding.sourcePath);
    if (!source) throw new Error("missing shared sizing raw source");
    const raw = new Map(sizingRaw);
    raw.set(binding.sourcePath, { ...source, sha256: "f".repeat(64) });
    expect(() => inspectSharedSvgCaptureProgram(raw)).toThrow();
  });

  test("shared sizing explicitly selects canonical code/hash despite unknown raw properties", () => {
    const binding = sharedSvgCaptureRoute[2];
    if (!binding) throw new Error("missing shared sizing callback route");
    const source = sizingRaw.get(binding.sourcePath);
    if (!source) throw new Error("missing shared sizing callback source");
    const raw = new Map(sizingRaw);
    const withUnknownExtra = {
      ...source,
      diagnostics: { sourcePath: "forged.js", sourceSha256: "f".repeat(64) },
    };
    raw.set(binding.sourcePath, withUnknownExtra);
    const program = inspectSharedSvgCaptureProgram(raw);
    const helperRoute = liveSharedSvgRoute(sizingRaw)[2];
    if (!helperRoute) throw new Error("missing shared sizing helper route");
    expect(program.sourcePath).toBe(binding.sourcePath);
    expect(program.sourceSha256).toBe(helperRoute.sourceSha256);
    expect(program.runtimeAstSha256).toBe(sizingProgram.runtimeAstSha256);
  });
}
