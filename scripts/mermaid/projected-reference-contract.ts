export interface PaintProjectedReferenceInput {
  slug: string;
  officialSvgPath: string;
  officialSvg: string;
  officialSvgSha256: string;
  officialPngPath: string;
  officialPngSha256: string;
  candidateSvgPath: string;
  candidateSvg: string;
  candidateSvgSha256: string;
  candidatePngPath: string;
  candidatePngSha256: string;
  outputSvgPath: string;
  outputPngPath: string;
}

export interface PaintProjectedReferenceRecord {
  slug: string;
  officialSvgPath: string;
  officialSvgSha256: string;
  officialPngPath: string;
  officialPngSha256: string;
  candidateSvgPath: string;
  candidateSvgSha256: string;
  candidatePngPath: string;
  candidatePngSha256: string;
  projectedReferenceSvgPath: string;
  projectedReferenceSvgSha256: string;
  projectedReferencePngPath: string;
  projectedReferencePngSha256: string;
  width: number;
  height: number;
  candidateCaptureViewport: { width: number; height: number; deviceScaleFactor: 1 };
  officialCaptureViewport: { width: number; height: number; deviceScaleFactor: 1 };
  graphicsElementCount: number;
  officialPaintVisibilitySha256: string;
  paintVisibilitySha256: string;
}

export interface PaintProjectedReferenceBatch {
  policy: "browser-candidate-paint-projected-onto-official-geometry-raw-viewport-v2";
  browserVersion: string;
  browserExecutablePath: string;
  browserExecutableSha256: string;
  initialViewport: { width: number; height: number; deviceScaleFactor: 1 };
  records: PaintProjectedReferenceRecord[];
}
