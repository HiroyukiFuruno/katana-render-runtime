import path from "node:path";
import { parseSync } from "@swc/core";
import type { z } from "zod";
import { assertNoModuleTail, findGlobalAssignment } from "./mathjax-global-program";
import { parseAssetMap, readMapSources } from "./mathjax-graph-sources";
import {
  type inspectionSchema,
  MATHJAX_SOURCE_PATH,
  type MathJaxGlobalBinding,
  type MathJaxModuleOrigin,
  type MathJaxModuleSource,
  type sourceMapInputSchema,
} from "./mathjax-module-schema";
import { readSource } from "./mathjax-source-files";
import { browserAstNodes, type RawUnusedSource } from "./runtime-unused-origin";
import { Lines, mapIndex, sourceMapSchema } from "./runtime-unused-source-map";

export function freezeOrigin(origin: MathJaxModuleOrigin): MathJaxModuleOrigin {
  const physicalSources = Object.freeze(
    origin.physicalSources.map((source) => Object.freeze({ ...source })),
  );
  const physicalInputPins = Object.freeze(
    origin.physicalInputPins.map((source) => Object.freeze({ ...source })),
  );
  const global = Object.freeze({ ...origin.global });
  return Object.freeze({ ...origin, physicalSources, physicalInputPins, global });
}

function bindGlobal(
  outputCode: string,
  raw: RawUnusedSource,
  map: z.infer<typeof sourceMapInputSchema>,
  sourceLines: ReadonlyMap<string, Lines>,
  renderPath: string,
): MathJaxGlobalBinding {
  const table = mapIndex(sourceMapSchema.parse(map), new Lines(outputCode), sourceLines);
  const rawNodes = browserAstNodes(parseSync(raw.code, { syntax: "ecmascript" }));
  const generatedNodes = browserAstNodes(parseSync(outputCode, { syntax: "ecmascript" }));
  const rawAssignment = findGlobalAssignment(raw.code, rawNodes);
  const generatedAssignment = findGlobalAssignment(outputCode, generatedNodes);
  const mapped: { source: string; offset: number }[] = [];
  for (let offset = generatedAssignment.start; offset < generatedAssignment.end; offset += 1) {
    const link = table.get(offset);
    if (link !== undefined && link !== null) mapped.push(link);
  }
  if (mapped.length < 2 || mapped.some((link) => link.source !== renderPath))
    throw new Error("MathJax global assignment is not source mapped");
  const min = Math.min(...mapped.map((link) => link.offset));
  const max = Math.max(...mapped.map((link) => link.offset));
  if (min < rawAssignment.start || max >= rawAssignment.end)
    throw new Error("MathJax global source map range drift");
  assertNoModuleTail(generatedNodes);
  return {
    sourcePath: MATHJAX_SOURCE_PATH,
    sourceSha256: raw.sha256,
    generatedStart: generatedAssignment.start,
    generatedEnd: generatedAssignment.end,
    rawStart: rawAssignment.start,
    rawEnd: rawAssignment.end,
  };
}

export function validateRawAndMap(
  root: string,
  value: z.infer<typeof inspectionSchema>,
  renderId: string,
): {
  sources: MathJaxModuleSource[];
  map: z.infer<typeof sourceMapInputSchema>;
  raw: RawUnusedSource;
  global: MathJaxGlobalBinding;
} {
  const map = parseAssetMap(value);
  const { sources, sourceLines } = readMapSources(root, map);
  const renderPath = path.relative(root, renderId).split(path.sep).join("/");
  if (!map.sources.includes(renderPath))
    throw new Error("MathJax render source is absent from map");
  const raw = readSource(root, MATHJAX_SOURCE_PATH);
  const renderIndex = map.sources.indexOf(renderPath);
  if (map.sourcesContent[renderIndex] !== raw.code)
    throw new Error("MathJax render source hash drift");
  const global = bindGlobal(value.output.code, raw, map, sourceLines, renderPath);
  return { sources, map, raw, global };
}
