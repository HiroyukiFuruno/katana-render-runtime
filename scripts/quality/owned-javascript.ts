import { parseSync } from "@swc/core";
import type { z } from "zod";
import type { Format } from "./duplication-schema";
import { MATHJAX_RUNTIME } from "./mathjax-declaration-contract";
import { add, type ContractContext, included, type TypeScope } from "./owned-context";
import {
  BROWSER_REFERENCE_HELPERS,
  NATIVE_PURE_TYPE_PROFILE,
  NATIVE_TYPED_UTILITIES,
  NATIVE_WIDTH_BBOX_TRACE,
  NATIVE_WIDTH_TRACE,
} from "./owned-input-paths";
import { PARSER_BODY_OUTPUT } from "./owned-playwright-paths";
import type { biomeContract } from "./owned-policy-schemas";
import type { OwnedValidationReport } from "./owned-report";

function javascriptEnvironment(name: string, source: string): string {
  if (hasBunTests(source)) return "node-bun-test";
  if (hasPlaywrightTests(source)) return "node-playwright-test";
  if (name.includes("/tests/fixtures/")) return "browser-fixture";
  if (name.startsWith("scripts/")) return "module-tool";
  if (/\/(?:mermaid|drawio|mathjax)_renderer\/|\/html_runtime\//.test(name))
    return "native-host-shim";
  return "unclassified";
}
export function hasBunTests(source: string): boolean {
  const module = parseSync(source, { syntax: "typescript", tsx: true });
  return module.body.some(
    (node) =>
      node.type === "ImportDeclaration" && !node.typeOnly && node.source.value === "bun:test",
  );
}
export function hasPlaywrightTests(source: string): boolean {
  return parseSync(source, { syntax: "typescript", tsx: true }).body.some(
    (node) =>
      node.type === "ImportDeclaration" &&
      !node.typeOnly &&
      node.source.value === "playwright/test" &&
      node.specifiers.some(
        (specifier) =>
          specifier.type === "ImportSpecifier" &&
          !specifier.isTypeOnly &&
          (specifier.imported?.value ?? specifier.local.value) === "test",
      ),
  );
}
export function discoverableBunTest(name: string): boolean {
  return /(?:_|\.)(?:test|spec)\.[cm]?[jt]sx?$/.test(name);
}
function javascriptTypeScope(
  context: ContractContext,
  name: string,
  environment: string,
  scopes: TypeScope[],
  generatedParserOutput: boolean,
  coverage: OwnedValidationReport["javascriptTypeCoverage"],
): void {
  const profileMatched = scopes.some((scope) => scope.options.allowJs && scope.options.checkJs);
  const mandatory =
    environment !== "native-host-shim" ||
    discoverableBunTest(name) ||
    name === PARSER_BODY_OUTPUT ||
    name === MATHJAX_RUNTIME ||
    name === NATIVE_WIDTH_TRACE ||
    name === NATIVE_WIDTH_BBOX_TRACE ||
    BROWSER_REFERENCE_HELPERS.has(name) ||
    NATIVE_TYPED_UTILITIES.has(name);
  if (mandatory) coverage.mandatoryPaths.push(name);
  if (profileMatched) coverage.profileMatchedPaths.push(name);
  if (generatedParserOutput) coverage.generatedBoundPaths.push(name);
  if (!profileMatched && !generatedParserOutput) {
    if (mandatory) add(context, "type-scope-missing", name);
    else coverage.deferredProductPaths.push(name);
  }
  // 導入済みの製品型境界は、他profileへの移動や後続扱いで失わせない。
  if (
    NATIVE_TYPED_UTILITIES.has(name) &&
    !scopes.some(
      (scope) =>
        scope.name === NATIVE_PURE_TYPE_PROFILE && scope.options.allowJs && scope.options.checkJs,
    )
  )
    add(context, "native-product-type-profile-unverified", name, NATIVE_PURE_TYPE_PROFILE);
}
export function scriptStatic(
  context: ContractContext,
  name: string,
  language: Format,
  source: string,
  biome: z.infer<typeof biomeContract>,
  types: TypeScope[],
  coverage: OwnedValidationReport["javascriptTypeCoverage"],
): string | undefined {
  const lintDisabled =
    biome.linter?.enabled === false ||
    biome.overrides.some(
      (override) => included(name, override.includes) && override.linter?.enabled === false,
    );
  if (!included(name, biome.files.includes) || lintDisabled)
    add(context, "biome-scope-missing", name);
  const parserBinding = context.parserBodyOnloadBinding;
  const generatedParserOutput =
    name === PARSER_BODY_OUTPUT &&
    parserBinding?.producerVerified === true &&
    parserBinding.canonicalTypeScope &&
    parserBinding.producerTypeScope &&
    parserBinding.biomeIncluded &&
    parserBinding.localCheckRegistered &&
    parserBinding.ciCheckRegistered;
  const scopes = types.filter((scope) => scope.files.has(name));
  if (language !== "javascript") {
    if (scopes.length === 0) add(context, "type-scope-missing", name);
    return undefined;
  }
  const environment = javascriptEnvironment(name, source);
  javascriptTypeScope(context, name, environment, scopes, generatedParserOutput, coverage);
  if (environment === "unclassified") add(context, "js-environment-unclassified", name);
  if (
    environment === "native-host-shim" &&
    scopes.some(
      (scope) =>
        scope.options.lib === undefined || scope.options.lib.some((lib) => lib.includes("dom")),
    )
  )
    add(context, "native-host-dom-types-unverified", name);
  return environment;
}
