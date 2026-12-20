import fs from "node:fs";
import { parseSync } from "@swc/core";
import { z } from "zod";
import { astObject, browserAstNodes } from "../runtime-bundles/runtime-unused-origin";
import type { ContractContext } from "./owned-context";
import { playwrightConfigVerified, playwrightTestSourceVerified } from "./owned-playwright-config";
import {
  PLAYWRIGHT_CONFIG,
  PLAYWRIGHT_CONFIG_HELPER,
  PLAYWRIGHT_CONFIG_HELPER_AST,
  PLAYWRIGHT_MACOS_CONFIG,
  PLAYWRIGHT_MACOS_CONFIG_AST,
  PLAYWRIGHT_MACOS_PRODUCER_TEST,
  PLAYWRIGHT_TESTS,
} from "./owned-playwright-paths";
import { strictInputAst } from "./owned-strict-ast";
import { safeFile } from "./owned-type-projects";

export function playwrightDescribeCallee(callee: Record<string, unknown>): boolean {
  if (callee.type !== "MemberExpression") return false;
  const object = astObject.parse(callee.object),
    property = astObject.parse(callee.property);
  return object.type === "Identifier" && object.value === "test" && property.value === "describe";
}
export function geometryTableVerified(
  module: unknown,
  tableName: string,
  fieldName: string,
  expected: readonly string[],
): boolean {
  const table = geometryTableValues(module, tableName, fieldName);
  if (table.length !== expected.length) return false;
  if (!expected.every((value) => table.includes(value))) return false;
  const loops = browserAstNodes(module).filter(({ node }) => node.type === "ForOfStatement");
  return loops.some(({ node }) => {
    const right = astObject.parse(node.right);
    const left = astObject.parse(node.left);
    const binding = z.array(astObject).parse(left.declarations ?? [])[0];
    if (right.type !== "Identifier" || right.value !== tableName || !binding) return false;
    const identifier = astObject.parse(binding.id);
    return identifier.value === "item" && loopUsesTestField(node.body, "item", fieldName);
  });
}
function geometryTableValues(module: unknown, tableName: string, fieldName: string): string[] {
  const declaration = browserAstNodes(module).find(
    ({ node }) =>
      node.type === "VariableDeclarator" && astObject.parse(node.id).value === tableName,
  );
  if (!declaration) return [];
  const init = astObject.parse(declaration.node.init);
  const array = init.type === "TsConstAssertion" ? astObject.parse(init.expression) : init;
  if (array.type !== "ArrayExpression") return [];
  return z
    .array(astObject)
    .parse(array.elements)
    .flatMap((element) => {
      const object = astObject.parse(element.expression);
      if (object.type !== "ObjectExpression") return [];
      const property = z
        .array(astObject)
        .parse(object.properties)
        .find(
          (entry) =>
            entry.type === "KeyValueProperty" && astObject.parse(entry.key).value === fieldName,
        );
      const value = property ? astObject.parse(property.value) : undefined;
      return value?.type === "StringLiteral" ? [String(value.value)] : [];
    });
}
function loopUsesTestField(body: unknown, itemName: string, fieldName: string): boolean {
  return browserAstNodes(body).some(({ node }) => {
    if (node.type !== "CallExpression") return false;
    const callee = astObject.parse(node.callee);
    if (callee.type !== "Identifier" || callee.value !== "test") return false;
    const first = z.array(astObject).parse(node.arguments ?? [])[0];
    if (!first) return false;
    return browserAstNodes(first.expression).some(
      ({ node: nested }) =>
        nested.type === "MemberExpression" &&
        astObject.parse(nested.object).value === itemName &&
        astObject.parse(nested.property).value === fieldName,
    );
  });
}
export function playwrightInputsVerified(context: ContractContext): boolean {
  try {
    return (
      [PLAYWRIGHT_CONFIG, PLAYWRIGHT_CONFIG_HELPER, ...PLAYWRIGHT_TESTS].every(
        (name) =>
          context.visible.has(name) &&
          context.tracked.has(name) &&
          fs.existsSync(safeFile(context.root, name)),
      ) &&
      playwrightConfigVerified(context) &&
      PLAYWRIGHT_TESTS.every((name) => playwrightTestSourceVerified(name, context.read(name)))
    );
  } catch {
    return false;
  }
}
export function playwrightMacosInputsVerified(context: ContractContext): boolean {
  try {
    return (
      [PLAYWRIGHT_MACOS_CONFIG, PLAYWRIGHT_CONFIG_HELPER, PLAYWRIGHT_MACOS_PRODUCER_TEST].every(
        (name) =>
          context.visible.has(name) &&
          context.tracked.has(name) &&
          fs.existsSync(safeFile(context.root, name)),
      ) &&
      strictInputAst(parseSync(context.read(PLAYWRIGHT_MACOS_CONFIG), { syntax: "typescript" })) ===
        PLAYWRIGHT_MACOS_CONFIG_AST &&
      strictInputAst(
        parseSync(context.read(PLAYWRIGHT_CONFIG_HELPER), { syntax: "typescript" }),
      ) === PLAYWRIGHT_CONFIG_HELPER_AST &&
      playwrightTestSourceVerified(
        PLAYWRIGHT_MACOS_PRODUCER_TEST,
        context.read(PLAYWRIGHT_MACOS_PRODUCER_TEST),
      )
    );
  } catch {
    return false;
  }
}
