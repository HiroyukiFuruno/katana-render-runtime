import { z } from "zod";
import {
  astObject,
  astSpan,
  browserAstNodes,
  pageIdentifier,
} from "../runtime-bundles/runtime-unused-origin";
import { strictCliMemberShape } from "./owned-strict-bindings";
import {
  STRICT_CLI_OPTION_FIELDS,
  STRICT_CLI_PRE_RENDER_MEMBERS,
  STRICT_CLI_THIS_MEMBERS,
} from "./owned-strict-members";

function strictCliPreRenderMembersVerified(klass: Record<string, unknown>): boolean {
  const members = z.array(astObject).parse(klass.body);
  return STRICT_CLI_PRE_RENDER_MEMBERS.every(([name, source]) => {
    const actual = members.filter(
      (node) => node.type === "ClassMethod" && astObject.parse(node.key).value === name,
    );
    return (
      actual.length === 1 && !!actual[0] && strictCliMemberShape(actual[0], source, "ClassMethod")
    );
  });
}

export function strictCliOptionsUsesVerified(
  klass: Record<string, unknown>,
  ctor: Record<string, unknown>,
  run: Record<string, unknown>,
): boolean {
  if (!strictCliPreRenderMembersVerified(klass)) return false;
  const nodes = browserAstNodes(klass),
    members = nodes.filter(({ node }) => node.type === "MemberExpression"),
    receivers = members.filter(
      ({ node }) => astObject.parse(node.object).type === "ThisExpression",
    ),
    thisUses = nodes.filter(({ node }) => node.type === "ThisExpression");
  if (
    !thisUses.every(({ node }) =>
      receivers.some(
        ({ node: member }) =>
          strictNodeOccurrence(node, member.object) &&
          astObject.parse(member.property).type === "Identifier" &&
          STRICT_CLI_THIS_MEMBERS.has(String(astObject.parse(member.property).value)),
      ),
    )
  )
    return false;
  const options = receivers.filter(
      ({ node }) => astObject.parse(node.property).value === "options",
    ),
    fields = members.filter(
      ({ node }) =>
        options.some(({ node: option }) => strictNodeOccurrence(option, node.object)) &&
        astObject.parse(node.property).type === "Identifier" &&
        STRICT_CLI_OPTION_FIELDS.has(String(astObject.parse(node.property).value)),
    ),
    ctorWrite = browserAstNodes(ctor).find(
      ({ node }) => node.type === "AssignmentExpression",
    )?.node,
    renderer = browserAstNodes(run).find(
      ({ node }) =>
        node.type === "NewExpression" &&
        astObject.parse(node.callee).value === "OfficialMermaidRenderer",
    )?.node,
    argument = z.array(astObject).parse(renderer?.arguments)[0]?.expression;
  if (
    !options.every(
      ({ node }) =>
        strictNodeOccurrence(node, ctorWrite?.left) ||
        strictNodeOccurrence(node, argument) ||
        fields.some(({ node: field }) => strictNodeOccurrence(node, field.object)),
    )
  )
    return false;
  const allowed = browserAstNodes([ctor, run]).filter(
    ({ node }) =>
      node.type === "AssignmentExpression" &&
      browserAstNodes(node.left).some(({ node: candidate }) =>
        options.some(({ node: option }) => strictNodeOccurrence(option, candidate)),
      ),
  );
  const writes = nodes.filter(
    ({ node }) =>
      node.type === "AssignmentExpression" ||
      node.type === "UpdateExpression" ||
      node.type === "ForOfStatement" ||
      node.type === "ForInStatement" ||
      (node.type === "UnaryExpression" && node.operator === "delete"),
  );
  return writes.every(
    ({ node }) =>
      !browserAstNodes(node.left ?? node.argument).some(({ node: candidate }) =>
        options.some(({ node: option }) => strictNodeOccurrence(option, candidate)),
      ) || allowed.some(({ node: write }) => strictNodeOccurrence(write, node)),
  );
}

function strictNodeOccurrence(node: unknown, expected: unknown): boolean {
  const actual = astObject.safeParse(node),
    reference = astObject.safeParse(expected);
  if (!actual.success || !reference.success || actual.data.type !== reference.data.type)
    return false;
  const span = astSpan.safeParse(actual.data.span),
    at = astSpan.safeParse(reference.data.span);
  return (
    span.success && at.success && span.data.start === at.data.start && span.data.end === at.data.end
  );
}

export function strictCliArgvBindingVerified(
  owner: Record<string, unknown>,
  call: Record<string, unknown>,
): boolean {
  const params = z.array(astObject).parse(owner.params),
    args = z.array(astObject).parse(call.arguments);
  if (params.length !== 1 || !params[0] || !args[0]) return false;
  const parameter = pageIdentifier.parse(params[0].pat),
    argument = pageIdentifier.parse(args[0].expression);
  return (
    parameter.value === "argv" &&
    argument.value === parameter.value &&
    argument.ctxt === parameter.ctxt
  );
}
