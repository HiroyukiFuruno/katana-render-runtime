import type { DiagramThemeName } from "./diagram_theme";
import { assertFreshDirectory } from "./neutral-output-directory";
import { renderBatch } from "./neutral-raster-batch";
import type { NeutralRasterBatch, NeutralRasterInput } from "./neutral-raster-contract";
import { PlaywrightLoader } from "./official-renderer";
import { renderPaintProjectedBatch } from "./projected-paint-batch";
import type {
  PaintProjectedReferenceBatch,
  PaintProjectedReferenceInput,
} from "./projected-reference-contract";
import { assertFreshPaintProjectedDirectory } from "./projected-reference-record";
import { launchHeadlessBrowser } from "./raster-browser-launcher";

export async function rasterizeNeutralSvgBatch(
  inputs: NeutralRasterInput[],
  outputDirectory: string,
  themeName: DiagramThemeName,
): Promise<NeutralRasterBatch> {
  assertFreshDirectory(outputDirectory, inputs);
  const playwright = await new PlaywrightLoader().load();
  const session = await launchHeadlessBrowser(playwright.chromium);
  try {
    return await renderBatch(inputs, themeName, session.browser, session.executablePath);
  } finally {
    await session.close();
  }
}

export async function rasterizePaintProjectedReferenceBatch(
  inputs: PaintProjectedReferenceInput[],
  outputDirectory: string,
  themeName: DiagramThemeName,
): Promise<PaintProjectedReferenceBatch> {
  assertFreshPaintProjectedDirectory(outputDirectory, inputs);
  const playwright = await new PlaywrightLoader().load();
  const session = await launchHeadlessBrowser(playwright.chromium);
  try {
    return await renderPaintProjectedBatch(
      inputs,
      themeName,
      session.browser,
      session.executablePath,
    );
  } finally {
    await session.close();
  }
}

export type {
  NeutralRasterBatch,
  NeutralRasterInput,
  NeutralRasterRecord,
} from "./neutral-raster-contract";
export type {
  PaintProjectedReferenceBatch,
  PaintProjectedReferenceInput,
  PaintProjectedReferenceRecord,
} from "./projected-reference-contract";
