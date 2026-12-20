import { parseSync } from "@swc/core";
import { z } from "zod";
import {
  astObject,
  browserAstNodes,
  pageIdentifier,
} from "../runtime-bundles/runtime-unused-origin";
import { strictInputAst } from "./owned-strict-ast";
import { strictIdentifierOccurrence } from "./owned-strict-bindings";

export function strictInputFactoryGlobalUsesVerified(
  nodes: ReturnType<typeof browserAstNodes>,
  receivers: ReturnType<typeof browserAstNodes>,
  imported: unknown,
): boolean {
  const guards = nodes.filter(
    ({ node }) =>
      node.type === "FunctionDeclaration" &&
      astObject.parse(node.identifier).value === "officialMermaidUnusedContext",
  );
  if (guards.length !== 1 || !guards[0]) return false;
  const first = z.array(astObject).parse(astObject.parse(guards[0].node.body).stmts)[0];
  const expected = parseSync(
    'if (fs.realpathSync(process.cwd()) !== root) throw new Error("browser provider root mismatch");',
    { syntax: "typescript" },
  ).body[0];
  if (strictInputAst(first) !== strictInputAst(expected)) return false;
  const guardProcess = browserAstNodes(first).filter(
    ({ node }) => node.type === "Identifier" && node.value === "process",
  );
  const allowed = [
    imported,
    ...receivers.map(({ node }) => node),
    ...guardProcess.map(({ node }) => node),
  ];
  // 実factoryの4参照、os import、既存root guard以外のalias・代入・member変更は拒否する。
  return (
    guardProcess.length === 1 &&
    pageIdentifier.parse(guardProcess[0]?.node).ctxt === 1 &&
    strictInputGlobalUsesVerified(nodes, allowed)
  );
}

export function strictInputGlobalUsesVerified(
  nodes: ReturnType<typeof browserAstNodes>,
  allowed: readonly unknown[],
): boolean {
  if (
    nodes.some(
      ({ node }) =>
        node.type === "Identifier" &&
        ["globalThis", "global", "Reflect", "window", "self"].includes(String(node.value)),
    )
  )
    return false;
  const uses = nodes.filter(
    ({ node }) => node.type === "Identifier" && ["os", "process"].includes(String(node.value)),
  );
  return (
    uses.length === allowed.length &&
    uses.every(({ node }) => {
      const receiver = pageIdentifier.parse(node);
      return (
        (receiver.value !== "process" || receiver.ctxt === 1) &&
        allowed.some((reference) => strictIdentifierOccurrence(node, reference))
      );
    })
  );
}
