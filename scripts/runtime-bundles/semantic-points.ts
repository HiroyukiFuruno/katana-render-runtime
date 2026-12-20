import path from "node:path";
import { getLineInfo } from "acorn";
import { z } from "zod";
import { type RuntimeUnusedContext, readUnusedPhysicalSource } from "./runtime-unused-contexts";
import type { UnusedDiagnostic } from "./runtime-unused-origin";
import { Lines } from "./runtime-unused-source-map";

import type { readPoint, SemanticGroup } from "./semantic-manifest";

function diagnosticSpan(
  code: string,
  start: number,
  end: number,
  category: string,
): UnusedDiagnostic {
  const first = getLineInfo(code, start),
    last = getLineInfo(code, end);
  return {
    severity: "warning",
    category,
    message: "semantic origin binding",
    location: {
      path: "@runtime/semantic",
      start: {
        line: first.line,
        column: Array.from(code.slice(start - first.column, start)).length + 1,
      },
      end: { line: last.line, column: Array.from(code.slice(end - last.column, end)).length + 1 },
    },
  };
}

export function rawDiagnosticPoint(root: string, diagnostic: UnusedDiagnostic) {
  const supplied = diagnostic.location.path;
  if (path.isAbsolute(supplied) && path.normalize(supplied) !== supplied)
    throw new Error("noncanonical diagnostic path");
  const sourcePath = path.isAbsolute(supplied)
    ? path.relative(root, supplied).split(path.sep).join("/")
    : supplied;
  const source = readUnusedPhysicalSource(root, sourcePath);
  const lines = new Lines(source.code);
  const offset = (position: { line: number; column: number }) => {
    return lines.biome(position.line, position.column);
  };
  return {
    sourcePath,
    sourceSha256: source.sha256,
    start: offset(diagnostic.location.start),
    end: offset(diagnostic.location.end),
  };
}

export function sharedUnusedSemanticPoint(
  context: RuntimeUnusedContext,
  stage: "assembled" | "normalized",
  generatedStart: number,
  generatedEnd: number,
) {
  if (!context.stages.includes(stage)) throw new Error("missing semantic point stage");
  const code = stage === "assembled" ? context.origin.assembled : context.origin.provenance.code;
  const mapped = context.origin.resolve(
    diagnosticSpan(code, generatedStart, generatedEnd, "lint/correctness/noUnusedVariables"),
    stage,
  );
  return { kind: "raw" as const, ...mapped, generatedStart, generatedEnd };
}

export function verifyPoint(
  context: RuntimeUnusedContext,
  stage: "assembled" | "normalized",
  binding: z.infer<typeof readPoint>,
  symbol: string,
  category: string,
  group: SemanticGroup,
) {
  const code = stage === "assembled" ? context.origin.assembled : context.origin.provenance.code;
  if (
    binding.generatedStart >= binding.generatedEnd ||
    code.slice(binding.generatedStart, binding.generatedEnd) !== symbol
  )
    throw new Error("changed generated UTF16 span");
  const utf16 = (at: number) =>
    new TextDecoder("utf-8", { fatal: true }).decode(Buffer.from(code).subarray(0, at - 1)).length;
  if (
    !group.nodes.some(
      ({ node }) =>
        node.type === "Identifier" &&
        node.value === symbol &&
        z.object({ start: z.number(), end: z.number() }).parse(node.span).start > 0 &&
        utf16(z.object({ start: z.number() }).parse(node.span).start) === binding.generatedStart &&
        utf16(z.object({ end: z.number() }).parse(node.span).end) === binding.generatedEnd,
    )
  )
    throw new Error("missing exact SWC identifier");
  if (binding.kind === "generated-entrypoint") {
    if (
      JSON.stringify(group.readEntrypoint(binding.generatedStart, binding.generatedEnd)) !==
      JSON.stringify(binding)
    )
      throw new Error("changed generated entrypoint owner/span");
    return;
  }
  const mapped = context.origin.resolve(
    diagnosticSpan(code, binding.generatedStart, binding.generatedEnd, category),
    stage,
  );
  const { kind: _kind, generatedStart: _start, generatedEnd: _end, ...expected } = binding;
  if (JSON.stringify(mapped) !== JSON.stringify(expected))
    throw new Error("changed raw origin map/span");
}
