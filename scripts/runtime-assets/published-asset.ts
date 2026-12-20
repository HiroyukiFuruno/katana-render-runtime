import { execFileSync } from "node:child_process";
import type { RuntimeAssetDefinition, RuntimeAssetKind } from "./runtime-asset-common";

const owners = {
  mermaid: "katana-render-mermaid",
  "mermaid-zenuml": "katana-render-mermaid",
  "zenuml-core": "katana-render-mermaid",
  drawio: "katana-render-drawio",
  mathjax: "katana-render-mathjax",
  plantuml: "katana-render-plantuml",
} as const satisfies Record<RuntimeAssetKind, string>;

export function publishedAssetSources(): ReadonlyMap<string, string> {
  const text = execFileSync("python3", ["scripts/release/module_packages.py", "asset-sources"], {
    encoding: "utf8",
  });
  const records: unknown = JSON.parse(text);
  if (!records || typeof records !== "object" || Array.isArray(records))
    throw new Error("Invalid published runtime asset sources");
  const sources = new Map<string, string>();
  for (const [name, source] of Object.entries(records)) {
    if (typeof source !== "string" || !source) throw new Error(`Invalid source for ${name}`);
    sources.set(name, source);
  }
  return sources;
}

function readConstant(source: string, name: string): string {
  if (!/^[A-Z][A-Z0-9_]+$/.test(name)) throw new Error(`Invalid constant name: ${name}`);
  const pattern = new RegExp(`^pub const ${name}: &str =\\s*"([^"\\r\\n]+)";\\r?$`, "gmu");
  const matches = [...source.matchAll(pattern)];
  const value = matches[0]?.[1];
  if (matches.length !== 1 || !value) throw new Error(`Missing or ambiguous constant: ${name}`);
  return value;
}

export function publishedAssetChecksum(
  definition: RuntimeAssetDefinition,
  version: string,
  sources: ReadonlyMap<string, string>,
): string {
  const owner = owners[definition.kind];
  const source = sources.get(owner);
  if (!source) throw new Error(`Missing published owner: ${owner}`);
  const actual = readConstant(source, definition.rustVersionConst);
  if (actual !== version)
    throw new Error(
      `${owner} supplies ${definition.kind} ${actual}. Publish and adopt ${version} first.`,
    );
  if (readConstant(source, definition.rustDownloadConst) !== definition.releasePageUrl(version))
    throw new Error(`Unexpected release URL for ${owner} ${definition.kind}`);
  const checksum = readConstant(source, definition.rustChecksumConst);
  if (!/^[0-9a-f]{64}$/.test(checksum))
    throw new Error(`Invalid checksum for ${owner} ${definition.kind}`);
  return checksum;
}
