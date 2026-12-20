import { parseSync } from "@swc/core";
import { z } from "zod";
import { astObject, browserAstNodes } from "../runtime-bundles/runtime-unused-origin";
import { strictInputAst } from "./owned-strict-ast";
import { strictIdentifierOccurrence } from "./owned-strict-entry";
import { strictCliOptionsUsesVerified } from "./owned-strict-options";
import {
  STRICT_CLI_CONSTRUCTOR,
  STRICT_CLI_RUN,
  strictIdentifierBinding,
} from "./owned-strict-result";

export function strictCliRendererOwnershipVerified(module: Record<string, unknown>): boolean {
  const nodes = browserAstNodes(module),
    classes = nodes.filter(
      ({ node }) =>
        node.type === "ClassDeclaration" &&
        astObject.parse(node.identifier).value === "MermaidDiagramUpdate",
    );
  const klass = classes[0]?.node;
  if (
    classes.length !== 1 ||
    !klass ||
    z.array(astObject).parse(klass.decorators).length !== 0 ||
    klass.superClass !== null
  )
    return false;
  const members = z.array(astObject).parse(klass.body),
    ctors = members.filter((node) => node.type === "Constructor"),
    runs = members.filter(
      (node) => node.type === "ClassMethod" && astObject.parse(node.key).value === "run",
    ),
    options = members.filter((node) => astObject.safeParse(node.key).data?.value === "options");
  const ctor = ctors[0],
    run = runs[0];
  if (
    ctors.length !== 1 ||
    runs.length !== 1 ||
    !ctor ||
    !run ||
    options.length !== 1 ||
    options[0]?.type !== "ClassProperty" ||
    !strictCliMemberShape(
      options[0],
      "class MermaidDiagramUpdate { private options: CliParsedOptions; }",
      "ClassProperty",
    ) ||
    !strictCliMemberShape(ctor, STRICT_CLI_CONSTRUCTOR, "Constructor") ||
    !strictCliMemberShape(run, STRICT_CLI_RUN, "ClassMethod")
  )
    return false;
  const entry = z.array(astObject).parse(module.body).at(-1),
    entryClass = browserAstNodes(entry).find(
      ({ node }) => node.type === "Identifier" && node.value === "MermaidDiagramUpdate",
    )?.node,
    classUses = nodes.filter(
      ({ node }) => node.type === "Identifier" && node.value === "MermaidDiagramUpdate",
    );
  return (
    strictIdentifierBinding(klass.identifier, entryClass) &&
    classUses.length === 2 &&
    classUses.every(
      ({ node }) =>
        strictIdentifierOccurrence(node, klass.identifier) ||
        strictIdentifierOccurrence(node, entryClass),
    ) &&
    strictCliConstructorBindingVerified(ctor) &&
    strictCliRendererBindingVerified(nodes, run) &&
    strictCliOptionsUsesVerified(klass, ctor, run)
  );
}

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

function strictCliConstructorBindingVerified(ctor: Record<string, unknown>): boolean {
  const params = z.array(astObject).parse(ctor.params),
    parameter = params[0]?.pat,
    uses = browserAstNodes(ctor).filter(
      ({ node }) =>
        node.type === "Identifier" && node.value === "options" && node.ctxt !== undefined,
    );
  return (
    params.length === 1 &&
    uses.length === 5 &&
    uses.every(({ node }) => strictIdentifierBinding(parameter, node))
  );
}

function strictCliRendererBindingVerified(
  nodes: ReturnType<typeof browserAstNodes>,
  run: Record<string, unknown>,
): boolean {
  const imports = nodes.filter(
      ({ node }) =>
        node.type === "ImportDeclaration" &&
        astObject.parse(node.source).value === "./official-renderer" &&
        node.typeOnly === false,
    ),
    bindings = imports
      .flatMap(({ node }) => z.array(astObject).parse(node.specifiers))
      .filter(
        (specifier) =>
          astObject.parse(specifier.local).value === "OfficialMermaidRenderer" &&
          specifier.type === "ImportSpecifier" &&
          specifier.isTypeOnly === false &&
          (specifier.imported === null ||
            astObject.parse(specifier.imported).value === "OfficialMermaidRenderer"),
      ),
    calls = browserAstNodes(run).filter(
      ({ node }) =>
        node.type === "NewExpression" &&
        astObject.parse(node.callee).value === "OfficialMermaidRenderer",
    );
  const imported = bindings[0]?.local,
    call = calls[0]?.node;
  if (
    bindings.length !== 1 ||
    calls.length !== 1 ||
    !imported ||
    !call ||
    !strictIdentifierBinding(imported, call.callee)
  )
    return false;
  const types = nodes
      .filter(
        ({ node }) =>
          node.type === "TsTypeReference" &&
          astObject.safeParse(node.typeName).data?.value === "OfficialMermaidRenderer",
      )
      .map(({ node }) => node.typeName),
    allowed = [imported, call.callee, ...types],
    uses = nodes.filter(
      ({ node }) => node.type === "Identifier" && node.value === "OfficialMermaidRenderer",
    );
  return (
    uses.length === allowed.length &&
    uses.every(({ node }) =>
      allowed.some((reference) => strictIdentifierOccurrence(node, reference)),
    )
  );
}
