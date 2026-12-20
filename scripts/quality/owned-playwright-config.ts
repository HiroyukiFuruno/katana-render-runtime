import { parseSync } from "@swc/core";
import { z } from "zod";
import { astObject, browserAstNodes } from "../runtime-bundles/runtime-unused-origin";
import type { ContractContext } from "./owned-context";
import { hasPlaywrightTests } from "./owned-javascript";
import { geometryTableVerified, playwrightDescribeCallee } from "./owned-playwright-geometry";
import {
  PLAYWRIGHT_CONFIG,
  PLAYWRIGHT_CONFIG_AST,
  PLAYWRIGHT_CONFIG_HELPER,
  PLAYWRIGHT_CONFIG_HELPER_AST,
  PLAYWRIGHT_GEOMETRY_TEST,
  PLAYWRIGHT_MACOS_PRODUCER_TEST,
} from "./owned-playwright-paths";
import { strictInputAst } from "./owned-strict-ast";

export function playwrightConfigVerified(context: ContractContext): boolean {
  try {
    return (
      strictInputAst(parseSync(context.read(PLAYWRIGHT_CONFIG), { syntax: "typescript" })) ===
        PLAYWRIGHT_CONFIG_AST &&
      strictInputAst(
        parseSync(context.read(PLAYWRIGHT_CONFIG_HELPER), { syntax: "typescript" }),
      ) === PLAYWRIGHT_CONFIG_HELPER_AST
    );
  } catch {
    return false;
  }
}
export function playwrightTestSourceVerified(name: string, source: string): boolean {
  if (!hasPlaywrightTests(source)) return false;
  if (name === PLAYWRIGHT_GEOMETRY_TEST && !playwrightGeometryCasesVerified(source)) return false;
  if (name === PLAYWRIGHT_MACOS_PRODUCER_TEST && !playwrightMacosProducerTestVerified(source))
    return false;
  const calls = browserAstNodes(parseSync(source, { syntax: "typescript", tsx: true }))
    .map(({ node }) => node)
    .filter((node) => node.type === "CallExpression");
  const tests = calls.filter((node) => {
    const callee = astObject.parse(node.callee);
    return callee.type === "Identifier" && callee.value === "test";
  });
  return (
    tests.length > 0 &&
    !calls.some((node) => {
      const callee = astObject.parse(node.callee);
      if (callee.type !== "MemberExpression") return false;
      const object = astObject.parse(callee.object);
      const property = astObject.parse(callee.property);
      const receiver = object.type === "MemberExpression" ? astObject.parse(object.object) : object;
      const approvedBoundary =
        object.type !== "MemberExpression" &&
        (property.value === "describe" ||
          property.value === "beforeAll" ||
          property.value === "afterAll");
      return receiver.type === "Identifier" && receiver.value === "test" && !approvedBoundary;
    })
  );
}
function playwrightMacosProducerTestVerified(source: string): boolean {
  return executablePlaywrightTitles(parseSync(source, { syntax: "typescript", tsx: true })).has(
    "official raw producer captures on a freshly prepared viewport",
  );
}
function playwrightGeometryCasesVerified(source: string): boolean {
  const module = parseSync(source, { syntax: "typescript", tsx: true });
  const direct = executablePlaywrightTitles(module);
  return (
    [
      "SVG tspan boundaries preserve within-span kerning with a bundled font",
      "Chrome innerHTML parses unbound xlink before strict SVG capture sizing",
      "strict raster sizing preserves SVG markup and resolves percentage width from the viewBox",
      "SVG circle and ellipse bounds use browser float32 geometry",
      "paint projection evaluates actual candidate pixels",
      "keeps the neutral geometry raster exact",
    ].every((title) => direct.has(title)) &&
    geometryTableVerified(module, "paintProjectionScoreCases", "title", [
      "keeps the color-only candidate exact while changing RGB and preserving SVG bytes",
      "rejects a candidate with a missing label",
      "rejects a candidate with a missing edge",
    ]) &&
    geometryTableVerified(module, "paintProjectionIdMapCases", "name", [
      "same mapping",
      "source maps to different targets",
      "targets map from different sources",
    ])
  );
}
function executablePlaywrightTitles(module: unknown): Set<string> {
  return new Set([
    ...playwrightCallTitles(module, "test"),
    ...playwrightCallTitles(module, "describe"),
  ]);
}
function playwrightCallTitles(module: unknown, method: "test" | "describe"): string[] {
  return browserAstNodes(module).flatMap(({ node }) => {
    if (node.type !== "CallExpression") return [];
    const callee = astObject.parse(node.callee);
    if (method === "test" && (callee.type !== "Identifier" || callee.value !== "test")) return [];
    if (method === "describe" && !playwrightDescribeCallee(callee)) return [];
    const first = z.array(astObject).parse(node.arguments ?? [])[0];
    const value = first ? astObject.parse(first.expression) : undefined;
    return value?.type === "StringLiteral" ? [String(value.value)] : [];
  });
}
