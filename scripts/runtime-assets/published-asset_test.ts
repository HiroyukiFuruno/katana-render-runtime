import { expect, test } from "bun:test";
import { publishedAssetChecksum, publishedAssetSources } from "./published-asset";
import { RuntimeAssetCatalog } from "./runtime-asset-common";

test("all catalog assets match the installed renderer releases", () => {
  const sources = publishedAssetSources();
  const definitions = RuntimeAssetCatalog.all();
  expect(definitions).toHaveLength(6);
  for (const definition of definitions) {
    expect(publishedAssetChecksum(definition, definition.version, sources)).toBe(
      definition.checksum,
    );
  }
});

test("unpublished versions and malformed owner declarations fail before download", () => {
  const asset = RuntimeAssetCatalog.byKind("plantuml");
  const owner = "katana-render-plantuml";
  const source = [
    `pub const ${asset.rustVersionConst}: &str = "${asset.version}";`,
    `pub const ${asset.rustChecksumConst}: &str =\n    "${asset.checksum}";`,
    `pub const ${asset.rustDownloadConst}: &str = "${asset.releasePageUrl(asset.version)}";`,
  ].join("\n");
  const read = (input: string, version = asset.version) =>
    publishedAssetChecksum(asset, version, new Map([[owner, input]]));
  expect(read(source)).toBe(asset.checksum);
  expect(() => read(source, "0.0.0")).toThrow("Publish and adopt");
  expect(() => read(source.replace(asset.checksum, "invalid"))).toThrow("Invalid checksum");
  expect(() => read(source.replace(asset.releasePageUrl(asset.version), "other"))).toThrow("URL");
  expect(() => read(`${source}\n${source}`)).toThrow("ambiguous");
  expect(() => read("")).toThrow("Missing published owner");
  expect(() => read(source.replace(asset.rustVersionConst, "X"))).toThrow("Missing or ambiguous");
});
