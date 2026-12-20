export {
  RuntimeAssetCatalogSource,
  runFreshnessCatalogCli,
  runtimeAssetFreshnessEntries,
} from "./runtime-asset-catalog-reader";
export { RuntimeAssetChecksum } from "./runtime-asset-checksum";
export { RuntimeAssetPaths } from "./runtime-asset-paths";

import { runFreshnessCatalogCli } from "./runtime-asset-catalog-reader";

export type RuntimeAssetKind =
  "mermaid" | "mermaid-zenuml" | "zenuml-core" | "drawio" | "mathjax" | "plantuml";

export interface RuntimeAssetDefinition {
  readonly kind: RuntimeAssetKind;
  readonly displayName: string;
  readonly version: string;
  readonly checksum: string;
  readonly fileName: string;
  readonly rustVersionConst: string;
  readonly rustChecksumConst: string;
  readonly rustDownloadConst: string;
  readonly latestUrl: string;
  readonly source?: {
    readonly kind: "patched-upstream";
    readonly upstreamVersion: string;
    readonly immutableUrl: string;
    readonly provenancePath: string;
  };
  releasePageUrl(version: string): string;
  downloadUrl(version: string): string;
}

const MERMAID_PATCHED_URL =
  "https://raw.githubusercontent.com/HiroyukiFuruno/katana-render-runtime/v0.4.24/crates/katana-render-runtime/vendor/mermaid/12.3.0-krr.pr6823.1/mermaid.min.js";

const DEFINITIONS: RuntimeAssetDefinition[] = [
  {
    kind: "mermaid",
    displayName: "Mermaid.js",
    version: "12.3.0-krr.pr6823.1",
    checksum: "2c1ab92dfbd9149c5eec9c1f9c18999063b1721ad7868163ea3f4fe4e9231eaf",
    fileName: "mermaid.min.js",
    rustVersionConst: "MERMAID_JS_VERSION",
    rustChecksumConst: "MERMAID_JS_CHECKSUM",
    rustDownloadConst: "MERMAID_DOWNLOAD_URL",
    latestUrl: "https://registry.npmjs.org/mermaid/latest",
    source: {
      kind: "patched-upstream",
      upstreamVersion: "12.3.0",
      immutableUrl: MERMAID_PATCHED_URL,
      provenancePath: "scripts/runtime-assets/mermaid-12.3.0-krr.pr6823.1.provenance.json",
    },
    releasePageUrl: () => MERMAID_PATCHED_URL,
    downloadUrl: () => MERMAID_PATCHED_URL,
  },
  {
    kind: "mermaid-zenuml",
    displayName: "Mermaid ZenUML",
    version: "1.0.1",
    checksum: "f75662869d22aac58870e52370fe4c46b89b9710bf4b03df93b3227b5e18e730",
    fileName: "mermaid-zenuml.min.js",
    rustVersionConst: "MERMAID_ZENUML_JS_VERSION",
    rustChecksumConst: "MERMAID_ZENUML_JS_CHECKSUM",
    rustDownloadConst: "MERMAID_ZENUML_DOWNLOAD_URL",
    latestUrl: "https://registry.npmjs.org/@mermaid-js/mermaid-zenuml/latest",
    releasePageUrl: (version: string) =>
      `https://cdn.jsdelivr.net/npm/@mermaid-js/mermaid-zenuml@${version}/dist/mermaid-zenuml.min.js`,
    downloadUrl: (version: string) =>
      `https://cdn.jsdelivr.net/npm/@mermaid-js/mermaid-zenuml@${version}/dist/mermaid-zenuml.min.js`,
  },
  {
    kind: "zenuml-core",
    displayName: "ZenUML Core",
    version: "4.15.2",
    checksum: "d7ca2b0c00573529851e95ee82eb8e36c12f8655bcc83484738f4cb98332e032",
    fileName: "zenuml.js",
    rustVersionConst: "ZENUML_CORE_JS_VERSION",
    rustChecksumConst: "ZENUML_CORE_JS_CHECKSUM",
    rustDownloadConst: "ZENUML_CORE_DOWNLOAD_URL",
    latestUrl: "https://registry.npmjs.org/@zenuml/core/latest",
    releasePageUrl: (version: string) =>
      `https://cdn.jsdelivr.net/npm/@zenuml/core@${version}/dist/zenuml.js`,
    downloadUrl: (version: string) =>
      `https://cdn.jsdelivr.net/npm/@zenuml/core@${version}/dist/zenuml.js`,
  },
  {
    kind: "drawio",
    displayName: "Draw.io",
    version: "32.8.0",
    checksum: "c765b97e8ecb6474892cc0bb924b5482424160caf09a62fd98a1f6be72b3157a",
    fileName: "drawio.min.js",
    rustVersionConst: "DRAWIO_JS_VERSION",
    rustChecksumConst: "DRAWIO_JS_CHECKSUM",
    rustDownloadConst: "DRAWIO_DOWNLOAD_URL",
    latestUrl: "https://api.github.com/repos/jgraph/drawio/releases/latest",
    releasePageUrl: (version: string) =>
      `https://github.com/jgraph/drawio/releases/tag/v${version}`,
    downloadUrl: (version: string) =>
      `https://github.com/jgraph/drawio/releases/download/v${version}/draw.war`,
  },
  {
    kind: "mathjax",
    displayName: "MathJax",
    version: "4.1.3",
    checksum: "23c036deccc0f2374834a47e4032e452419f3ac027bf17e17c104e2746b19f4c",
    fileName: "tex-svg.js",
    rustVersionConst: "MATHJAX_JS_VERSION",
    rustChecksumConst: "MATHJAX_JS_CHECKSUM",
    rustDownloadConst: "MATHJAX_DOWNLOAD_URL",
    latestUrl: "https://registry.npmjs.org/mathjax/latest",
    releasePageUrl: (version: string) =>
      `https://cdn.jsdelivr.net/npm/mathjax@${version}/tex-svg.js`,
    downloadUrl: (version: string) => `https://cdn.jsdelivr.net/npm/mathjax@${version}/tex-svg.js`,
  },
  {
    kind: "plantuml",
    displayName: "PlantUML JAR",
    version: "1.2026.10",
    checksum: "fb9e2711a860400317106bcbeb37f57595e7d1803af3b9d7892241fa3d2bddb8",
    fileName: "plantuml.jar",
    rustVersionConst: "PLANTUML_JAR_VERSION",
    rustChecksumConst: "PLANTUML_JAR_CHECKSUM",
    rustDownloadConst: "PLANTUML_DOWNLOAD_URL",
    latestUrl:
      "https://repo1.maven.org/maven2/net/sourceforge/plantuml/plantuml-lgpl/maven-metadata.xml",
    releasePageUrl: (version: string) =>
      `https://repo1.maven.org/maven2/net/sourceforge/plantuml/plantuml-lgpl/${version}/plantuml-lgpl-${version}.jar`,
    downloadUrl: (version: string) =>
      `https://repo1.maven.org/maven2/net/sourceforge/plantuml/plantuml-lgpl/${version}/plantuml-lgpl-${version}.jar`,
  },
];
export const RuntimeAssetCatalog = {
  all(): RuntimeAssetDefinition[] {
    return DEFINITIONS;
  },

  byKind(kind: string): RuntimeAssetDefinition {
    const definition = DEFINITIONS.find((it) => it.kind === kind);
    if (definition === undefined) {
      throw new Error(`Unknown runtime asset: ${kind}`);
    }
    return definition;
  },
};

export function runtimeAssetUpstreamVersion(definition: RuntimeAssetDefinition): string {
  return definition.source?.upstreamVersion ?? definition.version;
}

export function isPatchedRuntimeAsset(definition: RuntimeAssetDefinition): boolean {
  return definition.source?.kind === "patched-upstream";
}

if (import.meta.main) {
  try {
    runFreshnessCatalogCli(process.argv.slice(2));
  } catch (error) {
    process.stderr.write(`${error instanceof Error ? error.message : String(error)}\n`);
    process.exitCode = 1;
  }
}
