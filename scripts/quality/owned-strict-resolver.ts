import { z } from "zod";
import {
  astObject,
  browserAstNodes,
  pageIdentifier,
} from "../runtime-bundles/runtime-unused-origin";
import { strictCliInputReceiversVerified } from "./owned-strict-cli";
import { strictIdentifierOccurrence } from "./owned-strict-entry";
import { strictResolverDirectPrefixVerified } from "./owned-strict-factory";

export const STRICT_CONTEXT_SELECTION_PREFIX = `
for (const binding of officialStrictConsumerRoute) {
  const source = readUnusedPhysicalSource(root, binding.sourcePath),
    previous = raw.get(binding.sourcePath);
  if (previous && previous.sha256 !== source.sha256)
    throw new Error("changed official strict owned input");
  raw.set(binding.sourcePath, source);
}
const programs = inspectOfficialStrictPrograms(raw);
`;

export function strictResolverCallVerified(
  module: Record<string, unknown>,
  call: Record<string, unknown>,
  sourcePath: string,
): boolean {
  const importPath =
    sourcePath === "scripts/mermaid/diagram-update.ts"
      ? "./official-renderer-asset-inputs"
      : "../mermaid/official-renderer-asset-inputs";
  const imports = browserAstNodes(module).filter(
    ({ node }) =>
      node.type === "ImportDeclaration" &&
      astObject.parse(node.source).value === importPath &&
      node.typeOnly === false,
  );
  const specifiers = imports.flatMap(({ node }) => z.array(astObject).parse(node.specifiers));
  const imported = specifiers[0]?.local;
  if (specifiers.length !== 1 || !imported) return false;
  const binding = pageIdentifier.parse(imported),
    receiver = pageIdentifier.parse(call.callee);
  if (binding.value !== receiver.value || binding.ctxt !== receiver.ctxt) return false;
  const uses = browserAstNodes(module).filter(
    ({ node }) => node.type === "Identifier" && node.value === binding.value,
  );
  if (
    uses.length !== 2 ||
    !uses.every(
      ({ node }) =>
        strictIdentifierOccurrence(node, imported) || strictIdentifierOccurrence(node, call.callee),
    )
  )
    return false;
  return (
    strictResolverDirectPrefixVerified(module, call, sourcePath) &&
    (sourcePath !== "scripts/mermaid/diagram-update.ts" ||
      strictCliInputReceiversVerified(module, call))
  );
}

export const STRICT_CLI_ENTRY = `if (import.meta.main)
  new MermaidDiagramUpdate(CliOptions.parse(process.argv.slice(2))).run().catch((error: Error) => {
    console.error(error.message);
    process.exit(1);
  });`;

export function strictInputOsImport(nodes: ReturnType<typeof browserAstNodes>): unknown {
  const imports = nodes.filter(
    ({ node }) =>
      node.type === "ImportDeclaration" &&
      astObject.parse(node.source).value === "node:os" &&
      node.typeOnly === false,
  );
  const specifiers = imports.flatMap(({ node }) => z.array(astObject).parse(node.specifiers));
  const imported = specifiers[0]?.local;
  if (specifiers.length !== 1 || specifiers[0]?.type !== "ImportDefaultSpecifier" || !imported)
    return undefined;
  return imported;
}
