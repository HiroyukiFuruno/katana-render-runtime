import { parseSync } from "@swc/core";
import { MATHJAX_GLOBAL } from "./mathjax-module-schema";
import { astObject, astSpan, browserAstNodes } from "./runtime-unused-origin";

export function findGlobalAssignment(
  code: string,
  nodes: ReturnType<typeof browserAstNodes>,
): {
  start: number;
  end: number;
  memberStart: number;
  memberEnd: number;
} {
  const writes = nodes.filter(({ node }) => {
    if (node.type !== "AssignmentExpression" || node.operator !== "=") return false;
    const left = astObject.safeParse(node.left);
    if (!left.success || left.data.type !== "MemberExpression") return false;
    const object = astObject.safeParse(left.data.object);
    const property = astObject.safeParse(left.data.property);
    return (
      object.success &&
      property.success &&
      object.data.type === "Identifier" &&
      object.data.value === "globalThis" &&
      property.data.type === "Identifier" &&
      property.data.value === MATHJAX_GLOBAL
    );
  });
  if (writes.length !== 1) throw new Error("missing/ambiguous MathJax global assignment");
  const write = writes[0]?.node;
  if (!write) throw new Error("missing MathJax global assignment");
  const left = astObject.parse(write.left);
  const right = astObject.parse(write.right);
  if (left.type !== "MemberExpression" || right.type !== "FunctionExpression")
    throw new Error("changed MathJax global assignment");
  const span = astSpan.parse(write.span);
  const member = astSpan.parse(left.span);
  const bytes = Buffer.from(code);
  const offset = (at: number) =>
    new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(0, at - 1)).length;
  const memberStart = offset(member.start);
  const memberEnd = offset(member.end);
  if (code.slice(memberStart, memberEnd) !== `globalThis.${MATHJAX_GLOBAL}`)
    throw new Error("changed MathJax global target");
  return {
    start: offset(span.start),
    end: offset(span.end),
    memberStart,
    memberEnd,
  };
}

export function staticImports(code: string): string[] {
  const ast = parseSync(code, { syntax: "ecmascript" });
  const nodes = browserAstNodes(ast).map(({ node }) => node);
  if (
    nodes.some((node) => {
      if (node.type !== "CallExpression") return false;
      const callee = astObject.safeParse(node.callee);
      return (
        callee.success &&
        (callee.data.type === "Import" ||
          (callee.data.type === "Identifier" && callee.data.value === "require"))
      );
    })
  )
    throw new Error("MathJax raw source has dynamic/CJS import");
  return nodes
    .filter((node) => node.type === "ImportDeclaration")
    .map((node) => {
      const source = astObject.parse(node.source);
      if (source.type !== "StringLiteral" || typeof source.value !== "string")
        throw new Error("unknown MathJax static import");
      return source.value;
    });
}

export function assertNoModuleTail(nodes: ReturnType<typeof browserAstNodes>): void {
  if (
    nodes.some(
      ({ node }) =>
        node.type === "ImportDeclaration" ||
        (typeof node.type === "string" && node.type.startsWith("Export")),
    )
  )
    throw new Error("MathJax output retains module syntax");
  if (
    nodes.some(({ node }) => {
      if (node.type !== "CallExpression") return false;
      const callee = astObject.safeParse(node.callee);
      return callee.success && callee.data.type === "Import";
    })
  )
    throw new Error("MathJax output retains dynamic import");
}
