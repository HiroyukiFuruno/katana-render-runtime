import { createHash } from "node:crypto";
import {
  astSpan,
  type BrowserUnusedProgram,
  callbackTypeRemovals,
  eraseCallbackTypes,
  type RawUnusedSource,
} from "./runtime-unused-origin";
import { strictSemanticSha256 } from "./strict-helper-inventory";
import { officialStrictHelperFunctions } from "./strict-page-contract";

export function strictArrowCallbackProgram(
  sourcePath: string,
  source: RawUnusedSource,
  method: string,
  owner: Record<string, unknown>,
  call: Record<string, unknown>,
  args: { expression: Record<string, unknown>; spread: null }[],
  offset: (at: number) => number,
  consumerRoute: readonly { sourcePath: string; sourceSha256: string }[],
): BrowserUnusedProgram {
  const callback = args[0]?.expression;
  if (callback?.type !== "ArrowFunctionExpression" || args.length > 2)
    throw new Error("unknown official strict callback arguments");
  if (!strictHelperHashMatches(method, owner))
    throw new Error(`official strict helper call/branch changed: ${method}`);
  return strictCallbackProgram(
    sourcePath,
    source,
    callback,
    call,
    args[1]?.expression,
    offset,
    consumerRoute,
  );
}

export function strictCaptureCallArguments(
  method: string,
  api: string,
  args: { expression: Record<string, unknown>; spread: null }[],
): boolean {
  const callback = args[0]?.expression;
  return (
    api === "evaluate" &&
    args.length === 2 &&
    callback?.type === "Identifier" &&
    callback.value === "sizeSvgCapture" &&
    ["resizeSvgCapture", "prepareStrictSvgCapture"].includes(method)
  );
}

export function strictViewportCallArguments(
  args: { expression: Record<string, unknown>; spread: null }[],
): boolean {
  const viewport = args[0]?.expression;
  return args.length === 1 && viewport?.type === "Identifier" && viewport.value === "viewport";
}

export function strictHelperHashMatches(method: string, owner: Record<string, unknown>): boolean {
  const expected = Object.entries(officialStrictHelperFunctions).find(
    ([name]) => name === method,
  )?.[1];
  return expected !== undefined && strictSemanticSha256(owner) === expected;
}

function strictCallbackProgram(
  sourcePath: string,
  source: RawUnusedSource,
  callback: Record<string, unknown>,
  call: Record<string, unknown>,
  dataExpression: Record<string, unknown> | undefined,
  offset: (at: number) => number,
  consumerRoute: readonly { sourcePath: string; sourceSha256: string }[],
): BrowserUnusedProgram {
  const span = astSpan.parse(callback.span),
    start = offset(span.start),
    end = offset(span.end);
  // Promise<object型>内の型注釈は親型の消去に含まれる。部分交差は既存の検査で拒否する。
  const removals = callbackTypeRemovals(callback, offset).filter(
    (range, index, ranges) =>
      !ranges
        .slice(0, index)
        .some((parent) => parent.start <= range.start && parent.end >= range.end),
  );
  const data = dataExpression ? astSpan.parse(dataExpression.span) : null;
  return {
    sourcePath,
    sourceSha256: source.sha256,
    role: "callback",
    mode: "strictVendorOriginal",
    start,
    end,
    removals,
    data: data ? source.code.slice(offset(data.start), offset(data.end)) : null,
    runtimeAstSha256: createHash("sha256")
      .update(eraseCallbackTypes(source.code, start, end, removals))
      .digest("hex"),
    callAstSha256: strictSemanticSha256(call),
    consumerRoute,
  };
}
