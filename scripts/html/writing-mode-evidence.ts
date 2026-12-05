export type WritingMode = "vertical-rl" | "vertical-lr";
export type ColumnDirection = "rtl" | "ltr";

export type WritingModeBox = { x: number; y: number; width: number; height: number };
export type WritingModeOracle = { root: WritingModeBox; elements: Record<string, WritingModeBox> };
export type WritingModeEvidenceExpectation = {
  sourceSha256: string;
  binarySha256: string;
  currentBinarySha256: string;
  executionNonce: string;
  viewport: { width: number; height: number; scale: number };
  elementIds: readonly string[];
  writingMode: WritingMode;
  columnDirection: ColumnDirection;
};

export function verifyWritingModeEvidence(
  raw: unknown,
  chromeOracle: WritingModeOracle,
  expected: WritingModeEvidenceExpectation,
): void {
  const report = parseReport(raw);
  assertIdentity(report, expected);
  assertViewport(report.viewport, expected.viewport);
  assertBox(report.root, chromeOracle.root, 1, "root");
  assertElements(report.elements, chromeOracle.elements, expected.elementIds, 3);
  assertColumnProgression(report.elements, expected);
}

type WritingModeReport = {
  schema: string;
  sourceSha256: string;
  binarySha256: string;
  executionNonce: string;
  viewport: { width: number; height: number; scale: number };
  root: WritingModeBox;
  elements: Record<string, WritingModeBox>;
};

function parseReport(raw: unknown): WritingModeReport {
  if (!isRecord(raw) || raw.schema !== "krr-html-writing-mode-geometry-v1")
    throw new Error("writing-mode evidence schema is not supported");
  if (
    typeof raw.sourceSha256 !== "string" ||
    typeof raw.binarySha256 !== "string" ||
    typeof raw.executionNonce !== "string" ||
    !isViewport(raw.viewport) ||
    !isBox(raw.root) ||
    !isBoxMap(raw.elements)
  )
    throw new Error("writing-mode evidence fields are incomplete");
  return {
    schema: raw.schema,
    sourceSha256: raw.sourceSha256,
    binarySha256: raw.binarySha256,
    executionNonce: raw.executionNonce,
    viewport: raw.viewport,
    root: raw.root,
    elements: raw.elements,
  };
}

function assertIdentity(report: WritingModeReport, expected: WritingModeEvidenceExpectation): void {
  if (!expected.executionNonce || report.executionNonce !== expected.executionNonce)
    throw new Error("writing-mode evidence execution nonce differs");
  if (report.sourceSha256 !== expected.sourceSha256)
    throw new Error("writing-mode evidence source SHA differs");
  if (report.binarySha256 !== expected.binarySha256)
    throw new Error("writing-mode evidence binary SHA differs");
  if (report.binarySha256 !== expected.currentBinarySha256)
    throw new Error("writing-mode evidence is not bound to the current binary");
}

function assertViewport(
  actual: WritingModeReport["viewport"],
  expected: WritingModeEvidenceExpectation["viewport"],
): void {
  if (
    actual.width !== expected.width ||
    actual.height !== expected.height ||
    actual.scale !== expected.scale
  )
    throw new Error("writing-mode evidence viewport differs");
}

function assertElements(
  actual: Record<string, WritingModeBox>,
  oracle: Record<string, WritingModeBox>,
  expectedIds: readonly string[],
  tolerance: number,
): void {
  if (JSON.stringify(Object.keys(actual)) !== JSON.stringify(expectedIds))
    throw new Error("writing-mode evidence element IDs differ");
  for (const id of expectedIds) {
    const actualBox = actual[id];
    const oracleBox = oracle[id];
    if (!actualBox || !oracleBox)
      throw new Error(`writing-mode evidence element is missing: ${id}`);
    assertBox(actualBox, oracleBox, tolerance, `element ${id}`);
  }
}

function assertColumnProgression(
  elements: Record<string, WritingModeBox>,
  expected: WritingModeEvidenceExpectation,
): void {
  const expectedDirection = expected.writingMode === "vertical-rl" ? "rtl" : "ltr";
  if (expected.columnDirection !== expectedDirection)
    throw new Error("writing-mode and column direction disagree");
  const [firstId, secondId, ...rest] = expected.elementIds;
  const first = firstId ? elements[firstId] : undefined;
  const second = secondId ? elements[secondId] : undefined;
  const nextColumnId = rest.find((id) => {
    const candidate = elements[id];
    return first && candidate && Math.abs(candidate.x - first.x) > 1;
  });
  const nextColumn = nextColumnId ? elements[nextColumnId] : undefined;
  if (!(first && second && nextColumn)) throw new Error("writing-mode geometry has too few boxes");
  if (Math.abs(second.x - first.x) > 1 || second.y <= first.y)
    throw new Error("writing-mode inline progression is invalid");
  if (Math.abs(nextColumn.y - first.y) > 3)
    throw new Error("writing-mode column baseline is invalid");
  if (expected.columnDirection === "rtl" && nextColumn.x >= first.x)
    throw new Error("vertical-rl column progression is invalid");
  if (expected.columnDirection === "ltr" && nextColumn.x <= first.x)
    throw new Error("vertical-lr column progression is invalid");
}

function assertBox(
  actual: WritingModeBox,
  reference: WritingModeBox,
  tolerance: number,
  label: string,
): void {
  if (!isBox(actual) || !isBox(reference))
    throw new Error(`invalid writing-mode geometry: ${label}`);
  for (const key of ["x", "y", "width", "height"] as const) {
    if (Math.abs(actual[key] - reference[key]) > tolerance)
      throw new Error(`writing-mode geometry differs: ${label}/${key}`);
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isBox(value: unknown): value is WritingModeBox {
  if (!isRecord(value)) return false;
  const { x, y, width, height } = value;
  return (
    typeof width === "number" &&
    typeof height === "number" &&
    width > 0 &&
    height > 0 &&
    [x, y, width, height].every(Number.isFinite)
  );
}

function isBoxMap(value: unknown): value is Record<string, WritingModeBox> {
  return isRecord(value) && Object.values(value).every(isBox);
}

function isViewport(value: unknown): value is WritingModeReport["viewport"] {
  return (
    isRecord(value) &&
    typeof value.width === "number" &&
    typeof value.height === "number" &&
    typeof value.scale === "number" &&
    Number.isFinite(value.width) &&
    Number.isFinite(value.height) &&
    Number.isFinite(value.scale)
  );
}
