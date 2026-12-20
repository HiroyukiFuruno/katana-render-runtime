import { parseSync } from "@swc/core";
import { z } from "zod";
import {
  astObject,
  browserAstNodes,
  pageIdentifier,
} from "../runtime-bundles/runtime-unused-origin";
import { read } from "./owned-context";
import { strictInputAst, strictInputExpression } from "./owned-strict-ast";
import { strictInputOsImport } from "./owned-strict-bindings";
import { STRICT_CONTEXT_SELECTION_PREFIX } from "./owned-strict-signatures";
import { strictInputFactoryGlobalUsesVerified } from "./owned-strict-uses";

export function strictResolverDirectPrefixVerified(
  module: Record<string, unknown>,
  call: Record<string, unknown>,
  sourcePath: string,
): boolean {
  const cli = sourcePath === "scripts/mermaid/diagram-update.ts";
  const owners = browserAstNodes(module).filter(({ node, method }) =>
    cli
      ? node.type === "MethodProperty" && method === "parse"
      : node.type === "FunctionDeclaration" &&
        astObject.parse(node.identifier).value === "officialStrictUnusedContext",
  );
  if (owners.length !== 1 || !owners[0]) return false;
  const statements = z.array(astObject).parse(astObject.parse(owners[0].node.body).stmts);
  const at = cli ? 1 : 2;
  const statement = statements[at];
  if (statement?.type !== "VariableDeclaration" || statement.kind !== "const") return false;
  const declarations = z.array(astObject).parse(statement.declarations);
  const selected = declarations[0];
  if (
    declarations.length !== 1 ||
    JSON.stringify(selected?.init) !== JSON.stringify(call) ||
    astObject.parse(selected?.id).value !== (cli ? "assetInputs" : "selected")
  )
    return false;
  const prefix = parseSync(cli ? "CliOptions.exitIfHelp(argv);" : STRICT_CONTEXT_SELECTION_PREFIX, {
    syntax: "typescript",
  }).body;
  return strictInputAst(statements.slice(0, at)) === strictInputAst(prefix);
}

export function strictInputFactoryVerified(root: string): boolean {
  const nodes = browserAstNodes(
    parseSync(read(root, "scripts/runtime-bundles/runtime-unused-contexts.ts"), {
      syntax: "typescript",
    }),
  );
  const factories = nodes.filter(
    ({ node }) =>
      node.type === "FunctionDeclaration" &&
      astObject.parse(node.identifier).value === "actualOfficialStrictInputs",
  );
  const returns = browserAstNodes(factories[0]?.node).filter(
    ({ node }) => node.type === "ReturnStatement",
  );
  return (
    factories.length === 1 &&
    strictInputFactoryScopeVerified(nodes, factories[0]?.node) &&
    returns.length === 1 &&
    strictInputAst(returns[0]?.node.argument) ===
      strictInputAst(
        strictInputExpression(
          "{ argv: process.argv.slice(2), env: process.env, cwd: process.cwd(), home: os.homedir() }",
        ),
      )
  );
}

function strictInputFactoryScopeVerified(
  nodes: ReturnType<typeof browserAstNodes>,
  factory: Record<string, unknown> | undefined,
): boolean {
  if (
    !factory ||
    z.array(astObject).parse(factory.params).length !== 0 ||
    z.array(astObject).parse(astObject.parse(factory.body).stmts).length !== 1
  )
    return false;
  const imported = strictInputOsImport(nodes);
  if (!imported) return false;
  const binding = pageIdentifier.parse(imported);
  const actual = browserAstNodes(factory).filter(
    ({ node }) => node.type === "Identifier" && ["os", "process"].includes(String(node.value)),
  );
  return (
    strictInputFactoryGlobalUsesVerified(nodes, actual, imported) &&
    actual.every(({ node }) => {
      const receiver = pageIdentifier.parse(node);
      return receiver.value === "process"
        ? receiver.ctxt === 1
        : receiver.value === binding.value && receiver.ctxt === binding.ctxt;
    })
  );
}
