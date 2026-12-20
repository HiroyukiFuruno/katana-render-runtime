import { parseSync } from "@swc/core";
import { astObject, browserAstNodes } from "../runtime-bundles/runtime-unused-origin";
import {
  MATHJAX_UNUSED_AUDIT_SOURCE,
  MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
  UNUSED_AUDIT,
} from "./owned-asset-paths";
import { read } from "./owned-context";
import { strictResolverCallVerified } from "./owned-strict-resolver";

export function strictInputAst(node: unknown): string {
  return JSON.stringify(node, (key, value: unknown) =>
    ["span", "ctxt", "bodyCtxt", "raw"].includes(key)
      ? undefined
      : key === "spread" && value !== null
        ? true
        : value,
  );
}

export function strictStandardGateCommandVerified(
  body: string,
  inputSelectionVerified: boolean,
): boolean {
  return (
    inputSelectionVerified &&
    body.split("\n").some((line) => line.trim() === MATHJAX_UNUSED_STANDARD_GATE_COMMAND)
  );
}

export function strictInputExpression(code: string) {
  const statement = parseSync(`(${code});`, { syntax: "typescript" }).body[0];
  if (
    statement?.type !== "ExpressionStatement" ||
    statement.expression.type !== "ParenthesisExpression"
  )
    throw new Error("unknown strict input expression");
  return statement.expression.expression;
}

export const STRICT_INPUT_CALLS = [
  [
    "scripts/mermaid/diagram-update.ts",
    "resolveOfficialRendererAssetInputs(argv, { ...process.env }, process.cwd(), os.homedir())",
  ],
  [
    "scripts/runtime-bundles/runtime-unused-contexts.ts",
    "resolveOfficialRendererAssetInputs(inputs.argv, inputs.env, inputs.cwd, inputs.home)",
  ],
  [
    "scripts/runtime-bundles/runtime-unused-contexts.ts",
    "officialStrictUnusedContext(root, raw, inputs)",
  ],
  [UNUSED_AUDIT, "runtimeUnusedContexts(root, inputs)"],
  [
    MATHJAX_UNUSED_AUDIT_SOURCE,
    "auditRuntimeUnused(root, directory, actualOfficialStrictInputs())",
  ],
] as const;

export function strictInputCallVerified(
  root: string,
  sourcePath: string,
  expression: string,
): boolean {
  const expected = astObject.parse(strictInputExpression(expression));
  const callee = strictInputAst(expected.callee);
  const module = parseSync(read(root, sourcePath), { syntax: "typescript" });
  const nodes = browserAstNodes(module);
  const actual = nodes.filter(
    ({ node }) =>
      node.type === "CallExpression" &&
      strictInputAst(node.callee) === callee &&
      strictInputAst(node) === strictInputAst(expected),
  );
  const call = actual[0]?.node;
  if (actual.length !== 1 || !call) return false;
  // 引数の形を先に一致させても、同名のlocal bindingは正規importにはならない。
  if (
    astObject.parse(expected.callee).value === "resolveOfficialRendererAssetInputs" &&
    !strictResolverCallVerified(astObject.parse(module), call, sourcePath)
  )
    return false;
  return true;
}
