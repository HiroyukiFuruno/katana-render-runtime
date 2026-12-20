import fs from "node:fs";
import path from "node:path";
import { parse } from "@babel/parser";
import type {
  File,
  ObjectExpression,
  ObjectMethod,
  ObjectProperty,
  VariableDeclarator,
} from "@babel/types";
import {
  isArrayExpression,
  isIdentifier,
  isObjectExpression,
  isObjectMethod,
  isObjectProperty,
  isSpreadElement,
  isStringLiteral,
  isVariableDeclarator,
} from "@babel/types";
import type { RuntimeAssetKind } from "./runtime-asset-common";

export function runtimeAssetFreshnessEntries(
  source: string,
): readonly { kind: string; version: string; latestUrl: string }[] {
  const file = parse(source, {
    sourceType: "module",
    plugins: ["typescript"],
    errorRecovery: false,
  });
  const definitions = findDefinitions(file);
  const declaration = definitions[0];
  if (definitions.length !== 1 || declaration === undefined)
    throw new Error("Runtime asset DEFINITIONS declaration must be unique");
  return readDefinitions(declaration);
}

function findDefinitions(file: File): VariableDeclarator[] {
  const found: VariableDeclarator[] = [];
  for (const statement of file.program.body) {
    const declaration =
      statement.type === "VariableDeclaration"
        ? statement
        : statement.type === "ExportNamedDeclaration" &&
            statement.declaration?.type === "VariableDeclaration"
          ? statement.declaration
          : undefined;
    if (declaration === undefined) continue;
    for (const candidate of declaration.declarations)
      if (
        isVariableDeclarator(candidate) &&
        isIdentifier(candidate.id) &&
        candidate.id.name === "DEFINITIONS"
      )
        found.push(candidate);
  }
  return found;
}

function objectProperties(object: ObjectExpression): Map<string, ObjectProperty | ObjectMethod> {
  const properties = new Map<string, ObjectProperty | ObjectMethod>();
  for (const member of object.properties) {
    if (isSpreadElement(member)) throw new Error("Runtime asset object spreads are not supported");
    if (!isObjectProperty(member) && !isObjectMethod(member))
      throw new Error("Unsupported runtime asset member");
    if (member.computed || (!isIdentifier(member.key) && !isStringLiteral(member.key)))
      throw new Error("Runtime asset property names must be literal identifiers or strings");
    const key = member.key.type === "Identifier" ? member.key.name : member.key.value;
    if (properties.has(key)) throw new Error(`Duplicate runtime asset key: ${key}`);
    properties.set(key, member);
  }
  return properties;
}

function stringProperty(
  properties: Map<string, ObjectProperty | ObjectMethod>,
  key: string,
): string {
  const property = properties.get(key);
  if (property === undefined || !isObjectProperty(property) || !isStringLiteral(property.value))
    throw new Error(`Runtime asset ${key} must be a direct string literal`);
  if (property.value.value === "") throw new Error(`Runtime asset ${key} must not be empty`);
  return property.value.value;
}

function assetVersion(properties: Map<string, ObjectProperty | ObjectMethod>): string {
  const artifactVersion = stringProperty(properties, "version");
  const source = properties.get("source");
  if (source === undefined) return artifactVersion;
  if (!isObjectProperty(source) || !isObjectExpression(source.value))
    throw new Error("Runtime asset source must be an object literal");
  const sourceProperties = objectProperties(source.value);
  if (stringProperty(sourceProperties, "kind") !== "patched-upstream")
    throw new Error("Unsupported runtime asset source kind");
  return stringProperty(sourceProperties, "upstreamVersion");
}

function readDefinitions(
  declaration: VariableDeclarator,
): readonly { kind: string; version: string; latestUrl: string }[] {
  if (
    declaration.init === null ||
    declaration.init === undefined ||
    !isArrayExpression(declaration.init)
  )
    throw new Error("Runtime asset DEFINITIONS must be an array literal");
  const rows: { kind: string; version: string; latestUrl: string }[] = [];
  const kinds = new Set<string>();
  for (const element of declaration.init.elements) {
    if (element === null || element.type === "SpreadElement" || !isObjectExpression(element))
      throw new Error("Runtime asset definitions must be direct object literals");
    const properties = objectProperties(element);
    const kind = stringProperty(properties, "kind");
    if (kinds.has(kind)) throw new Error(`Duplicate runtime asset kind: ${kind}`);
    kinds.add(kind);
    rows.push({
      kind,
      version: assetVersion(properties),
      latestUrl: stringProperty(properties, "latestUrl"),
    });
  }
  if (rows.length === 0) throw new Error("Runtime asset DEFINITIONS must not be empty");
  return rows;
}

export const RuntimeAssetCatalogSource = {
  updatePinnedAsset(
    source: string,
    kind: RuntimeAssetKind,
    version: string,
    checksum: string,
  ): string {
    const updated = RuntimeAssetCatalogSource.replaceString(source, kind, "version", version);
    return RuntimeAssetCatalogSource.replaceString(updated, kind, "checksum", checksum);
  },
  replaceString(
    source: string,
    kind: RuntimeAssetKind,
    propertyName: "version" | "checksum",
    value: string,
  ): string {
    const block = source.match(
      new RegExp(`(\\{\\n\\s+kind: "${kind}",[\\s\\S]*?\\n\\s+\\},)`),
    )?.[1];
    if (block === undefined) throw new Error(`Runtime asset catalog entry not found: ${kind}`);
    const propertyPattern = new RegExp(`(\\s+${propertyName}: )"[^"]+"`);
    if (!propertyPattern.test(block))
      throw new Error(`Runtime asset catalog property not found: ${kind}.${propertyName}`);
    return source.replace(block, block.replace(propertyPattern, `$1"${value}"`));
  },
};

export function runFreshnessCatalogCli(argv: readonly string[]): void {
  const [flag, catalogArgument] = argv;
  if (argv.length !== 2 || flag !== "--freshness-catalog" || catalogArgument === undefined)
    throw new Error("Expected exactly --freshness-catalog <catalog.ts path>");
  const source = fs.readFileSync(path.resolve(catalogArgument), "utf8");
  process.stdout.write(`${JSON.stringify(runtimeAssetFreshnessEntries(source))}\n`);
}

if (import.meta.main) {
  try {
    runFreshnessCatalogCli(process.argv.slice(2));
  } catch (error) {
    process.stderr.write(`${error instanceof Error ? error.message : String(error)}\n`);
    process.exitCode = 1;
  }
}
