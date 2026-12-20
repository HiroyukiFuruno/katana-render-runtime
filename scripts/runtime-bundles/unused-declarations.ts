import path from "node:path";
import { parseSync } from "@swc/core";
import { type RuntimeUnusedContext, readUnusedPhysicalSource } from "./runtime-unused-contexts";
import {
  astObject,
  astSpan,
  browserAstNodes,
  unusedDiagnosticSchema,
} from "./runtime-unused-origin";
import {
  type inspectSharedUnusedSemantics,
  type SharedUnusedSemanticManifest,
  semanticContextPin,
  sharedUnusedSemanticPoint,
} from "./runtime-unused-semantic-adapter";
import { Lines } from "./runtime-unused-source-map";

import { type StandardUnusedRawRun, standardRawSchema } from "./unused-raw-schema";

type GateCandidate = SharedUnusedSemanticManifest["candidates"][number];
type GateBinding = GateCandidate["bindings"][number];
export type GateRow = {
  diagnosticIndex: number;
  diagnostic: unknown;
  candidate: GateCandidate | null;
  status: "resolved" | "declaration-only" | "unknown" | "other-diagnostic";
  reasons: string[];
  proofs: ReturnType<typeof inspectSharedUnusedSemantics>["dispositions"][number][];
};
export function gateCandidate(
  root: string,
  diagnostic: unknown,
  index: number,
  run: StandardUnusedRawRun,
): GateRow {
  const full = standardRawSchema.shape.diagnostics.element.parse(diagnostic),
    row: GateRow = {
      diagnosticIndex: index,
      diagnostic,
      candidate: null,
      status: "other-diagnostic",
      reasons: [],
      proofs: [],
    };
  if (full.category !== "lint/correctness/noUnusedVariables" || full.severity !== "warning")
    return row;
  row.status = "unknown";
  try {
    const unused = unusedDiagnosticSchema.parse(diagnostic),
      supplied = unused.location.path,
      sourcePath = path.isAbsolute(supplied)
        ? path.relative(root, supplied).split(path.sep).join("/")
        : supplied;
    const source = readUnusedPhysicalSource(root, sourcePath),
      pin = run.snapshot.sources.find((item) => item.sourcePath === sourcePath);
    if (!pin || pin.sourceSha256 !== source.sha256)
      throw new Error("unused diagnostic outside raw scan/current source");
    const lines = new Lines(source.code),
      start = lines.biome(unused.location.start.line, unused.location.start.column),
      end = lines.biome(unused.location.end.line, unused.location.end.column),
      symbol = source.code.slice(start, end);
    if (start >= end || !symbol) throw new Error("invalid unused raw span");
    row.candidate = {
      diagnosticIndex: index,
      symbol,
      raw: { sourcePath, sourceSha256: source.sha256, start, end },
      bindings: [],
    };
  } catch (error) {
    row.reasons.push(String(error));
  }
  return row;
}

export function gateStageDeclarations(
  context: RuntimeUnusedContext,
  stage: "assembled" | "normalized",
  rows: readonly GateRow[],
) {
  const code = stage === "assembled" ? context.origin.assembled : context.origin.provenance.code,
    bytes = Buffer.from(code),
    nodes = browserAstNodes(parseSync(code, { syntax: "ecmascript" }));
  const declarations = nodes.flatMap(({ node }) => {
    const id = ["FunctionDeclaration", "ClassDeclaration"].includes(String(node.type))
      ? node.identifier
      : node.type === "VariableDeclarator"
        ? node.id
        : null;
    if (!id) return [];
    const identifier = astObject.parse(id);
    if (identifier.type !== "Identifier") return [];
    const span = astSpan.parse(identifier.span),
      offset = (at: number) =>
        new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(0, at - 1)).length,
      start = offset(span.start),
      end = offset(span.end);
    try {
      return [
        {
          symbol: String(identifier.value),
          point: sharedUnusedSemanticPoint(context, stage, start, end),
        },
      ];
    } catch {
      return [];
    }
  });
  return rows.flatMap((row) => {
    if (!row.candidate) return [];
    const candidate = row.candidate,
      matches = declarations.filter(
        (item) =>
          item.symbol === candidate.symbol &&
          item.point.sourcePath === candidate.raw.sourcePath &&
          item.point.sourceSha256 === candidate.raw.sourceSha256 &&
          item.point.start === candidate.raw.start &&
          item.point.end === candidate.raw.end,
      );
    if (matches.length !== 1 || !matches[0]) return [];
    const binding: GateBinding = {
      realm: semanticContextPin(context, stage).realm,
      stage,
      declaration: matches[0].point,
      reads: [],
    };
    return [{ row, binding }];
  });
}
