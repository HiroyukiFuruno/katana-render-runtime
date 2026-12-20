import { parseSync } from "@swc/core";
import { z } from "zod";
import {
  astObject,
  browserAstNodes,
  pageIdentifier,
} from "../runtime-bundles/runtime-unused-origin";
import { strictInputAst } from "./owned-strict-ast";

export function strictCliMemberShape(
  node: Record<string, unknown>,
  source: string,
  type: string,
): boolean {
  const expected = browserAstNodes(parseSync(source, { syntax: "typescript" })).find(
    ({ node: candidate }) => candidate.type === type,
  )?.node;
  return strictInputAst(node) === strictInputAst(expected);
}

export function strictIdentifierBinding(declaration: unknown, reference: unknown): boolean {
  const binding = pageIdentifier.safeParse(declaration),
    use = pageIdentifier.safeParse(reference);
  return (
    binding.success &&
    use.success &&
    binding.data.value === use.data.value &&
    binding.data.ctxt === use.data.ctxt
  );
}

export function strictIdentifierOccurrence(node: unknown, expected: unknown): boolean {
  const actual = pageIdentifier.parse(node),
    reference = pageIdentifier.parse(expected);
  return (
    actual.value === reference.value &&
    actual.ctxt === reference.ctxt &&
    actual.span.start === reference.span.start &&
    actual.span.end === reference.span.end
  );
}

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
