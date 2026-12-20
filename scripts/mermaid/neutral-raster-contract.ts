export interface NeutralRasterInput {
  slug: string;
  role: "official" | "candidate";
  svgPath: string;
  svg: string;
  svgSha256: string;
  sourcePngPath: string;
  sourcePngSha256: string;
  outputSvgPath: string;
  outputPngPath: string;
}

export interface NeutralRasterRecord {
  slug: string;
  role: "official" | "candidate";
  svgPath: string;
  svgSha256: string;
  sourcePngPath: string;
  sourcePngSha256: string;
  neutralSvgPath: string;
  neutralSvgSha256: string;
  neutralPngPath: string;
  neutralPngSha256: string;
  width: number;
  height: number;
  graphicsElementCount: number;
  paintVisibilitySha256: string;
}

export interface NeutralRasterBatch {
  policy: "browser-neutral-paint-v2";
  browserVersion: string;
  browserExecutablePath: string;
  browserExecutableSha256: string;
  viewport: { width: number; height: number; deviceScaleFactor: number };
  records: NeutralRasterRecord[];
}
