import { parseSync } from "@swc/core";
import {
  MATHJAX_UNUSED_AUDIT_SOURCE,
  MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
  UNUSED_AUDIT,
} from "./owned-asset-paths";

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
