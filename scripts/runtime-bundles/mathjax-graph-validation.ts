import path from "node:path";
import type { z } from "zod";
import {
  type inspectionSchema,
  MATHJAX_MODULE_ENTRY,
  MATHJAX_SOURCE_PATH,
} from "./mathjax-module-schema";

export function parseAssetJson(source: string | Uint8Array): unknown {
  const text =
    typeof source === "string" ? source : new TextDecoder("utf-8", { fatal: true }).decode(source);
  try {
    return JSON.parse(text);
  } catch {
    throw new Error("MathJax source map asset is not JSON");
  }
}

function validateGraphCollections(value: z.infer<typeof inspectionSchema>): Set<string> {
  if (value.input !== MATHJAX_MODULE_ENTRY) throw new Error("unknown MathJax inspection entry");
  const ids = new Set(value.modules.map((module) => module.id));
  if (ids.size !== value.modules.length) throw new Error("duplicate MathJax module id");
  if (new Set(value.output.moduleIds).size !== value.output.moduleIds.length)
    throw new Error("duplicate MathJax output module id");
  if (
    value.output.moduleIds.length !== ids.size ||
    [...ids].some((id) => !value.output.moduleIds.includes(id))
  )
    throw new Error("MathJax graph/output module drift");
  const outputModuleIds = Object.keys(value.output.modules);
  if (outputModuleIds.length !== ids.size || outputModuleIds.some((id) => !ids.has(id)))
    throw new Error("MathJax output has unknown module");
  if ([...ids].some((id) => !outputModuleIds.includes(id)))
    throw new Error("MathJax output module metadata is incomplete");
  return ids;
}

function validateGraphEntry(
  root: string,
  value: z.infer<typeof inspectionSchema>,
  ids: ReadonlySet<string>,
): string {
  const entries = value.modules.filter((module) => module.isEntry);
  if (entries.length !== 1 || entries[0]?.id !== MATHJAX_MODULE_ENTRY)
    throw new Error("missing/ambiguous MathJax graph entry");
  if (entries[0].importedIds.length !== 1 || entries[0].importedIds[0] === undefined)
    throw new Error("changed MathJax graph entry import");
  const renderId = path.resolve(root, MATHJAX_SOURCE_PATH);
  if (entries[0].importedIds[0] !== renderId) throw new Error("MathJax graph entry source drift");
  if (!ids.has(renderId)) throw new Error("MathJax graph render module is missing");
  return renderId;
}

function validateGraphModules(
  value: z.infer<typeof inspectionSchema>,
  ids: ReadonlySet<string>,
): void {
  for (const module of value.modules) {
    if (
      module.isExternal ||
      module.dynamicallyImportedIds.length > 0 ||
      module.dynamicImporters.length > 0
    )
      throw new Error("external/dynamic MathJax module edge");
    if (
      module.id === MATHJAX_MODULE_ENTRY ? module.isIncluded !== false : module.isIncluded !== true
    )
      throw new Error("changed MathJax module inclusion");
    if (module.importedIds.some((id) => !ids.has(id)))
      throw new Error("unresolved MathJax static edge");
  }
}

function validateGraphOutput(value: z.infer<typeof inspectionSchema>): void {
  if (
    value.output.facadeModuleId !== MATHJAX_MODULE_ENTRY ||
    !value.output.isEntry ||
    value.output.isDynamicEntry ||
    value.output.isImplicitEntry ||
    value.output.imports.length !== 0 ||
    value.output.dynamicImports.length !== 0
  )
    throw new Error("changed MathJax IIFE output contract");
  if (value.output.fileName !== "_krr-runtime-bundle_mathjax.js")
    throw new Error("changed MathJax output file");
}

export function validateGraph(root: string, value: z.infer<typeof inspectionSchema>): string {
  const ids = validateGraphCollections(value);
  const renderId = validateGraphEntry(root, value, ids);
  validateGraphModules(value, ids);
  validateGraphOutput(value);
  return renderId;
}
