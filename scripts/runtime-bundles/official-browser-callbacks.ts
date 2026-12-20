import { createHash } from "node:crypto";
import { parseSync } from "@swc/core";
import { z } from "zod";
import {
  astObject,
  astSpan,
  browserAstNodes,
  callbackTypeRemovals,
  eraseCallbackTypes,
  importedPageHandle,
  validatePageReceiver,
} from "./runtime-unused-origin";

export const rendererSource = "scripts/mermaid/official-renderer.ts";
export const determinismSource = "scripts/mermaid/official-renderer-determinism.ts";
const callbackModes = {
  installRuntime: "owned-reference",
  installStorage: "both",
  capture: "both",
  renderSvg: "owned-reference",
  renderVendorOriginalSvg: "strictVendorOriginal",
  setPrimarySvg: "owned-reference",
  install: "both",
} as const;
export interface OfficialUnusedCallback {
  readonly method: string;
  readonly mode: (typeof callbackModes)[keyof typeof callbackModes];
  readonly start: number;
  readonly end: number;
  readonly removals: readonly { start: number; end: number }[];
  readonly data: string | null;
  readonly runtimeAstSha256: string;
  readonly callAstSha256: string;
}

export function inspectOfficialUnusedCallbacks(
  sourcePath: string,
  code: string,
): OfficialUnusedCallback[] {
  if (sourcePath !== rendererSource && sourcePath !== determinismSource)
    throw new Error("unknown browser callback producer");
  const module = parseSync(code, { syntax: "typescript" });
  const bytes = Buffer.from(code);
  const offset = (at: number) =>
    new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(0, at - module.span.start))
      .length;
  const nodes = browserAstNodes(module);
  const standaloneBridgeSpans = new Set(
    module.body
      .map((statement) =>
        statement.type === "ExportDeclaration" ? statement.declaration : statement,
      )
      .filter(
        (statement) =>
          statement.type === "FunctionDeclaration" &&
          statement.identifier.type === "Identifier" &&
          statement.identifier.value === "installSvgTransformBoundsBridge",
      )
      .flatMap((statement) =>
        browserAstNodes(statement).flatMap(({ node }) => {
          const span = astSpan.safeParse(node.span);
          return span.success ? [`${span.data.start}:${span.data.end}`] : [];
        }),
      ),
  );
  const found = nodes.filter(({ node }) => {
    const span = astSpan.safeParse(node.span);
    if (span.success && standaloneBridgeSpans.has(`${span.data.start}:${span.data.end}`))
      return false;
    if (node.type !== "MemberExpression") return false;
    const object = astObject.parse(node.object);
    if (object.type !== "Identifier" || object.value !== "page") return false;
    const property = astObject.parse(node.property);
    if (property.type === "Computed") throw new Error("computed page API is unknown");
    return property.type === "Identifier" && property.value === "evaluate";
  });
  const calls = nodes.filter(({ node }) => node.type === "CallExpression");
  const expected =
    sourcePath === rendererSource
      ? Object.keys(callbackModes).filter((name) => name !== "install")
      : ["install"];
  if (found.map((item) => item.method).join("\0") !== expected.join("\0"))
    throw new Error("missing/unknown browser callback site/order");
  const imported = importedPageHandle(nodes);
  return found.map(({ method, node, owner }) => {
    validatePageReceiver(imported, node, owner);
    const call = calls.find(
      (item) => JSON.stringify(item.node.callee) === JSON.stringify(node),
    )?.node;
    // 実calleeの全ASTを照合し、参照だけを別callbackへ付け替えない。
    if (!call) throw new Error("escaped page.evaluate API");
    const args = z.array(astObject).parse(call.arguments);
    const first = args[0];
    if (!first || args.length > 2 || args.some((argument) => argument.spread))
      throw new Error("unknown page.evaluate arguments");
    const callback = astObject.parse(first.expression);
    if (callback.type !== "ArrowFunctionExpression")
      throw new Error("unknown page.evaluate callback");
    const span = astSpan.parse(callback.span);
    const start = offset(span.start),
      end = offset(span.end);
    const removals = callbackTypeRemovals(callback, offset);
    const runtimeAst = eraseCallbackTypes(code, start, end, removals);
    const selected = Object.entries(callbackModes).find(([name]) => name === method);
    if (!selected) throw new Error("unknown callback mode");
    const data = args[1] ? astSpan.parse(astObject.parse(args[1].expression).span) : null;
    return {
      method,
      mode: selected[1],
      start,
      end,
      removals,
      data: data ? code.slice(offset(data.start), offset(data.end)) : null,
      runtimeAstSha256: createHash("sha256").update(runtimeAst).digest("hex"),
      callAstSha256: createHash("sha256").update(JSON.stringify(call)).digest("hex"),
    };
  });
}
