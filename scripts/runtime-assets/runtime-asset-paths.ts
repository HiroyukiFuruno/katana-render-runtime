import path from "node:path";
import type { RuntimeAssetDefinition } from "./runtime-asset-common";

export const RuntimeAssetPaths = {
  vendorDir(definition: RuntimeAssetDefinition, version = definition.version): string {
    return path.join("crates", "katana-render-runtime", "vendor", definition.kind, version);
  },
  assetFile(definition: RuntimeAssetDefinition, version = definition.version): string {
    return path.join(RuntimeAssetPaths.vendorDir(definition, version), definition.fileName);
  },
  checksumFile(definition: RuntimeAssetDefinition, version = definition.version): string {
    return `${RuntimeAssetPaths.assetFile(definition, version)}.sha256`;
  },
  compressedAssetFile(definition: RuntimeAssetDefinition, version = definition.version): string {
    if (definition.kind === "drawio")
      return path.join("crates", "katana-render-runtime-assets", "assets", "drawio.min.js.br");
    return `${RuntimeAssetPaths.assetFile(definition, version)}.br`;
  },
  justVersionVariable(definition: RuntimeAssetDefinition): string {
    return definition.kind === "plantuml"
      ? "PLANTUML_JAR_VERSION"
      : `${definition.kind.toUpperCase().replaceAll("-", "_")}_JS_VERSION`;
  },
  rendererCargoToml(): string {
    return path.join("crates", "katana-render-runtime", "Cargo.toml");
  },
  mermaidDiagramUpdateScript(): string {
    return path.join("scripts", "mermaid", "diagram-update.ts");
  },
  justfile(): string {
    return "Justfile";
  },
  runtimeAssetCommon(): string {
    return path.join("scripts", "runtime-assets", "runtime-asset-common.ts");
  },
};
