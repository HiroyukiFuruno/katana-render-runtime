import { z } from "zod";
import {
  astObject,
  type BrowserUnusedProgram,
  browserAstNodes,
  importedPageHandle,
  type RawUnusedSource,
  validatePageReceiver,
} from "./runtime-unused-origin";
import {
  strictArrowCallbackProgram,
  strictCaptureCallArguments,
  strictHelperHashMatches,
  strictViewportCallArguments,
} from "./strict-callback-program";
import { strictHelperInventory } from "./strict-helper-inventory";
import { strictImageSource } from "./strict-page-contract";

export function strictHelperCallbacks(
  sourcePath: string,
  source: RawUnusedSource,
  consumerRoute: readonly { sourcePath: string; sourceSha256: string }[],
): BrowserUnusedProgram[] {
  const { module, found } = strictHelperInventory(sourcePath, source.code);
  const imported = importedPageHandle(browserAstNodes(module));
  const offset = strictSourceOffset(source.code, module.span.start);
  const programs: BrowserUnusedProgram[] = [];
  for (const { method, api, use, node, owner } of found) {
    validateStrictPageUse(sourcePath, imported, method, node, owner);
    if (strictViewportCapabilityRead(method, api, use, owner)) continue;
    const { call, args } = strictPageCallArguments(owner, node);
    if (strictSizingPageAction(method, api, args, owner)) continue;
    programs.push(
      strictArrowCallbackProgram(
        sourcePath,
        source,
        method,
        owner,
        call,
        args,
        offset,
        consumerRoute,
      ),
    );
  }
  return programs;
}

function strictSourceOffset(source: string, start: number): (at: number) => number {
  const bytes = Buffer.from(source);
  return (at) =>
    new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(0, at - start)).length;
}

function strictPagePickMode(sourcePath: string, method: string): boolean | "captureViewport" {
  if (method === "prepareStrictSvgCapture") return "captureViewport";
  return method === "resizeSvgCapture" || sourcePath === strictImageSource;
}

function validateStrictPageUse(
  sourcePath: string,
  imported: ReturnType<typeof importedPageHandle>,
  method: string,
  node: Record<string, unknown>,
  owner: Record<string, unknown>,
): void {
  validatePageReceiver(imported, node, owner, strictPagePickMode(sourcePath, method));
}

function strictViewportCapabilityRead(
  method: string,
  api: string,
  use: "call" | "read",
  owner: Record<string, unknown>,
): boolean {
  if (use !== "read") return false;
  if (
    method !== "prepareStrictSvgCapture" ||
    api !== "setViewportSize" ||
    !strictHelperHashMatches(method, owner)
  )
    throw new Error("unknown official strict viewport capability check");
  return true;
}

function strictPageCallArguments(owner: Record<string, unknown>, node: Record<string, unknown>) {
  const call = browserAstNodes(owner).find(
    ({ node: candidate }) =>
      candidate.type === "CallExpression" &&
      JSON.stringify(candidate.callee) === JSON.stringify(node),
  )?.node;
  if (!call) throw new Error("escaped official strict page.evaluate API");
  return {
    call,
    args: z.array(z.object({ spread: z.null(), expression: astObject })).parse(call.arguments),
  };
}

function strictSizingPageAction(
  method: string,
  api: string,
  args: { expression: Record<string, unknown>; spread: null }[],
  owner: Record<string, unknown>,
): boolean {
  if (method === "resizeSvgCapture") {
    if (!strictCaptureCallArguments(method, api, args))
      throw new Error("unknown official strict sizing/viewport action");
    return true;
  }
  if (method !== "prepareStrictSvgCapture") return false;
  if (!strictHelperHashMatches(method, owner))
    throw new Error(`official strict helper call/branch changed: ${method}`);
  const valid =
    (api === "evaluate" && strictCaptureCallArguments(method, api, args)) ||
    (api === "setViewportSize" && strictViewportCallArguments(args));
  if (!valid) throw new Error("unknown official strict sizing/viewport action");
  return true;
}
