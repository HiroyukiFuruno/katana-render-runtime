import type { JsonValue, MermaidPairManifest } from "./mermaid-pair-contract";

export function parseJsonValue(serialized: string, label: string): JsonValue {
  const parsed = JSON.parse(serialized) as JsonValue;
  if (!isJsonValue(parsed)) throw new Error(`${label} is not a JSON value`);
  return parsed;
}

export function parsePairManifest(serialized: string): MermaidPairManifest {
  const root = jsonRecord(parseJsonValue(serialized, "Mermaid pair manifest"), "pair manifest");
  const png = jsonRecord(requiredJsonValue(root, "png"), "pair PNG metadata");
  const provenance = jsonRecord(requiredJsonValue(root, "provenance"), "pair provenance");
  const role = stringField(root, "role");
  const schema = stringField(root, "schema");
  if (schema !== "katana-mermaid-image-pair-v1")
    throw new Error("Unsupported Mermaid pair manifest schema");
  if (role !== "official" && role !== "candidate") throw new Error("Invalid Mermaid pair role");
  if (booleanField(root, "diagnosticOnly") !== true || booleanField(root, "accepted") !== false) {
    throw new Error("Mermaid pair manifest must remain diagnostic-only");
  }
  const runtimeAssetsValue = requiredJsonValue(root, "runtimeAssets");
  if (!Array.isArray(runtimeAssetsValue)) throw new Error("Mermaid runtime asset list is invalid");
  return {
    schema,
    diagnosticOnly: true,
    accepted: false,
    slug: stringField(root, "slug"),
    role,
    sourceSvgSha256: digestField(root, "sourceSvgSha256"),
    renderedSvgSha256: digestField(root, "renderedSvgSha256"),
    renderedSvgMatchesSource: booleanField(root, "renderedSvgMatchesSource"),
    pngSha256: digestField(root, "pngSha256"),
    png: {
      width: positiveIntegerField(png, "width"),
      height: positiveIntegerField(png, "height"),
    },
    provenance: {
      path: stringField(provenance, "path"),
      sha256: digestField(provenance, "sha256"),
      document: requiredJsonValue(provenance, "document"),
    },
    config: requiredJsonValue(root, "config"),
    configSha256: digestField(root, "configSha256"),
    runtimeAssets: runtimeAssetsValue.map(parseRuntimeAsset),
  };
}

function parseRuntimeAsset(value: JsonValue): { path: string; sha256: string } {
  const asset = jsonRecord(value, "runtime asset");
  return { path: stringField(asset, "path"), sha256: digestField(asset, "sha256") };
}

function jsonRecord(value: JsonValue, label: string): { [key: string]: JsonValue } {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error(`Invalid ${label}: expected object`);
  }
  return value;
}

function requiredJsonValue(record: { [key: string]: JsonValue }, key: string): JsonValue {
  const value = record[key];
  if (value === undefined) throw new Error(`Mermaid pair manifest is missing ${key}`);
  return value;
}

function stringField(record: { [key: string]: JsonValue }, key: string): string {
  const value = requiredJsonValue(record, key);
  if (typeof value !== "string") throw new Error(`Mermaid pair manifest field ${key} is invalid`);
  return value;
}

function booleanField(record: { [key: string]: JsonValue }, key: string): boolean {
  const value = requiredJsonValue(record, key);
  if (typeof value !== "boolean") throw new Error(`Mermaid pair manifest field ${key} is invalid`);
  return value;
}

function digestField(record: { [key: string]: JsonValue }, key: string): string {
  const value = stringField(record, key);
  if (!/^[a-f0-9]{64}$/.test(value)) throw new Error(`Mermaid pair digest ${key} is invalid`);
  return value;
}

function positiveIntegerField(record: { [key: string]: JsonValue }, key: string): number {
  const value = requiredJsonValue(record, key);
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 1) {
    throw new Error(`Mermaid pair PNG dimension ${key} is invalid`);
  }
  return value;
}

function isJsonValue(value: JsonValue): boolean {
  if (
    value === null ||
    typeof value === "string" ||
    typeof value === "boolean" ||
    (typeof value === "number" && Number.isFinite(value))
  ) {
    return true;
  }
  if (Array.isArray(value)) return value.every(isJsonValue);
  if (typeof value !== "object") return false;
  return Object.values(value).every(isJsonValue);
}
