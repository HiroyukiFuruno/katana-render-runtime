import { parseSync } from "@swc/core";
import { z } from "zod";
import {
  astObject,
  browserAstNodes,
  pageIdentifier,
} from "../runtime-bundles/runtime-unused-origin";
import { strictInputAst, strictInputExpression } from "./owned-strict-ast";
import { STRICT_CLI_ENTRY } from "./owned-strict-resolver";
import { strictIdentifierBinding } from "./owned-strict-result";

export function strictCliHelpReceiver(methods: ReturnType<typeof browserAstNodes>): unknown {
  const owners = methods.filter(
    ({ node, method }) => node.type === "MethodProperty" && method === "exitIfHelp",
  );
  if (owners.length !== 1 || !owners[0]) return undefined;
  const owner = owners[0].node,
    statements = z.array(astObject).parse(astObject.parse(owner.body).stmts),
    test = statements[0];
  if (
    statements.length !== 1 ||
    test?.type !== "IfStatement" ||
    test.alternate !== null ||
    strictInputAst(test.test) !== strictInputAst(strictInputExpression('argv.includes("--help")'))
  )
    return undefined;
  const branch = z.array(astObject).parse(astObject.parse(test.consequent).stmts);
  const log = astObject.parse(branch[0]?.expression),
    exit = astObject.parse(branch[1]?.expression);
  if (
    branch.length !== 2 ||
    branch.some((statement) => statement.type !== "ExpressionStatement") ||
    strictInputAst(log.callee) !==
      strictInputAst(astObject.parse(strictInputExpression('console.log("help")')).callee) ||
    strictInputAst(exit) !== strictInputAst(strictInputExpression("process.exit(0)"))
  )
    return undefined;
  const params = z.array(astObject).parse(owner.params),
    references = browserAstNodes(test.test).filter(
      ({ node }) => node.type === "Identifier" && node.value === "argv",
    );
  if (params.length !== 1 || !params[0] || references.length !== 1 || !references[0])
    return undefined;
  const binding = pageIdentifier.parse(params[0].pat),
    receiver = pageIdentifier.parse(references[0].node);
  return binding.value === "argv" && receiver.ctxt === binding.ctxt
    ? astObject.parse(exit.callee).object
    : undefined;
}

export function strictCliEntryVerified(
  module: Record<string, unknown>,
  parser: Record<string, unknown>,
): Record<string, unknown> | undefined {
  const statements = z.array(astObject).parse(module.body),
    entry = statements.at(-1);
  const expected = parseSync(STRICT_CLI_ENTRY, { syntax: "typescript" }).body[0];
  if (!entry || strictInputAst(entry) !== strictInputAst(expected)) return undefined;
  const nodes = browserAstNodes(entry),
    receiver = nodes.find(
      ({ node }) => node.type === "Identifier" && node.value === "CliOptions",
    )?.node;
  const binding = pageIdentifier.parse(parser.id),
    actual = pageIdentifier.parse(receiver);
  if (binding.ctxt !== actual.ctxt) return undefined;
  const allowed = [
    parser.id,
    ...browserAstNodes(parser.init)
      .filter(({ node }) => node.type === "Identifier" && node.value === "CliOptions")
      .map(({ node }) => node),
    receiver,
  ];
  const uses = browserAstNodes(module).filter(
    ({ node }) => node.type === "Identifier" && node.value === "CliOptions",
  );
  return uses.length === allowed.length &&
    uses.every(
      ({ node }) =>
        strictIdentifierBinding(parser.id, node) &&
        allowed.some((reference) => strictIdentifierOccurrence(node, reference)),
    )
    ? entry
    : undefined;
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
