import fs from "node:fs";
import path from "node:path";
import { DiagramTheme, type DiagramThemeName } from "./diagram_theme";
import { fileSha256 } from "./mermaid-pair-manifest";
import { neutralizePagePaint } from "./neutral-paint-page";
import type {
  NeutralRasterBatch,
  NeutralRasterInput,
  NeutralRasterRecord,
} from "./neutral-raster-contract";
import type { BrowserHandle, FontReadyDocument } from "./official-renderer-types";
import { assignStrictSvg, resizeSvgCapture } from "./raster-capture-observation";
import { digest, pngDimensions, writeNewFile } from "./raster-output-files";
import { rasterCaptureHtml } from "./rasterize-svg-dir";
import { waitForStrictSvgExternalImages } from "./strict-svg-external-images";

export async function renderBatch(
  inputs: NeutralRasterInput[],
  themeName: DiagramThemeName,
  browser: BrowserHandle,
  browserExecutablePath: string,
): Promise<NeutralRasterBatch> {
  const browserVersion = browser.version?.();
  if (browserVersion === undefined || browserVersion.trim() === "") {
    throw new Error("Neutral raster browser version is unavailable");
  }
  const records: NeutralRasterRecord[] = [];
  for (const input of inputs) {
    records.push(await renderOne(input, browser, themeName));
  }
  return {
    policy: "browser-neutral-paint-v2",
    browserVersion,
    browserExecutablePath,
    browserExecutableSha256: fileSha256(browserExecutablePath),
    viewport: { width: 1520, height: 845, deviceScaleFactor: 1 },
    records,
  };
}

async function renderOne(
  input: NeutralRasterInput,
  browser: BrowserHandle,
  themeName: DiagramThemeName,
): Promise<NeutralRasterRecord> {
  assertSourcePins(input);
  const page = await browser.newPage({
    viewport: { width: 1520, height: 845 },
    deviceScaleFactor: 1,
  });
  try {
    await page.setContent(rasterCaptureHtml(DiagramTheme.parse(themeName)), { waitUntil: "load" });
    await assignStrictSvg(page, input.svg);
    await resizeSvgCapture(page, true, "strictViewBox");
    await waitForStrictSvgExternalImages(page);
    await page.evaluate(() => (document as FontReadyDocument).fonts.ready);
    const neutral = await neutralizePagePaint(page);
    writeNewFile(input.outputSvgPath, neutral.svg);
    const png = await page.locator("#capture").screenshot({
      path: input.outputPngPath,
      omitBackground: false,
    });
    return makeRecord(
      input,
      neutral.graphicsElementCount,
      neutral.paintVisibility,
      neutral.svg,
      png,
    );
  } finally {
    await page.close();
  }
}

function makeRecord(
  input: NeutralRasterInput,
  graphicsElementCount: number,
  paintVisibility: string,
  neutralSvg: string,
  png: Buffer,
): NeutralRasterRecord {
  assertSourcePins(input);
  const size = pngDimensions(png);
  return {
    slug: input.slug,
    role: input.role,
    svgPath: path.resolve(input.svgPath),
    svgSha256: input.svgSha256,
    sourcePngPath: path.resolve(input.sourcePngPath),
    sourcePngSha256: input.sourcePngSha256,
    neutralSvgPath: path.resolve(input.outputSvgPath),
    neutralSvgSha256: digest(Buffer.from(neutralSvg)),
    neutralPngPath: path.resolve(input.outputPngPath),
    neutralPngSha256: digest(png),
    width: size.width,
    height: size.height,
    graphicsElementCount,
    paintVisibilitySha256: digest(Buffer.from(paintVisibility)),
  };
}

function assertSourcePins(input: NeutralRasterInput) {
  if (
    fs.lstatSync(input.svgPath).isSymbolicLink() ||
    fs.lstatSync(input.sourcePngPath).isSymbolicLink()
  ) {
    throw new Error(`Neutral raster source must not be a symlink: ${input.slug}/${input.role}`);
  }
  if (
    fileSha256(input.svgPath) !== input.svgSha256 ||
    fileSha256(input.sourcePngPath) !== input.sourcePngSha256
  ) {
    throw new Error(`Neutral raster source changed for ${input.slug}/${input.role}`);
  }
}
