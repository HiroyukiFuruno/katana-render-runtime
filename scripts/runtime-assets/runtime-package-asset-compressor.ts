import fs from "node:fs";
import path from "node:path";
import { brotliCompressSync, constants } from "node:zlib";
import decodePng from "@jsquash/png/decode";
import decodeWebp from "@jsquash/webp/decode";
import encodeWebp from "@jsquash/webp/encode";
import { assertDrawioImageFormat } from "../drawio/resource-image-validation";
import {
  RuntimeAssetCatalog,
  type RuntimeAssetDefinition,
  RuntimeAssetPaths,
} from "./runtime-asset-common";

type CompressionMode = "--check" | "--write";
type CompressionScope = "all" | "zenuml-only";
interface CompressionOptions {
  readonly mode: CompressionMode;
  readonly scope: CompressionScope;
}

const COMPRESSED_RUNTIME_ASSET_KINDS = new Set(["mermaid", "drawio"]);
const ZENUML_RUNTIME_ASSET_KINDS = ["zenuml-core", "mermaid-zenuml"] as const;
const DRAWIO_LICENSE_SOURCE = path.join(
  RuntimeAssetPaths.vendorDir(RuntimeAssetCatalog.byKind("drawio")),
  "LICENSE",
);
const DRAWIO_LICENSE_TARGET = path.join(
  "crates",
  "katana-render-runtime-assets",
  "assets",
  "licenses",
  "drawio",
  "LICENSE",
);
const DRAWIO_RESOURCE_ROOT = path.join(
  "crates",
  "katana-render-runtime",
  "src",
  "markdown",
  "drawio_renderer",
  "js_runtime",
  "resources",
);
const DRAWIO_ARISTA_RESOURCE_PREFIX = "drawio-libs/libs/arista/";

function isMainDrawioResource(path: string): boolean {
  return !path.startsWith("drawio-libs/");
}
const DRAWIO_RESOURCE_GENERATED_DIR = path.join(
  "crates",
  "katana-render-runtime",
  "src",
  "markdown",
  "drawio_renderer",
  "generated",
);
const DRAWIO_RESOURCE_ARCHIVE = path.join(DRAWIO_RESOURCE_GENERATED_DIR, "drawio-resources.bin.br");
const DRAWIO_RESOURCE_INDEX = path.join(DRAWIO_RESOURCE_GENERATED_DIR, "drawio-resources-index.rs");
const DRAWIO_ARISTA_ARCHIVE = path.join(
  "crates",
  "katana-render-runtime-assets",
  "assets",
  "drawio-arista-resources.bin.br",
);
const DRAWIO_ARISTA_INDEX = path.join(
  "crates",
  "katana-render-runtime-assets",
  "src",
  "drawio_arista_resources_index.rs",
);
const ZENUML_RUNTIME_ASSET_GENERATED_DIR = path.join(
  "crates",
  "katana-render-runtime",
  "src",
  "markdown",
  "generated",
);
const ZENUML_RUNTIME_ASSET_ARCHIVE = path.join(
  ZENUML_RUNTIME_ASSET_GENERATED_DIR,
  "zenuml-runtime-assets.bin.br",
);
const ZENUML_RUNTIME_ASSET_INDEX = path.join(
  ZENUML_RUNTIME_ASSET_GENERATED_DIR,
  "zenuml-runtime-assets-index.rs",
);

export interface DrawioResourceArchiveFile {
  readonly path: string;
  readonly bytes: Uint8Array;
}

export interface DrawioResourceArchive {
  readonly compressedBytes: Buffer;
  readonly indexSource: string;
  readonly indexSources: readonly DrawioResourceArchiveIndexSource[];
  readonly groups: readonly DrawioResourceArchiveGroupInfo[];
}

export interface DrawioResourceArchiveIndexSource {
  readonly fileName: string;
  readonly source: string;
}

export interface DrawioResourceArchiveGroupInfo {
  readonly name: string;
  readonly compressedStart: number;
  readonly compressedLength: number;
  readonly uncompressedLength: number;
}

interface DrawioResourceArchiveGroup {
  readonly name: string;
  readonly compressedBytes: Buffer;
  readonly uncompressedLength: number;
  readonly indexSource: DrawioResourceArchiveIndexSource & { readonly name: string };
}

export interface ZenumlRuntimeAssetArchiveFile {
  readonly kind: (typeof ZENUML_RUNTIME_ASSET_KINDS)[number];
  readonly bytes: Uint8Array;
}

export interface ZenumlRuntimeAssetArchive {
  readonly compressedBytes: Buffer;
  readonly indexSource: string;
}

export function syncDrawioLicenseFromVendor(repositoryRoot: string, mode: CompressionMode): void {
  const source = path.join(repositoryRoot, DRAWIO_LICENSE_SOURCE);
  const target = path.join(repositoryRoot, DRAWIO_LICENSE_TARGET);
  const expected = fs.readFileSync(source);
  if (mode === "--write") {
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, expected);
    return;
  }
  const actual = fs.existsSync(target) ? fs.readFileSync(target) : undefined;
  if (actual === undefined || !actual.equals(expected)) {
    throw new Error(`Draw.io package license is missing or differs from vendor source: ${target}`);
  }
}

export function compressRuntimePackageAsset(bytes: Uint8Array): Buffer {
  return brotliCompressSync(bytes, {
    params: {
      [constants.BROTLI_PARAM_MODE]: constants.BROTLI_MODE_TEXT,
      [constants.BROTLI_PARAM_QUALITY]: constants.BROTLI_MAX_QUALITY,
    },
  });
}

export function buildDrawioResourceArchive(
  files: readonly DrawioResourceArchiveFile[],
): DrawioResourceArchive {
  const sorted = [...files].sort((left, right) => left.path.localeCompare(right.path));
  const groupedFiles = new Map<string, DrawioResourceArchiveFile[]>();
  const groupOrder = new Map<string, number>();
  let nextGroupOrder = 0;
  for (const file of sorted) {
    const group = drawioResourceArchiveGroup(file.path);
    const legacyGroup = drawioResourceArchiveLegacyGroup(file.path);
    const entries = groupedFiles.get(group) ?? [];
    entries.push(file);
    groupedFiles.set(group, entries);
    if (!groupOrder.has(group)) {
      const legacyOrder = groupOrder.get(legacyGroup);
      groupOrder.set(group, legacyOrder ?? nextGroupOrder);
      if (legacyOrder === undefined) {
        groupOrder.set(legacyGroup, nextGroupOrder);
        nextGroupOrder += 1;
      }
    }
  }
  const groups: DrawioResourceArchiveGroup[] = [...groupedFiles.entries()]
    .sort(([left], [right]) => (groupOrder.get(left) ?? 0) - (groupOrder.get(right) ?? 0))
    .map(([name, entries]) => {
      const contents: Buffer[] = [];
      const indexEntries: string[] = [];
      let offset = 0;
      for (const file of entries) {
        const bytes = Buffer.from(file.bytes);
        contents.push(bytes);
        indexEntries.push(`    (${JSON.stringify(file.path)}, ${offset}, ${bytes.length}),`);
        offset += bytes.length;
      }
      const indexName = drawioResourceArchiveIndexName(name);
      return {
        name,
        compressedBytes: compressRuntimePackageAsset(Buffer.concat(contents)),
        uncompressedLength: offset,
        indexSource: {
          fileName: `drawio-resources-${name}-index.rs`,
          source: indexArraySource(indexName, indexEntries),
          name: indexName,
        },
      };
    });
  const compressedBytes: Buffer[] = [];
  const groupEntries: string[] = [];
  const groupInfos: DrawioResourceArchiveGroupInfo[] = [];
  let compressedOffset = 0;
  for (const group of groups) {
    compressedBytes.push(group.compressedBytes);
    groupEntries.push(
      `    DrawioResourceArchiveGroup { compressed_start: ${compressedOffset}, compressed_length: ${group.compressedBytes.length}, uncompressed_length: ${group.uncompressedLength}, index: ${group.indexSource.name} },`,
    );
    groupInfos.push({
      name: group.name,
      compressedStart: compressedOffset,
      compressedLength: group.compressedBytes.length,
      uncompressedLength: group.uncompressedLength,
    });
    compressedOffset += group.compressedBytes.length;
  }
  const indexSource = [
    ...groups.map(({ indexSource }) => `include!("${indexSource.fileName}");`),
    "pub(super) const DRAWIO_RESOURCE_ARCHIVE_GROUPS: &[DrawioResourceArchiveGroup] = &[",
    ...groupEntries,
    "];",
    "",
  ].join("\n");
  return {
    compressedBytes: Buffer.concat(compressedBytes),
    indexSource,
    indexSources: groups.map(({ indexSource }) => ({
      fileName: indexSource.fileName,
      source: indexSource.source,
    })),
    groups: groupInfos,
  };
}

export async function buildDrawioAristaResourceArchive(
  files: readonly DrawioResourceArchiveFile[],
): Promise<{ compressedBytes: Buffer; indexSource: string }> {
  if (files.length === 0) throw new Error("Draw.io Arista resource archive is empty");
  const transformed = [] as DrawioResourceArchiveFile[];
  for (const file of files) {
    transformed.push({ path: file.path, bytes: await transformAristaSvg(file.bytes) });
  }
  const sorted = [...transformed].sort((left, right) => left.path.localeCompare(right.path));
  const rawBytes: Buffer[] = [];
  const entries: string[] = [];
  let offset = 0;
  for (const file of sorted) {
    rawBytes.push(Buffer.from(file.bytes));
    entries.push(`    (${JSON.stringify(file.path)}, ${offset}, ${file.bytes.length}),`);
    offset += file.bytes.length;
  }
  return {
    compressedBytes: compressRuntimePackageAsset(Buffer.concat(rawBytes)),
    indexSource: [
      "pub static DRAWIO_ARISTA_RESOURCES_INDEX: &[(&str, usize, usize)] = &[",
      ...entries,
      "];",
      `pub const DRAWIO_ARISTA_RESOURCES_UNCOMPRESSED_LENGTH: usize = ${offset};`,
      "",
    ].join("\n"),
  };
}

async function transformAristaSvg(source: Uint8Array): Promise<Buffer> {
  const svg = Buffer.from(source).toString("utf8");
  const marker = "data:image/png;base64,";
  const start = svg.indexOf(marker);
  if (start < 0) throw new Error("Arista SVG is missing its embedded PNG payload");
  const payloadStart = start + marker.length;
  const quote = ['"', "'"]
    .map((value) => svg.indexOf(value, payloadStart))
    .filter((value) => value >= 0)
    .sort((left, right) => left - right)[0];
  if (quote === undefined) throw new Error("Arista SVG has an unterminated PNG payload");
  const png = Buffer.from(svg.slice(payloadStart, quote).replace(/\s/g, ""), "base64");
  const image = await decodePng(png.buffer.slice(png.byteOffset, png.byteOffset + png.byteLength));
  const encoded = await encodeWebp(image, { lossless: 1, exact: 1, method: 4 });
  const webp = Buffer.from(encoded);
  const decoded = await decodeWebp(encoded);
  if (
    decoded.width !== image.width ||
    decoded.height !== image.height ||
    !Buffer.from(decoded.data).equals(Buffer.from(image.data))
  ) {
    throw new Error("Arista WebP lossless verification failed");
  }
  return Buffer.from(
    `${svg.slice(0, start)}data:image/webp;base64,${webp.toString("base64")}${svg.slice(quote)}`,
    "utf8",
  );
}

function drawioResourceArchiveGroup(filePath: string): string {
  const directStencil = /^stencils\/([a-z0-9_-]+)\.xml$/.exec(filePath);
  if (directStencil !== null) {
    return `stencils-${directStencil[1]}`;
  }
  return drawioResourceArchiveLegacyGroup(filePath);
}

function drawioResourceArchiveLegacyGroup(filePath: string): string {
  if (filePath === "stencils/basic.xml") {
    return "stencils-basic";
  }
  const [root, child] = filePath.split("/");
  if (root === undefined || !/^[a-z0-9_-]+$/.test(root)) {
    throw new Error(`Unsupported Draw.io resource path: ${filePath}`);
  }
  if (child === undefined || !/^[a-z0-9_-]+$/.test(child)) {
    return root;
  }
  return `${root}-${child}`;
}

function drawioResourceArchiveIndexName(group: string): string {
  return `DRAWIO_RESOURCE_ARCHIVE_${group.toUpperCase().replaceAll("-", "_")}_INDEX`;
}

export function generatedRuntimeRustAssetPaths(repositoryRoot: string): string[] {
  return new RuntimePackageAssetCompressor().generatedRustAssetPaths(repositoryRoot);
}

export function generatedRuntimeRustAssetInputPaths(repositoryRoot: string): string[] {
  return new RuntimePackageAssetCompressor().generatedRustAssetInputPaths(repositoryRoot);
}

function indexArraySource(name: string, entries: readonly string[]): string {
  return [
    `pub(super) const ${name}: &[DrawioResourceArchiveEntry] = &[`,
    ...entries,
    "];",
    "",
  ].join("\n");
}

export function buildZenumlRuntimeAssetArchive(
  files: readonly ZenumlRuntimeAssetArchiveFile[],
): ZenumlRuntimeAssetArchive {
  const contents: Buffer[] = [];
  const constants: string[] = [];
  let offset = 0;
  for (const kind of ZENUML_RUNTIME_ASSET_KINDS) {
    const file = files.find((it) => it.kind === kind);
    if (file === undefined) {
      throw new Error(`ZenUML runtime asset is missing: ${kind}`);
    }
    const bytes = Buffer.from(file.bytes);
    const prefix = kind.toUpperCase().replaceAll("-", "_");
    contents.push(bytes);
    if (kind === "zenuml-core") {
      constants.push("#[cfg(test)]");
    }
    constants.push(`pub(super) const ${prefix}_ASSET_OFFSET: usize = ${offset};`);
    if (kind === "zenuml-core") {
      constants.push("#[cfg(test)]");
    }
    constants.push(`pub(super) const ${prefix}_ASSET_LENGTH: usize = ${bytes.length};`);
    offset += bytes.length;
  }
  const rawBytes = Buffer.concat(contents);
  return {
    compressedBytes: compressRuntimePackageAsset(rawBytes),
    indexSource: [
      ...constants,
      `pub(super) const ZENUML_RUNTIME_ASSETS_UNCOMPRESSED_LENGTH: usize = ${rawBytes.length};`,
      "",
    ].join("\n"),
  };
}

export class RuntimePackageAssetCompressor {
  generatedRustAssetInputPaths(repositoryRoot: string): string[] {
    const repository = path.resolve(repositoryRoot);
    this.assertCanonicalDirectory(repository, DRAWIO_RESOURCE_ROOT);
    const resourcesRoot = path.join(repository, DRAWIO_RESOURCE_ROOT);
    const drawioInputs = this.allDrawioResourceFileNames(resourcesRoot)
      .filter(
        (filePath) =>
          isMainDrawioResource(filePath) || filePath.startsWith(DRAWIO_ARISTA_RESOURCE_PREFIX),
      )
      .map((filePath) => path.posix.join(DRAWIO_RESOURCE_ROOT.split(path.sep).join("/"), filePath));
    const zenumlInputs = ZENUML_RUNTIME_ASSET_KINDS.map((kind) =>
      RuntimeAssetPaths.assetFile(RuntimeAssetCatalog.byKind(kind)).split(path.sep).join("/"),
    );
    return [...drawioInputs, ...zenumlInputs].sort();
  }

  generatedRustAssetPaths(repositoryRoot: string): string[] {
    const resourcesRoot = path.join(repositoryRoot, DRAWIO_RESOURCE_ROOT);
    const indexNames = new Set(
      this.allDrawioResourceFileNames(resourcesRoot)
        .filter(isMainDrawioResource)
        .map((filePath) => `drawio-resources-${drawioResourceArchiveGroup(filePath)}-index.rs`),
    );
    const repositoryPaths = (names: string[]): string[] =>
      names.map((name) => name.split(path.sep).join("/"));
    return repositoryPaths([
      path.join(DRAWIO_RESOURCE_GENERATED_DIR, "drawio-resources-index.rs"),
      ...[...indexNames].sort().map((name) => path.join(DRAWIO_RESOURCE_GENERATED_DIR, name)),
      DRAWIO_ARISTA_INDEX,
      ZENUML_RUNTIME_ASSET_INDEX,
    ]).sort();
  }

  static supports(definition: RuntimeAssetDefinition): boolean {
    return COMPRESSED_RUNTIME_ASSET_KINDS.has(definition.kind);
  }

  write(definition: RuntimeAssetDefinition, version = definition.version): void {
    this.assertSupported(definition);
    const compressed = this.compressedBytes(definition, version);
    const target = RuntimeAssetPaths.compressedAssetFile(definition, version);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, compressed);
  }

  check(definition: RuntimeAssetDefinition, version = definition.version): void {
    this.assertSupported(definition);
    const target = RuntimeAssetPaths.compressedAssetFile(definition, version);
    const expected = this.compressedBytes(definition, version);
    const actual = fs.existsSync(target) ? fs.readFileSync(target) : undefined;
    if (actual === undefined || !actual.equals(expected)) {
      throw new Error(`Compressed runtime package asset is stale: ${target}`);
    }
  }

  async run(mode: CompressionMode, scope: CompressionScope = "all"): Promise<void> {
    if (scope === "zenuml-only") {
      this.syncZenumlRuntimeAssets(mode);
      return;
    }
    for (const definition of RuntimeAssetCatalog.all().filter((it) =>
      RuntimePackageAssetCompressor.supports(it),
    )) {
      if (mode === "--write") {
        this.write(definition);
      } else {
        this.check(definition);
      }
    }
    syncDrawioLicenseFromVendor(process.cwd(), mode);
    await this.syncDrawioResources(mode);
    this.syncZenumlRuntimeAssets(mode);
  }

  private compressedBytes(definition: RuntimeAssetDefinition, version: string): Buffer {
    return compressRuntimePackageAsset(
      fs.readFileSync(RuntimeAssetPaths.assetFile(definition, version)),
    );
  }

  private assertSupported(definition: RuntimeAssetDefinition): void {
    if (!RuntimePackageAssetCompressor.supports(definition)) {
      throw new Error(`Runtime asset is not package-compressed: ${definition.kind}`);
    }
  }

  private async syncDrawioResources(mode: CompressionMode): Promise<void> {
    const allResourceFiles = this.allDrawioResourceFiles(DRAWIO_RESOURCE_ROOT);
    const resourceFiles = allResourceFiles.filter((file) => isMainDrawioResource(file.path));
    const archive = buildDrawioResourceArchive(resourceFiles);
    this.syncFile(mode, DRAWIO_RESOURCE_ARCHIVE, archive.compressedBytes);
    this.syncFile(mode, DRAWIO_RESOURCE_INDEX, Buffer.from(archive.indexSource, "utf8"));
    for (const source of archive.indexSources) {
      this.syncFile(
        mode,
        path.join(DRAWIO_RESOURCE_GENERATED_DIR, source.fileName),
        Buffer.from(source.source, "utf8"),
      );
    }
    const arista = await buildDrawioAristaResourceArchive(
      allResourceFiles.filter((file) => file.path.startsWith(DRAWIO_ARISTA_RESOURCE_PREFIX)),
    );
    this.syncFile(mode, DRAWIO_ARISTA_ARCHIVE, arista.compressedBytes);
    this.syncFile(mode, DRAWIO_ARISTA_INDEX, Buffer.from(arista.indexSource, "utf8"));
    this.removeStaleDrawioResourceIndexes(mode, archive.indexSources);
  }

  private syncZenumlRuntimeAssets(mode: CompressionMode): void {
    const archive = buildZenumlRuntimeAssetArchive(
      ZENUML_RUNTIME_ASSET_KINDS.map((kind) => {
        const definition = RuntimeAssetCatalog.byKind(kind);
        return {
          kind,
          bytes: fs.readFileSync(RuntimeAssetPaths.assetFile(definition)),
        };
      }),
    );
    this.syncFile(mode, ZENUML_RUNTIME_ASSET_ARCHIVE, archive.compressedBytes);
    this.syncFile(mode, ZENUML_RUNTIME_ASSET_INDEX, Buffer.from(archive.indexSource, "utf8"));
  }

  private allDrawioResourceFiles(root: string): DrawioResourceArchiveFile[] {
    return this.allDrawioResourceFileNames(root).map((filePath) => {
      const bytes = fs.readFileSync(path.join(root, filePath));
      assertDrawioImageFormat(filePath, bytes);
      return { path: filePath, bytes };
    });
  }

  private allDrawioResourceFileNames(root: string): string[] {
    return this.walkFiles(root)
      .filter((filePath) => path.relative(root, filePath) !== "drawio-resource-manifest.json")
      .map((filePath) => path.relative(root, filePath).split(path.sep).join("/"));
  }

  private assertCanonicalDirectory(repositoryRoot: string, relativePath: string): void {
    const canonicalRoot = fs.realpathSync(repositoryRoot);
    if (
      fs.lstatSync(repositoryRoot).isSymbolicLink() ||
      !fs.lstatSync(repositoryRoot).isDirectory() ||
      canonicalRoot !== repositoryRoot
    )
      throw new Error(`Repository root is not a canonical directory: ${repositoryRoot}`);
    let current = repositoryRoot;
    for (const part of relativePath.split(path.sep)) {
      current = path.join(current, part);
      const stat = fs.lstatSync(current);
      const physical = fs.realpathSync(current);
      if (
        stat.isSymbolicLink() ||
        !stat.isDirectory() ||
        (physical !== canonicalRoot && !physical.startsWith(`${canonicalRoot}${path.sep}`))
      )
        throw new Error(
          `Resource directory is not a canonical in-repository directory: ${current}`,
        );
    }
  }

  private walkFiles(directory: string): string[] {
    return fs
      .readdirSync(directory, { withFileTypes: true })
      .sort((left, right) => left.name.localeCompare(right.name))
      .flatMap((entry) => {
        const entryPath = path.join(directory, entry.name);
        return entry.isDirectory() ? this.walkFiles(entryPath) : [entryPath];
      });
  }

  private syncFile(mode: CompressionMode, target: string, expected: Buffer): void {
    if (mode === "--write") {
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.writeFileSync(target, expected);
      return;
    }
    const actual = fs.existsSync(target) ? fs.readFileSync(target) : undefined;
    if (actual === undefined || !actual.equals(expected)) {
      throw new Error(`Compressed runtime package asset is stale: ${target}`);
    }
  }

  private removeStaleDrawioResourceIndexes(
    mode: CompressionMode,
    sources: readonly DrawioResourceArchiveIndexSource[],
  ): void {
    const expected = new Set(sources.map(({ fileName }) => fileName));
    const stale = fs
      .readdirSync(DRAWIO_RESOURCE_GENERATED_DIR)
      .filter((fileName) => /^drawio-resources-.+-index\.rs$/.test(fileName))
      .filter((fileName) => !expected.has(fileName));
    if (stale.length === 0) {
      return;
    }
    if (mode === "--write") {
      for (const fileName of stale) {
        fs.unlinkSync(path.join(DRAWIO_RESOURCE_GENERATED_DIR, fileName));
      }
      return;
    }
    throw new Error(`Stale Draw.io resource indexes: ${stale.join(", ")}`);
  }
}

export function parseCompressionOptions(argv: readonly string[]): CompressionOptions {
  const modes = argv.filter(
    (arg): arg is CompressionMode => arg === "--check" || arg === "--write",
  );
  const scopes = argv.filter((arg) => arg === "--zenuml-only");
  if (argv.length !== modes.length + scopes.length || modes.length !== 1 || scopes.length > 1) {
    throw new Error("Usage: runtime-package-asset-compressor.ts <--check|--write> [--zenuml-only]");
  }
  const mode = modes[0];
  if (mode === undefined) {
    throw new Error("Compression mode is missing");
  }
  return { mode, scope: scopes.length === 1 ? "zenuml-only" : "all" };
}

if (import.meta.main) {
  const options = parseCompressionOptions(process.argv.slice(2));
  await new RuntimePackageAssetCompressor().run(options.mode, options.scope);
}
