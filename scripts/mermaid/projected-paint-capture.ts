import { DiagramTheme, type DiagramThemeName } from "./diagram_theme";
import type { BrowserHandle, FontReadyDocument, PageHandle } from "./official-renderer-types";
import type { CandidatePaintCapture, CandidatePaintSnapshot } from "./paint-operation-contract";
import { paintProjectionPageOperation } from "./projected-paint-page";
import type {
  PaintProjectedReferenceInput,
  PaintProjectedReferenceRecord,
} from "./projected-reference-contract";
import { makePaintProjectedRecord } from "./projected-reference-record";
import {
  assignStrictSvg,
  prepareStrictSvgCapture,
  resizeSvgCapture,
} from "./raster-capture-observation";
import { writeNewFile } from "./raster-output-files";
import { rasterCaptureHtml } from "./rasterize-svg-dir";
import { waitForStrictSvgExternalImages } from "./strict-svg-external-images";

export async function captureCandidatePaintOnPage(
  input: PaintProjectedReferenceInput,
  browser: BrowserHandle,
  themeName: DiagramThemeName,
): Promise<CandidatePaintCapture> {
  const page = await browser.newPage({
    viewport: { width: 1520, height: 845 },
    deviceScaleFactor: 1,
  });
  try {
    await page.setContent(rasterCaptureHtml(DiagramTheme.parse(themeName)), { waitUntil: "load" });
    const viewport = await prepareStrictSvgCapture(page, input.candidateSvg);
    await assignStrictSvg(page, input.candidateSvg);
    await resizeSvgCapture(page, true, "strictViewBox");
    await waitForStrictSvgExternalImages(page);
    await page.evaluate(() => (document as FontReadyDocument).fonts.ready);
    return {
      paint: await captureComputedPaint(page),
      viewport: { ...viewport, deviceScaleFactor: 1 },
    };
  } finally {
    await page.close();
  }
}

export async function projectCandidatePaintOnOfficialPage(
  input: PaintProjectedReferenceInput,
  browser: BrowserHandle,
  themeName: DiagramThemeName,
  candidateCapture: CandidatePaintCapture,
): Promise<PaintProjectedReferenceRecord> {
  const page = await browser.newPage({
    viewport: { width: 1520, height: 845 },
    deviceScaleFactor: 1,
  });
  try {
    await page.setContent(rasterCaptureHtml(DiagramTheme.parse(themeName)), { waitUntil: "load" });
    const viewport = await prepareStrictSvgCapture(page, input.officialSvg);
    await assignStrictSvg(page, input.officialSvg);
    await resizeSvgCapture(page, true, "strictViewBox");
    await waitForStrictSvgExternalImages(page);
    await page.evaluate(() => (document as FontReadyDocument).fonts.ready);
    const officialPaintVisibility = (await captureComputedPaint(page)).visibility,
      projection = await applyComputedPaint(page, candidateCapture.paint);
    writeNewFile(input.outputSvgPath, projection.svg);
    const png = await page.locator("#capture").screenshot({
      path: input.outputPngPath,
      omitBackground: false,
    });
    return makePaintProjectedRecord(
      input,
      projection,
      officialPaintVisibility,
      png,
      candidateCapture.viewport,
      { ...viewport, deviceScaleFactor: 1 },
    );
  } finally {
    await page.close();
  }
}

async function captureComputedPaint(page: PageHandle): Promise<CandidatePaintSnapshot> {
  const result = await page.evaluate(paintProjectionPageOperation, { operation: "capture" });
  if ("elements" in result) return result;
  throw new Error("Paint projection capture returned an apply result");
}

async function applyComputedPaint(
  page: PageHandle,
  candidate: CandidatePaintSnapshot,
): Promise<{ svg: string; graphicsElementCount: number; paintVisibility: string }> {
  const result = await page.evaluate(paintProjectionPageOperation, {
    operation: "apply",
    candidate,
  });
  if ("svg" in result) return result;
  throw new Error("Paint projection apply returned a capture result");
}
