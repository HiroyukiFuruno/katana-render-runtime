import fs from "node:fs";
import path from "node:path";
import { fileSha256 } from "./mermaid-pair-manifest";
import type { CandidatePaintCapture } from "./paint-operation-contract";
import type {
  PaintProjectedReferenceInput,
  PaintProjectedReferenceRecord,
} from "./projected-reference-contract";
import { digest, pngDimensions } from "./raster-output-files";

export function assertFreshPaintProjectedDirectory(
  outputDirectory: string,
  inputs: PaintProjectedReferenceInput[],
) {
  const resolved = path.resolve(outputDirectory);
  if (!path.isAbsolute(resolved) || fs.existsSync(resolved)) {
    throw new Error("Paint projected reference output must be a fresh owned directory");
  }
  if (
    inputs.length === 0 ||
    new Set(inputs.map((input) => input.slug)).size !== inputs.length ||
    new Set(inputs.map((input) => input.outputPngPath)).size !== inputs.length ||
    new Set(inputs.map((input) => input.outputSvgPath)).size !== inputs.length
  ) {
    throw new Error("Paint projected reference inventory is empty or duplicated");
  }
  fs.mkdirSync(resolved, { recursive: false, mode: 0o700 });
  for (const input of inputs) {
    if (
      path.dirname(path.resolve(input.outputPngPath)) !== resolved ||
      path.basename(input.outputPngPath) !== `${input.slug}-reference.png` ||
      path.dirname(path.resolve(input.outputSvgPath)) !== resolved ||
      path.basename(input.outputSvgPath) !== `${input.slug}-reference.svg`
    ) {
      throw new Error("Paint projected reference files must use their owned deterministic paths");
    }
  }
}

export function assertPaintProjectedSourcePins(input: PaintProjectedReferenceInput) {
  const sources = [
    [input.officialSvgPath, input.officialSvgSha256],
    [input.officialPngPath, input.officialPngSha256],
    [input.candidateSvgPath, input.candidateSvgSha256],
    [input.candidatePngPath, input.candidatePngSha256],
  ] as const;
  for (const [sourcePath, expectedSha] of sources) {
    if (fs.lstatSync(sourcePath).isSymbolicLink() || fileSha256(sourcePath) !== expectedSha) {
      throw new Error(`Paint projected source pin differs: ${input.slug}/${sourcePath}`);
    }
  }
}

export function makePaintProjectedRecord(
  input: PaintProjectedReferenceInput,
  projection: { svg: string; graphicsElementCount: number; paintVisibility: string },
  officialPaintVisibility: string,
  png: Buffer,
  candidateCaptureViewport: CandidatePaintCapture["viewport"],
  officialCaptureViewport: CandidatePaintCapture["viewport"],
): PaintProjectedReferenceRecord {
  assertPaintProjectedSourcePins(input);
  assertDerivedPins(input, projection.svg, png);
  const size = pngDimensions(png);
  if (
    size.width !== officialCaptureViewport.width ||
    size.height !== officialCaptureViewport.height
  ) {
    throw new Error(`Paint projected screenshot differs from official viewport: ${input.slug}`);
  }
  return {
    slug: input.slug,
    officialSvgPath: path.resolve(input.officialSvgPath),
    officialSvgSha256: input.officialSvgSha256,
    officialPngPath: path.resolve(input.officialPngPath),
    officialPngSha256: input.officialPngSha256,
    candidateSvgPath: path.resolve(input.candidateSvgPath),
    candidateSvgSha256: input.candidateSvgSha256,
    candidatePngPath: path.resolve(input.candidatePngPath),
    candidatePngSha256: input.candidatePngSha256,
    projectedReferenceSvgPath: path.resolve(input.outputSvgPath),
    projectedReferenceSvgSha256: digest(Buffer.from(projection.svg)),
    projectedReferencePngPath: path.resolve(input.outputPngPath),
    projectedReferencePngSha256: digest(png),
    width: size.width,
    height: size.height,
    candidateCaptureViewport,
    officialCaptureViewport,
    graphicsElementCount: projection.graphicsElementCount,
    officialPaintVisibilitySha256: digest(Buffer.from(officialPaintVisibility)),
    paintVisibilitySha256: digest(Buffer.from(projection.paintVisibility)),
  };
}

function assertDerivedPins(input: PaintProjectedReferenceInput, svg: string, png: Buffer) {
  if (
    fs.lstatSync(input.outputSvgPath).isSymbolicLink() ||
    fs.lstatSync(input.outputPngPath).isSymbolicLink() ||
    fileSha256(input.outputSvgPath) !== digest(Buffer.from(svg)) ||
    fileSha256(input.outputPngPath) !== digest(png)
  ) {
    throw new Error(`Paint projected output pin differs: ${input.slug}`);
  }
}
