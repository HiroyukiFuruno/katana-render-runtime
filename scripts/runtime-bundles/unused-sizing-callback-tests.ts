import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { sharedSvgCaptureUnusedContext } from "./runtime-unused-contexts";
import {
  inspectSharedSvgCaptureCallback,
  inspectSharedSvgCaptureCallers,
  physicalUnusedSource,
  sharedSvgCaptureRoute,
} from "./runtime-unused-origin";
import { replaceNodeFunctionSource } from "./unused-function-fixture";
import { sizingHelper, sizingRaw, sizingRoot } from "./unused-sizing-fixture";

export function unusedSizingCallbackTests(): void {
  test.each([
    "missing-export",
    "alias-receiver",
    "shadow",
    "reassign",
    "update",
    "fake-Pick",
    "fake-PageHandle",
    "computed",
    "closure",
    "data-order",
    "unknown-callee",
    "exported-callback",
    "shadow-callback",
  ])(
    "actual sizing inspector rejects %s callback binding drift before physical admission",
    (kind) => {
      const code = mutatedSizingCallback(kind);
      expect(code).not.toBe(sizingHelper.code);
      expect(() => inspectSharedSvgCaptureCallback(code)).toThrow();
    },
  );

  const sharedSvgSelectedSourceDrifts = [
    [
      sharedSvgCaptureRoute[1],
      "baseHtml selected method",
      "  private baseHtml() {",
      "  private baseHtml(changed: boolean) {",
    ],
    [
      sharedSvgCaptureRoute[1],
      "rasterCaptureHtml selected function",
      "export function rasterCaptureHtml(theme: DiagramTheme): string {",
      "export function rasterCaptureHtml(theme: unknown): string {",
    ],
    [
      sharedSvgCaptureRoute[3],
      "BrowserLauncher selected ABI",
      "launch(options: { headless: boolean }): Promise<BrowserHandle>;",
      "launch(options: { headless: number }): Promise<BrowserHandle>;",
    ],
  ] as const;

  test.each(sharedSvgSelectedSourceDrifts)(
    "shared sizing rejects changed %s selected source span",
    (binding, _kind, beforeText, afterText) => {
      const file = path.join(sizingRoot, binding.sourcePath);
      const before = fs.readFileSync(file);
      try {
        const changed = replaceNodeFunctionSource(before.toString(), beforeText, afterText);
        expect(changed).not.toBe(before.toString());
        fs.writeFileSync(file, changed);
        expect(() => sharedSvgCaptureUnusedContext(sizingRoot, new Map())).toThrow();
      } finally {
        fs.writeFileSync(file, before);
      }
    },
  );

  test.each(["import", "callee-shadow", "reassign-import", "mode", "strict", "PageHandle"])(
    "actual sizing caller inspector rejects %s import/facade drift",
    (kind) => {
      const official = sizingRaw.get(sharedSvgCaptureRoute[0].sourcePath),
        raster = sizingRaw.get(sharedSvgCaptureRoute[1].sourcePath);
      if (!official || !raster) throw new Error("missing sizing actual callers");
      let code = official.code;
      if (kind === "import")
        code = code.replace('from "./raster-capture-observation"', 'from "./other-helper"');
      if (kind === "callee-shadow")
        code = code.replace(
          'return resizeSvgCapture(page, strict, "officialFallback");',
          'const resizeSvgCapture = () => {}; return resizeSvgCapture(page, strict, "officialFallback");',
        );
      if (kind === "reassign-import")
        code = code.replace(
          'return resizeSvgCapture(page, strict, "officialFallback");',
          'resizeSvgCapture = null; return resizeSvgCapture(page, strict, "officialFallback");',
        );
      if (kind === "mode")
        code = code.replace('page, strict, "officialFallback"', 'page, strict, "strictViewBox"');
      if (kind === "strict")
        code = code.replace('page, strict, "officialFallback"', 'page, false, "officialFallback"');
      if (kind === "PageHandle")
        code = code.replace("resizeCapture(page: PageHandle", "resizeCapture(page: unknown");
      expect(() =>
        inspectSharedSvgCaptureCallers(physicalUnusedSource(Buffer.from(code)), raster),
      ).toThrow();
    },
  );
}

function mutatedSizingCallback(kind: string): string {
  let code = sizingHelper.code;
  if (kind === "missing-export")
    code = code.replace(
      "export async function resizeSvgCapture",
      "async function resizeSvgCapture",
    );
  if (kind === "alias-receiver")
    code = code.replace(
      "  await page.evaluate(",
      "  const receiver = page; await receiver.evaluate(",
    );
  if (kind === "shadow")
    code = code
      .replace("  await page.evaluate(", "  { const page = null; await page.evaluate(")
      .replace("rawSvg: null });", "rawSvg: null }); }");
  if (kind === "reassign")
    code = code.replace("  await page.evaluate(", "  page = page; await page.evaluate(");
  if (kind === "update")
    code = code.replace("  await page.evaluate(", "  page++; await page.evaluate(");
  if (kind === "fake-Pick")
    code = code.replace(
      "export type SvgCaptureSizingMode",
      "type Pick<T, K> = T; export type SvgCaptureSizingMode",
    );
  if (kind === "fake-PageHandle")
    code = code.replace(
      'import type { PageHandle } from "./official-renderer-types";',
      "type PageHandle = unknown;",
    );
  if (kind === "computed")
    code = code.replace(
      "  await page.evaluate(sizeSvgCapture,",
      '  await page["evaluate"](sizeSvgCapture,',
    );
  if (kind === "closure") code = code.replace("Math.ceil(", "hostDocument.ceil(");
  if (kind === "data-order")
    code = code.replace("{ strict, mode, rawSvg: null }", "{ mode, strict, rawSvg: null }");
  if (kind === "unknown-callee")
    code = code.replace("page.evaluate(sizeSvgCapture,", "page.evaluate(otherCapture,");
  if (kind === "exported-callback")
    code = code.replace("function sizeSvgCapture(", "export function sizeSvgCapture(");
  if (kind === "shadow-callback")
    code = code.replace(
      "  await page.evaluate(sizeSvgCapture,",
      "  const sizeSvgCapture = () => 0; await page.evaluate(sizeSvgCapture,",
    );
  return code;
}
