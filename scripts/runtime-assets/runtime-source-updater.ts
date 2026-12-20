import fs from "node:fs";
import {
  RuntimeAssetCatalogSource,
  type RuntimeAssetDefinition,
  RuntimeAssetPaths,
} from "./runtime-asset-common";

export class RuntimeSourceUpdater {
  update(definition: RuntimeAssetDefinition, version: string, checksum: string) {
    const documentationPath = "docs/runtime-assets.md";
    const documentation = fs.readFileSync(documentationPath, "utf8");
    const updatedDocumentation = this.replaceRuntimeAssetDocumentation(
      documentation,
      definition,
      version,
      checksum,
    );

    this.updateMermaidZenumlReferences(definition, version);
    if (definition.kind === "drawio") {
      this.updatePackageInclude(definition, version);
    }
    this.updateJustfile(definition, version, checksum);
    this.updateScriptCatalog(definition, version, checksum);
    fs.writeFileSync(documentationPath, updatedDocumentation, "utf8");
  }

  replaceRuntimeAssetDocumentation(
    source: string,
    definition: RuntimeAssetDefinition,
    version: string,
    checksum: string,
  ): string {
    const displayName = definition.kind === "plantuml" ? "PlantUML" : definition.displayName;
    const assetPath =
      definition.kind === "plantuml"
        ? RuntimeAssetPaths.checksumFile(definition, version)
        : RuntimeAssetPaths.assetFile(definition, version);
    const portableAssetPath = assetPath.replaceAll("\\", "/");
    const lines = source.split("\n");
    const rowIndexes = lines.flatMap((line, index) => {
      const columns = line.split("|");
      return columns[1]?.trim() === displayName ? [index] : [];
    });
    const rowIndex = rowIndexes[0];
    if (rowIndexes.length !== 1 || rowIndex === undefined) {
      throw new Error(`Runtime asset documentation row must be unique: ${displayName}`);
    }

    lines[rowIndex] =
      `| ${displayName} | ${version} | \`${portableAssetPath}\` | \`${checksum}\` |`;
    return lines.join("\n");
  }

  private updateMermaidZenumlReferences(definition: RuntimeAssetDefinition, version: string) {
    if (definition.kind !== "mermaid-zenuml") {
      return;
    }
    this.updateVendorReference(RuntimeAssetPaths.mermaidDiagramUpdateScript(), definition, version);
  }

  private updateVendorReference(
    sourcePath: string,
    definition: RuntimeAssetDefinition,
    version: string,
  ) {
    const source = fs.readFileSync(sourcePath, "utf8");
    const updated = this.replaceVendorAssetVersion(source, definition, version);
    fs.writeFileSync(sourcePath, updated, "utf8");
  }

  private updatePackageInclude(definition: RuntimeAssetDefinition, version: string) {
    const cargoToml = RuntimeAssetPaths.rendererCargoToml();
    const source = fs.readFileSync(cargoToml, "utf8");
    fs.writeFileSync(cargoToml, this.replacePackageIncludeVersion(source, definition, version));
  }

  private updateJustfile(definition: RuntimeAssetDefinition, version: string, checksum: string) {
    const justfile = RuntimeAssetPaths.justfile();
    const constName = RuntimeAssetPaths.justVersionVariable(definition);
    const pattern = new RegExp(`${constName} := "[^"]+"`);
    let source = fs.readFileSync(justfile, "utf8").replace(pattern, `${constName} := "${version}"`);
    if (definition.kind === "plantuml") {
      source = source.replace(
        /PLANTUML_JAR_CHECKSUM := "[^"]+"/,
        `PLANTUML_JAR_CHECKSUM := "${checksum}"`,
      );
    }
    fs.writeFileSync(justfile, source, "utf8");
  }

  private updateScriptCatalog(
    definition: RuntimeAssetDefinition,
    version: string,
    checksum: string,
  ) {
    const catalogPath = RuntimeAssetPaths.runtimeAssetCommon();
    const source = fs.readFileSync(catalogPath, "utf8");
    const updated = RuntimeAssetCatalogSource.updatePinnedAsset(
      source,
      definition.kind,
      version,
      checksum,
    );
    fs.writeFileSync(catalogPath, updated, "utf8");
  }

  replaceConst(source: string, constName: string, value: string): string {
    const replacement = `pub const ${constName}: &str = "${value}";`;
    const pattern = new RegExp(`pub const ${constName}: &str =\\s*"[^"]+";`);
    return source.replace(pattern, replacement);
  }

  replaceVendorAssetVersion(
    source: string,
    definition: RuntimeAssetDefinition,
    version: string,
  ): string {
    if (definition.kind === "drawio") {
      return source;
    }
    const kind = this.escapePattern(definition.kind);
    const fileName = this.escapePattern(definition.fileName);
    const pattern = new RegExp(`(vendor/${kind}/)[^/]+(/${fileName}(?:\\.br)?)`);
    if (!pattern.test(source)) {
      throw new Error(`Runtime asset include path not found: ${definition.kind}`);
    }
    return source.replace(pattern, `$1${version}$2`);
  }

  replacePackageIncludeVersion(
    source: string,
    definition: RuntimeAssetDefinition,
    version: string,
  ): string {
    const kind = this.escapePattern(definition.kind);
    if (definition.kind === "plantuml") {
      const pattern = new RegExp(`("vendor/${kind}/)[^/]+(/plantuml\\.jar\\.sha256",)`);
      if (!pattern.test(source)) {
        throw new Error(`Runtime asset package include not found: ${definition.kind}`);
      }
      return source.replace(pattern, `$1${version}$2`);
    }
    const pattern = new RegExp(`("vendor/${kind}/)[^/]+(/[^"]+",)`, "g");
    if (!pattern.test(source)) {
      throw new Error(`Runtime asset package include not found: ${definition.kind}`);
    }
    return source.replace(pattern, `$1${version}$2`);
  }

  private escapePattern(value: string): string {
    return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }
}
