import { astObject, browserAstNodes } from "./runtime-unused-origin";

export function strictPageMember({ node }: { node: Record<string, unknown> }) {
  return (
    node.type === "MemberExpression" &&
    astObject.parse(node.object).type === "Identifier" &&
    astObject.parse(node.object).value === "page"
  );
}

export function strictPageApi(node: Record<string, unknown>): string {
  const property = astObject.parse(node.property);
  if (property.type === "Computed") throw new Error("computed official strict page API");
  if (
    property.type !== "Identifier" ||
    !["evaluate", "setViewportSize"].includes(String(property.value))
  )
    throw new Error("unknown official strict page API");
  return String(property.value);
}

export function strictPageUse(
  owner: Record<string, unknown>,
  member: Record<string, unknown>,
): "call" | "read" {
  return browserAstNodes(owner).some(
    ({ node }) =>
      node.type === "CallExpression" && JSON.stringify(node.callee) === JSON.stringify(member),
  )
    ? "call"
    : "read";
}
