import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { sharedSvgCaptureUnusedContext, verifyUnusedSources } from "./runtime-unused-contexts";
import {
  BrowserUnusedOrigin,
  inspectSharedSvgCaptureProgram,
  sharedSvgCaptureRoute,
  sharedSvgProgramSchema,
} from "./runtime-unused-origin";
import { sizingOrigin, sizingProgram, sizingRaw, sizingRoot } from "./unused-sizing-fixture";
import { diagnosticAt } from "./unused-source-fixture";

export function unusedSizingContractTests(): void {
  test.each(sharedSvgCaptureRoute)(
    "shared sizing rejects changed/missing physical $sourcePath",
    (binding) => {
      const file = path.join(sizingRoot, binding.sourcePath),
        before = fs.readFileSync(file);
      try {
        fs.writeFileSync(file, `${before.toString()}\n// consumer drift`);
        if (
          binding.sourcePath === sharedSvgCaptureRoute[1].sourcePath ||
          binding.sourcePath === sharedSvgCaptureRoute[3].sourcePath
        ) {
          expect(() => sharedSvgCaptureUnusedContext(sizingRoot, new Map())).not.toThrow();
        } else {
          expect(() => sharedSvgCaptureUnusedContext(sizingRoot, new Map())).toThrow();
        }
        expect(() => verifyUnusedSources(sizingRoot, sizingRaw)).toThrow();
      } finally {
        fs.writeFileSync(file, before);
      }
      const missing = new Map(sizingRaw);
      missing.delete(binding.sourcePath);
      expect(() => inspectSharedSvgCaptureProgram(missing)).toThrow();
    },
  );

  test.each([
    "caller-mode",
    "caller-hash",
    "caller-range",
    "caller-order",
    "runtime-hash",
    "call-hash",
    "route",
    "data",
    "range",
  ])("Origin recomputes shared sizing provenance and rejects %s", (kind) => {
    const changed = mutatedSizingProgram(kind);
    expect(
      () =>
        new BrowserUnusedOrigin(
          sizingOrigin.assembled,
          sizingOrigin.map,
          [changed],
          sizingRaw,
          "shared-svg-capture",
        ),
    ).toThrow();
  });

  test.each([
    "key-order",
    "key-order-forged",
    "missing-metadata",
    "map-gap",
    "map-content",
    "generated",
    "realm",
  ])("shared sizing handles %s without trusting metadata or generated spans", (kind) => {
    const changed = { ...sizingProgram };
    const reordered = Object.fromEntries(Object.entries(changed).reverse());
    const parsed = sharedSvgProgramSchema.parse(reordered);
    if (kind === "key-order-forged") parsed.runtimeAstSha256 = "0".repeat(64);
    if (kind === "missing-metadata") Reflect.deleteProperty(parsed, "captureCallers");
    let map = sizingOrigin.map;
    if (kind === "map-gap" || kind === "map-content") {
      const value = z
        .object({ mappings: z.string(), sourcesContent: z.array(z.string()) })
        .passthrough()
        .parse(JSON.parse(map));
      if (kind === "map-gap") value.mappings = "";
      else value.sourcesContent[0] = "changed physical input";
      map = JSON.stringify(value);
    }
    const construct = () => {
      const origin = new BrowserUnusedOrigin(
        sizingOrigin.assembled,
        map,
        [parsed],
        sizingRaw,
        kind === "realm" ? "browser" : "shared-svg-capture",
      );
      const at = kind === "generated" ? 0 : origin.assembled.indexOf("dimensionAt");
      return origin.resolve(
        diagnosticAt(origin.assembled, at, kind === "generated" ? 1 : 11),
        "assembled",
      );
    };
    if (kind === "key-order")
      expect(construct().sourcePath).toBe(sharedSvgCaptureRoute[2].sourcePath);
    else expect(construct).toThrow();
  });
}

function mutatedSizingProgram(kind: string) {
  const actualCallers = sizingProgram.captureCallers;
  if (!actualCallers) throw new Error("missing actual sizing callers");
  const changed = {
    ...sizingProgram,
    captureCallers: actualCallers.map((caller) => ({ ...caller })),
  };
  const callers = changed.captureCallers;
  if (!callers[0]) throw new Error("missing actual sizing caller metadata");
  if (kind === "caller-mode") callers[0].mode = "strictViewBox";
  if (kind === "caller-hash") callers[0].callAstSha256 = "0".repeat(64);
  if (kind === "caller-range") callers[0].start++;
  if (kind === "caller-order") callers.reverse();
  if (kind === "runtime-hash") changed.runtimeAstSha256 = "0".repeat(64);
  if (kind === "call-hash") changed.callAstSha256 = "0".repeat(64);
  if (kind === "route") changed.consumerRoute = [];
  if (kind === "data") changed.data = "{ mode, strict }";
  if (kind === "range") changed.start++;
  return changed;
}
