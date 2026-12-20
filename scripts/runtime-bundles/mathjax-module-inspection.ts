import { createHash } from "node:crypto";
import fs from "node:fs";
import { isDeepStrictEqual } from "node:util";
import { MathJaxRuntimeBundleDefinition } from "../../crates/katana-render-runtime/src/markdown/diagram_runtime/source/mathjax/runtime_definition";
import { staticImports } from "./mathjax-global-program";
import { assertTrustedInspection, normalizedInspection } from "./mathjax-graph-sources";
import { validateGraph } from "./mathjax-graph-validation";
import { freezeOrigin, validateRawAndMap } from "./mathjax-module-origin";
import {
  inspectionSchema,
  MATHJAX_MODULE_ENTRY,
  MATHJAX_SOURCE_PATH,
  MATHJAX_STATIC_IMPORTS,
  type MathJaxModuleInspectionInput,
  type MathJaxModuleInspector,
  type MathJaxModuleOrigin,
} from "./mathjax-module-schema";
import { readInputPins, readSource, relativeModuleId } from "./mathjax-source-files";
import { RuntimeRollupBundler } from "./runtime-rollup-bundler";

export function validateTrustedMathJaxInspection(
  root: string,
  inspection: unknown,
): MathJaxModuleOrigin {
  const repositoryRoot = fs.realpathSync(root);
  const value = inspectionSchema.parse(inspection);
  const renderId = validateGraph(repositoryRoot, value);
  const renderSource = readSource(repositoryRoot, MATHJAX_SOURCE_PATH);
  const imports = staticImports(renderSource.code);
  if (JSON.stringify(imports) !== JSON.stringify(MATHJAX_STATIC_IMPORTS))
    throw new Error("changed MathJax static import contract");
  const renderModule = value.modules.find((module) => module.id === renderId);
  if (!renderModule || renderModule.code !== renderSource.code)
    throw new Error("MathJax render module source drift");
  const resolvedImports = renderModule.importedIds.map((id) =>
    relativeModuleId(repositoryRoot, id),
  );
  const expectedResolvedImports = MATHJAX_STATIC_IMPORTS.map((name) => `node_modules/${name}`);
  if (JSON.stringify(resolvedImports) !== JSON.stringify(expectedResolvedImports))
    throw new Error("changed MathJax resolved import contract");
  const { sources, global } = validateRawAndMap(repositoryRoot, value, renderId);
  const physicalInputPins = readInputPins(repositoryRoot);
  return {
    acceptedConsumerClosure: false,
    auditOnly: true,
    incompleteConsumer: "MathJax ESM consumer (not a classic program)",
    input: MATHJAX_MODULE_ENTRY,
    moduleCount: value.modules.length,
    staticImportCount: MATHJAX_STATIC_IMPORTS.length,
    sourceMapSourceCount: sources.length,
    externalNodeCount: value.modules.filter((module) => module.isExternal).length,
    dynamicNodeCount: value.modules.filter(
      (module) => module.dynamicallyImportedIds.length > 0 || module.dynamicImporters.length > 0,
    ).length,
    canonicalOutputSha256: createHash("sha256").update(value.output.code).digest("hex"),
    physicalSources: sources,
    physicalInputPins,
    global,
    canonicalInspectionGlobalVerified: true,
    rustCallerVerified: false,
    overrideRouteVerified: false,
  };
}

function assertCurrentPhysicalState(
  root: string,
  trustedInspection: unknown,
  trustedOrigin: MathJaxModuleOrigin,
): void {
  const current = validateTrustedMathJaxInspection(root, trustedInspection);
  if (
    !isDeepStrictEqual(current.physicalSources, trustedOrigin.physicalSources) ||
    !isDeepStrictEqual(current.physicalInputPins, trustedOrigin.physicalInputPins) ||
    !isDeepStrictEqual(current.global, trustedOrigin.global)
  )
    throw new Error("MathJax physical source pins changed after inspection");
}

export async function createMathJaxModuleInspector(
  root: string,
  observeInspection?: (inspection: MathJaxModuleInspectionInput) => void,
): Promise<MathJaxModuleInspector> {
  const repositoryRoot = fs.realpathSync(root);
  const trustedInspection = await new RuntimeRollupBundler(repositoryRoot).inspect(
    MathJaxRuntimeBundleDefinition.create(),
  );
  const trusted = normalizedInspection(trustedInspection);
  const trustedOrigin = freezeOrigin(
    validateTrustedMathJaxInspection(repositoryRoot, trustedInspection),
  );
  if (observeInspection) {
    observeInspection(
      inspectionSchema.parse({
        ...JSON.parse(JSON.stringify(trustedInspection)),
        sourceMapAsset: {
          fileName: trustedInspection.sourceMapAsset.fileName,
          source:
            typeof trustedInspection.sourceMapAsset.source === "string"
              ? trustedInspection.sourceMapAsset.source
              : Buffer.from(trustedInspection.sourceMapAsset.source).toString("utf8"),
        },
      }),
    );
    assertCurrentPhysicalState(repositoryRoot, trustedInspection, trustedOrigin);
  }
  return Object.freeze({
    inspect(candidate: unknown): MathJaxModuleOrigin {
      assertTrustedInspection(trusted, candidate);
      assertCurrentPhysicalState(repositoryRoot, trustedInspection, trustedOrigin);
      return trustedOrigin;
    },
    inspectCanonical(): MathJaxModuleOrigin {
      assertCurrentPhysicalState(repositoryRoot, trustedInspection, trustedOrigin);
      return trustedOrigin;
    },
  });
}

export async function inspectMathJaxModule(root: string): Promise<MathJaxModuleOrigin> {
  return (await createMathJaxModuleInspector(root)).inspectCanonical();
}
