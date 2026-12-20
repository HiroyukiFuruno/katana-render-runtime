import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { DrawioWarExtractor } from "./drawio-war-extractor";
import { publishedAssetChecksum, publishedAssetSources } from "./published-asset";
import {
  isPatchedRuntimeAsset,
  RuntimeAssetCatalog,
  RuntimeAssetChecksum,
  type RuntimeAssetDefinition,
  RuntimeAssetPaths,
} from "./runtime-asset-common";
import { RuntimePackageAssetCompressor } from "./runtime-package-asset-compressor";
import { RuntimeSourceUpdater } from "./runtime-source-updater";

export { RuntimeSourceUpdater };

export const drawioLicenseUrl = (version: string): string =>
  `https://raw.githubusercontent.com/jgraph/drawio/v${version}/LICENSE`;

type LicenseFetcher = (url: string) => Promise<Response>;

async function downloadFileFromUrl(
  url: string,
  target: string,
  fetcher: LicenseFetcher = fetch,
): Promise<void> {
  const response = await fetcher(url);
  if (!response.ok) {
    throw new Error(`Failed to fetch ${url}: ${response.status}`);
  }
  fs.writeFileSync(target, Buffer.from(await response.arrayBuffer()));
}

export async function downloadOfficialDrawioLicense(
  version: string,
  target: string,
  fetcher: LicenseFetcher = fetch,
): Promise<void> {
  await downloadFileFromUrl(drawioLicenseUrl(version), target, fetcher);
}

class RuntimeAssetDownloader {
  async download(
    definition: RuntimeAssetDefinition,
    version: string,
    expected: string,
  ): Promise<void> {
    const target = RuntimeAssetPaths.assetFile(definition, version);
    const directory = path.dirname(target);
    fs.mkdirSync(directory, { recursive: true });
    const staging = fs.mkdtempSync(path.join(directory, ".download-"));
    try {
      const file = path.join(staging, definition.fileName);
      if (definition.kind === "drawio") {
        await this.downloadDrawio(definition.downloadUrl(version), file);
      } else {
        await this.downloadFile(definition.downloadUrl(version), file);
      }
      if (RuntimeAssetChecksum.digestFile(file) !== expected)
        throw new Error(`Downloaded asset differs from published owner: ${definition.kind}`);
      if (definition.kind === "drawio") await this.downloadDrawioLicense(version);
      fs.renameSync(file, target);
    } finally {
      fs.rmSync(staging, { recursive: true, force: true });
    }
  }

  private async downloadFile(url: string, target: string) {
    await downloadFileFromUrl(url, target);
  }

  private async downloadDrawio(url: string, target: string) {
    const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "kdr-drawio-"));
    const archive = path.join(tempDir, "draw.war");
    try {
      await this.downloadFile(url, archive);
      new DrawioWarExtractor().extract(archive, target, url);
    } finally {
      fs.rmSync(tempDir, { recursive: true, force: true });
    }
  }

  private async downloadDrawioLicense(version: string): Promise<void> {
    const license = path.join(
      RuntimeAssetPaths.vendorDir(RuntimeAssetCatalog.byKind("drawio"), version),
      "LICENSE",
    );
    await downloadOfficialDrawioLicense(version, license);
  }
}

class UpdateCommand {
  constructor(
    private definition: RuntimeAssetDefinition,
    private version: string,
  ) {}

  async run() {
    if (isPatchedRuntimeAsset(this.definition)) {
      throw new Error(
        `Patched runtime asset ${this.definition.version} requires explicit patched adoption; ordinary CDN updates are refused`,
      );
    }
    const expected = publishedAssetChecksum(this.definition, this.version, publishedAssetSources());
    await new RuntimeAssetDownloader().download(this.definition, this.version, expected);
    const checksum = RuntimeAssetChecksum.writeChecksumFile(this.definition, this.version);
    if (RuntimePackageAssetCompressor.supports(this.definition)) {
      new RuntimePackageAssetCompressor().write(this.definition, this.version);
    }
    if (this.definition.kind === "plantuml") {
      fs.rmSync(RuntimeAssetPaths.assetFile(this.definition, this.version), { force: true });
    }
    new RuntimeSourceUpdater().update(this.definition, this.version, checksum);
    console.log(`updated ${RuntimeAssetPaths.checksumFile(this.definition, this.version)}`);
    console.log(`sha256=${checksum}`);
  }
}

const CliOptions = {
  command(argv: string[]): UpdateCommand {
    if (argv.length !== 2) {
      throw new Error(
        "Usage: bun run scripts/runtime-assets/update.ts <mermaid|mermaid-zenuml|zenuml-core|drawio|mathjax|plantuml> <version>",
      );
    }
    return new UpdateCommand(
      RuntimeAssetCatalog.byKind(CliOptions.argAt(argv, 0)),
      CliOptions.argAt(argv, 1),
    );
  },

  argAt(argv: string[], index: number): string {
    const value = argv.at(index);
    if (value === undefined) {
      throw new Error("Runtime asset update argument is missing");
    }
    return value;
  },
};

if (import.meta.main) {
  await CliOptions.command(process.argv.slice(2)).run();
}
