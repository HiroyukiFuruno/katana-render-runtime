import type { DiagramThemeName } from "./diagram_theme";
import { fileSha256 } from "./mermaid-pair-manifest";
import type { BrowserHandle } from "./official-renderer-types";
import {
  captureCandidatePaintOnPage,
  projectCandidatePaintOnOfficialPage,
} from "./projected-paint-capture";
import type {
  PaintProjectedReferenceBatch,
  PaintProjectedReferenceInput,
  PaintProjectedReferenceRecord,
} from "./projected-reference-contract";
import { assertPaintProjectedSourcePins } from "./projected-reference-record";

export async function renderPaintProjectedBatch(
  inputs: PaintProjectedReferenceInput[],
  themeName: DiagramThemeName,
  browser: BrowserHandle,
  browserExecutablePath: string,
): Promise<PaintProjectedReferenceBatch> {
  const browserVersion = browser.version?.();
  if (browserVersion === undefined || browserVersion.trim() === "") {
    throw new Error("Paint projected reference browser version is unavailable");
  }
  const records: PaintProjectedReferenceRecord[] = [];
  const MAX_PARALLEL_INPUTS = 2;
  for (let index = 0; index < inputs.length; index += MAX_PARALLEL_INPUTS) {
    const results = await Promise.allSettled(
      inputs
        .slice(index, index + MAX_PARALLEL_INPUTS)
        .map((input) => renderPaintProjectedOne(input, browser, themeName)),
    );
    const failures = results.flatMap((result) =>
      result.status === "rejected" ? [result.reason] : [],
    );
    if (failures.length > 1) throw new AggregateError(failures, "Paint projection batch failed");
    if (failures.length === 1) throw failures[0];
    for (const result of results) {
      if (result.status === "fulfilled") records.push(result.value);
    }
  }
  return {
    policy: "browser-candidate-paint-projected-onto-official-geometry-raw-viewport-v2",
    browserVersion,
    browserExecutablePath,
    browserExecutableSha256: fileSha256(browserExecutablePath),
    initialViewport: { width: 1520, height: 845, deviceScaleFactor: 1 },
    records,
  };
}

async function renderPaintProjectedOne(
  input: PaintProjectedReferenceInput,
  browser: BrowserHandle,
  themeName: DiagramThemeName,
): Promise<PaintProjectedReferenceRecord> {
  assertPaintProjectedSourcePins(input);
  const candidateCapture = await captureCandidatePaintOnPage(input, browser, themeName);
  return await projectCandidatePaintOnOfficialPage(input, browser, themeName, candidateCapture);
}
