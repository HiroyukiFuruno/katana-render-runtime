import { z } from "zod";
import {
  astObject,
  browserAstNodes,
  pageIdentifier,
} from "../runtime-bundles/runtime-unused-origin";
import { strictIdentifierOccurrence } from "./owned-strict-bindings";
import { strictCliInputReceiversVerified } from "./owned-strict-cli";
import { strictResolverDirectPrefixVerified } from "./owned-strict-factory";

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
