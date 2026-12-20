import { isDeepStrictEqual } from "node:util";
import type { z } from "zod";
import { parseAssetJson } from "./mathjax-graph-validation";
import {
  inspectionSchema,
  type MathJaxModuleSource,
  sourceMapInputSchema,
} from "./mathjax-module-schema";
import { readSource } from "./mathjax-source-files";
import { Lines } from "./runtime-unused-source-map";

export function parseAssetMap(
  value: z.infer<typeof inspectionSchema>,
): z.infer<typeof sourceMapInputSchema> {
  const map = sourceMapInputSchema.parse(value.output.map);
  if (map.file !== value.output.fileName) throw new Error("MathJax source map file drift");
  if (map.sources.length === 0 || map.sources.length !== map.sourcesContent.length)
    throw new Error("changed MathJax source map source count");
  if (value.sourceMapAsset.fileName !== `${value.output.fileName}.map`)
    throw new Error("MathJax source map asset name mismatch");
  if (!value.output.code.includes(`//# sourceMappingURL=${value.sourceMapAsset.fileName}`))
    throw new Error("MathJax output source map link is missing");
  if (
    !isDeepStrictEqual(parseAssetJson(value.sourceMapAsset.source), JSON.parse(JSON.stringify(map)))
  )
    throw new Error("MathJax source map asset drift");
  return map;
}

export function normalizedInspection(value: unknown): unknown {
  const parsed = inspectionSchema.parse(value);
  const assetMap = parseAssetJson(parsed.sourceMapAsset.source);
  return {
    ...parsed,
    modules: [...parsed.modules].sort((left, right) => left.id.localeCompare(right.id)),
    output: { ...parsed.output, map: JSON.parse(JSON.stringify(parsed.output.map)) },
    sourceMapAsset: { fileName: parsed.sourceMapAsset.fileName, source: assetMap },
  };
}

export function assertTrustedInspection(trusted: unknown, candidate: unknown): void {
  if (!isDeepStrictEqual(trusted, normalizedInspection(candidate)))
    throw new Error("MathJax inspection differs from the trusted Rollup inspection");
}

export function readMapSources(
  root: string,
  map: z.infer<typeof sourceMapInputSchema>,
): {
  sources: MathJaxModuleSource[];
  sourceLines: Map<string, Lines>;
} {
  const sourceRecords: MathJaxModuleSource[] = [];
  const sourceLines = new Map<string, Lines>();
  for (const [index, sourcePath] of map.sources.entries()) {
    const source = readSource(root, sourcePath);
    const content = map.sourcesContent[index];
    if (content === undefined || source.code !== content)
      throw new Error(`MathJax source content drift: ${sourcePath}`);
    sourceLines.set(sourcePath, new Lines(source.code));
    sourceRecords.push({ sourcePath, sourceSha256: source.sha256, rawLength: source.code.length });
  }
  if (new Set(sourceRecords.map(({ sourcePath }) => sourcePath)).size !== sourceRecords.length)
    throw new Error("duplicate MathJax source-map source");
  return { sources: sourceRecords, sourceLines };
}
