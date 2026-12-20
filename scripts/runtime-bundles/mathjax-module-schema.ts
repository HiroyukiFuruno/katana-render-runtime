import { z } from "zod";

export const MATHJAX_MODULE_ENTRY = "\0krr-runtime-bundle:mathjax.js";
export const MATHJAX_SOURCE_PATH =
  "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime/render_mathjax.js";
export const MATHJAX_GLOBAL = "katanaRunMathJaxRuntime";
export const MATHJAX_STATIC_IMPORTS = [
  "@mathjax/src/mjs/adaptors/liteAdaptor.js",
  "@mathjax/src/mjs/handlers/html.js",
  "@mathjax/src/mjs/input/tex.js",
  "@mathjax/src/mjs/mathjax.js",
  "@mathjax/src/mjs/output/svg.js",
] as const;
export const MATHJAX_INPUT_PATHS = [
  "crates/katana-render-runtime/src/markdown/diagram_runtime/source/mathjax/runtime_definition.ts",
  "package.json",
  "bun.lock",
] as const;

export const sourceMapInputSchema = z
  .strictObject({
    version: z.literal(3),
    file: z.string(),
    sources: z.array(z.string()),
    sourcesContent: z.array(z.string()),
    names: z.array(z.string()),
    mappings: z.string(),
    // Rollup 5 は単一出力の範囲と、各入力に対応するスコープを両方のmapへ記録する。
    ranges: z.tuple([z.string()]),
    scopes: z.array(z.string().nullable()),
    x_google_ignoreList: z.array(z.number().int().nonnegative()).optional(),
  })
  .refine((map) => map.scopes.length === map.sources.length, "MathJax scope count drift");
const moduleSchema = z.strictObject({
  id: z.string(),
  code: z.string().nullable(),
  importedIds: z.array(z.string()),
  dynamicallyImportedIds: z.array(z.string()),
  importers: z.array(z.string()),
  dynamicImporters: z.array(z.string()),
  isEntry: z.boolean(),
  isExternal: z.boolean(),
  isIncluded: z.boolean().nullable(),
});
const outputSchema = z.strictObject({
  fileName: z.string(),
  code: z.string().min(1),
  facadeModuleId: z.string().nullable(),
  isDynamicEntry: z.boolean(),
  isEntry: z.boolean(),
  isImplicitEntry: z.boolean(),
  moduleIds: z.array(z.string()),
  name: z.string(),
  dynamicImports: z.array(z.string()),
  imports: z.array(z.string()),
  modules: z.record(z.string(), z.unknown()),
  map: z.unknown(),
});
export const inspectionSchema = z.strictObject({
  input: z.string(),
  modules: z.array(moduleSchema),
  output: outputSchema,
  sourceMapAsset: z.strictObject({
    fileName: z.string(),
    source: z.union([z.string(), z.instanceof(Uint8Array)]),
  }),
});
export type MathJaxModuleInspectionInput = z.input<typeof inspectionSchema>;

export interface MathJaxModuleSource {
  readonly sourcePath: string;
  readonly sourceSha256: string;
  readonly rawLength: number;
}

export interface MathJaxGlobalBinding {
  readonly sourcePath: typeof MATHJAX_SOURCE_PATH;
  readonly sourceSha256: string;
  readonly generatedStart: number;
  readonly generatedEnd: number;
  readonly rawStart: number;
  readonly rawEnd: number;
}

export interface MathJaxModuleOrigin {
  readonly acceptedConsumerClosure: false;
  readonly auditOnly: true;
  readonly incompleteConsumer: "MathJax ESM consumer (not a classic program)";
  readonly input: typeof MATHJAX_MODULE_ENTRY;
  readonly moduleCount: number;
  readonly staticImportCount: number;
  readonly sourceMapSourceCount: number;
  readonly externalNodeCount: number;
  readonly dynamicNodeCount: number;
  readonly canonicalOutputSha256: string;
  readonly physicalSources: readonly MathJaxModuleSource[];
  readonly physicalInputPins: readonly MathJaxModuleSource[];
  readonly global: MathJaxGlobalBinding;
  readonly canonicalInspectionGlobalVerified: true;
  readonly rustCallerVerified: false;
  readonly overrideRouteVerified: false;
}

export interface MathJaxModuleInspector {
  readonly inspect: (candidate: unknown) => MathJaxModuleOrigin;
  readonly inspectCanonical: () => MathJaxModuleOrigin;
}
