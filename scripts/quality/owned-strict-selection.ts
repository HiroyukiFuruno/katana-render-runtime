import fs from "node:fs";
import { parseSync } from "@swc/core";
import { astObject, browserAstNodes } from "../runtime-bundles/runtime-unused-origin";
import { reviewedSplitRuntimeAssetTestCommands } from "./owned-asset-commands";
import { MATHJAX_UNUSED_AUDIT_SOURCE, UNUSED_AUDIT } from "./owned-asset-paths";
import { add, type ContractContext, read } from "./owned-context";
import { MATHJAX_UNUSED_INPUTS } from "./owned-input-sets";
import { sha } from "./owned-source-safety";
import { STRICT_INPUT_CALLS, strictInputAst, strictInputExpression } from "./owned-strict-ast";
import { strictInputFactoryVerified } from "./owned-strict-factory";
import { strictResolverCallVerified } from "./owned-strict-resolver";
import { safeFile } from "./owned-type-projects";
import { unitRegistered } from "./owned-unit-lane";

function officialStrictInputSelectionVerified(context: ContractContext): boolean {
  try {
    const resolver = "scripts/mermaid/official-renderer-asset-inputs.ts";
    if (
      !strictResolverImportVerified(
        context.root,
        MATHJAX_UNUSED_AUDIT_SOURCE,
        "./unused-audit",
        "auditRuntimeUnused",
      ) ||
      !strictResolverImportVerified(
        context.root,
        UNUSED_AUDIT,
        "./runtime-unused-contexts",
        "runtimeUnusedContexts",
      )
    )
      return false;
    const critical = MATHJAX_UNUSED_INPUTS;
    if (critical.some((name) => !context.visible.has(name) || !context.tracked.has(name)))
      return false;
    if (
      sha(fs.readFileSync(safeFile(context.root, resolver))) !==
      "ec55f7a3de65b06a8c1bbd3e4ec80b2e97c7ae39f7d41db2bfbdca9c961ef90d"
    )
      return false;
    if (
      !STRICT_INPUT_CALLS.every(([sourcePath, expression]) =>
        strictInputCallVerified(context.root, sourcePath, expression),
      )
    )
      return false;
    if (
      !strictResolverImportVerified(
        context.root,
        "scripts/mermaid/diagram-update.ts",
        "./official-renderer-asset-inputs",
      ) ||
      !strictResolverImportVerified(
        context.root,
        "scripts/runtime-bundles/runtime-unused-contexts.ts",
        "../mermaid/official-renderer-asset-inputs",
      )
    )
      return false;
    if (
      !unitRegistered(
        context,
        "scripts/runtime-bundles/runtime-unused-check_test.ts",
        "bun",
        context.local,
      ) ||
      !unitRegistered(
        context,
        "scripts/runtime-bundles/runtime-unused-check_test.ts",
        "bun",
        context.ci,
      )
    )
      return false;
    if (reviewedSplitRuntimeAssetTestCommands(context) === undefined) return false;
    return strictInputFactoryVerified(context.root);
  } catch {
    return false;
  }
}

function strictResolverImportVerified(
  root: string,
  sourcePath: string,
  importPath: string,
  target = "resolveOfficialRendererAssetInputs",
): boolean {
  const imports = parseSync(read(root, sourcePath), { syntax: "typescript" }).body.filter(
    (node) =>
      node.type === "ImportDeclaration" && node.source.value === importPath && !node.typeOnly,
  );
  const bindings = imports.flatMap((node) =>
    node.type === "ImportDeclaration"
      ? node.specifiers.filter(
          (item) => target === "resolveOfficialRendererAssetInputs" || item.local.value === target,
        )
      : [],
  );
  return (
    bindings.length === 1 &&
    bindings[0]?.type === "ImportSpecifier" &&
    !bindings[0].isTypeOnly &&
    bindings[0].local.value === target &&
    (bindings[0].imported === null ||
      (bindings[0].imported?.type === "Identifier" && bindings[0].imported.value === target))
  );
}

export function auditedStrictInputSelection(context: ContractContext): boolean {
  const verified = officialStrictInputSelectionVerified(context);
  if (!verified)
    add(context, "mathjax-unused-input-selection-unverified", MATHJAX_UNUSED_AUDIT_SOURCE);
  return verified;
}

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
