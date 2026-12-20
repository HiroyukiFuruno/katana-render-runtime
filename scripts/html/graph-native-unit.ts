import { createHash } from "node:crypto";
import { unchangedParameter } from "./graph-ast-analysis";
import {
  callArguments,
  functionNamed,
  functionStatements,
  importKey,
  memberOf,
  parameterKey,
} from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import { compilerFunctions } from "./graph-compiler-sources";
import type { SourceCodeContext } from "./graph-foundation";
import { literal, object } from "./graph-foundation";
import { importDirectoryJoin } from "./graph-rtk-process";
import { identifierKey, nodePathBindings } from "./graph-shell-process";

export function observerRouteVerified(
  module: Record<string, unknown>,
  collector: string,
): string | undefined {
  const observer = functionNamed(module, "observeActualBrowserIdentity");
  const route = functionNamed(module, "requireApprovedBrowserObservationRoute");
  const identity = importKey(module, "./raster-comparison-binding", "physicalFileIdentity");
  const request = parameterKey(observer, 1);
  const first = functionStatements(observer)[0];
  const approved = callArguments(first?.expression, identifierKey(route?.identifier));
  const calls = functionStatements(route)
    .filter((statement) => statement.type === "ExpressionStatement")
    .map((statement) => callArguments(statement.expression, identity));
  if (astNodes(route).some((node) => node.type === "ReturnStatement")) return undefined;
  const hasTool = calls.some(
    (args) => args?.length === 1 && identifierKey(args[0]) === parameterKey(route, 0),
  );
  const hasSource = calls.some(
    (args) => args?.length === 1 && callArguments(args[0], collector)?.length === 0,
  );
  return approved?.length === 1 &&
    memberOf(approved[0], request, "observerPython") &&
    hasTool &&
    hasSource &&
    unchangedParameter(observer, request)
    ? request
    : undefined;
}

export const REVIEWED_SWC_VERSION = "1.16.31";

export const NATIVE_UNIT_PROGRAM = {
  wrapper: "scripts/mermaid/native-cli-process.ts",
  wrapperSourceSha256: "b78db7b249eeda045f8fb8784e0441fbafb060db41d5516bfdf44455b806f8f1",
  wrapperAstSha256: "c67d46e919b9c227a78b1f5de6f406035ad2d9597859de21da02cf7a50200430",
  caller: "scripts/mermaid/native-cli-process_test.ts",
  callerSourceSha256: "aab01ce01af2d99be294032112a0e61fb3926c84928b0a0865600cd6596d1c0f",
  callerAstSha256: "35a7bd9aa284fdc3a94f0fe7aab8f793c3b5ccd75a5e230703c4b22d15e5c93f",
  swcVersion: REVIEWED_SWC_VERSION,
};

export const NATIVE_BATCH_UNIT_CALLER = {
  path: "scripts/mermaid/native-render-batch_test.ts",
  sourceSha256: "938d5ad164767699af00ad59abc1f123d58372fe471ec064af8ff5c040d31f95",
};

export const RUNTIME_ASSET_COMPRESSOR_UNIT_PROGRAM = {
  caller: "scripts/runtime-assets/runtime-package-asset-compressor_test.ts",
  callerSourceSha256: "375c606972ae3a9d171bc12a85126ff141d7166c82961a89d9183f9699b963c8",
  callerAstSha256: "cfb2244d45095e84c5652d7ac598d45b5b71196f5171b9663c9442348d59cf89",
  wrapper: "scripts/runtime-assets/runtime-package-asset-compressor.ts",
  wrapperSourceSha256: "5f66e8d22affb5eb8f6a774c0997cdb73eb5098b446f3221f1d41580c9304763",
  wrapperAstSha256: "facb42c2ca1db74898ccd2a494b427c4ba499316f745ab6f835635d51235744f",
  swcVersion: REVIEWED_SWC_VERSION,
};

export const CHROME_FONT_IDENTITY_PROBE_IMPORTERS: readonly string[] = [
  "scripts/html/fidelity-acceptance-cli.ts",
  "scripts/html/visual-state-fidelity_test.ts",
  "scripts/html/dynamic-fidelity_test.ts",
  "scripts/html/feature-catalog_test.ts",
];

export const CHROME_FONT_IDENTITY_PROBE = {
  module: "scripts/html/visual-state-fidelity.ts",
  importers: CHROME_FONT_IDENTITY_PROBE_IMPORTERS,
  functionName: "runChromeFontIdentityProbe",
  functionAstSha256: "c267370fec379e37b093c1731fffa134fabec63260763ce53ca6a9246ed6b4bf",
  swcVersion: REVIEWED_SWC_VERSION,
} as const;

export function sourceDigest(source: string): string {
  return createHash("sha256").update(source).digest("hex");
}

export function canonicalNativeUnitAstDigest(
  module: unknown,
  extraOmittedKeys: readonly string[] = [],
  normalizeSpreadPosition = false,
): string {
  const omittedKeys = new Set(["span", "ctxt", "bodyCtxt", "raw", ...extraOmittedKeys]);
  return sourceDigest(
    JSON.stringify(module, (key: string, value: unknown) =>
      omittedKeys.has(key)
        ? undefined
        : normalizeSpreadPosition && key === "spread" && value !== null
          ? true
          : value,
    ),
  );
}

export const TYPESCRIPT_QUERY_AST_SHA256 =
  "0fb2f339aa00f0fae799338ee89cc04427059174fddc4fd57cbae2017199cbdb";

export function typeScriptQueryCall(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): Record<string, unknown> | undefined {
  if (context?.name !== "scripts/quality/owned-type-projects.ts") return undefined;
  const functions = compilerFunctions(module, context);
  if (!functions || functions.some((fn) => !fn)) return undefined;
  if (canonicalNativeUnitAstDigest(functions) !== TYPESCRIPT_QUERY_AST_SHA256) return undefined;
  const launch = importKey(module, "node:child_process", "execFileSync");
  const paths = nodePathBindings(module);
  const keys = [launch, ...paths, identifierKey(functions[2]?.identifier)];
  if (keys.some((key) => !unchangedParameter(module, key))) return undefined;
  const calls = astNodes(functions[2]).filter(
    (node) => node.type === "CallExpression" && identifierKey(node.callee) === launch,
  );
  const call = calls.length === 1 ? calls[0] : undefined;
  const args = callArguments(call, launch);
  const argv = object(args?.[1]);
  const elements = Array.isArray(argv?.elements) ? argv.elements : [];
  return args?.length === 3 &&
    memberOf(args[0], "process:1", "execPath") &&
    argv?.type === "ArrayExpression" &&
    elements.length === 4 &&
    !elements.some((element) => object(element)?.spread) &&
    importDirectoryJoin(object(elements[0])?.expression, paths) ===
      "../../node_modules/typescript/bin/tsc" &&
    literal(object(elements[1])?.expression) === "--showConfig" &&
    literal(object(elements[2])?.expression) === "--project"
    ? call
    : undefined;
}

export const BIOME_CONTEXT_AST_SHA256 =
  "e69b6dc6a043873180c3d6565e847441058efd017a66d7b79a48c245bc828377";
