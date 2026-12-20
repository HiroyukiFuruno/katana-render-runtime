export interface PaintElementSnapshot {
  localName: string;
  id: string;
  fill: string;
  stroke: string;
  color: string;
  stopColor: string;
  floodColor: string;
  lightingColor: string;
}

export interface CandidatePaintSnapshot {
  elements: PaintElementSnapshot[];
  visibility: string;
}

export type PaintProjectionPageRequest =
  { operation: "capture" } | { operation: "apply"; candidate: CandidatePaintSnapshot };

export type PaintProjectionPageResult =
  CandidatePaintSnapshot | { svg: string; graphicsElementCount: number; paintVisibility: string };

export interface CandidatePaintCapture {
  paint: CandidatePaintSnapshot;
  viewport: { width: number; height: number; deviceScaleFactor: 1 };
}
