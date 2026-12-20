import fs from "node:fs";
import path from "node:path";
import { nodeFunctionUnusedContext } from "./runtime-unused-contexts";
import { BrowserUnusedOrigin, type physicalUnusedSource } from "./runtime-unused-origin";
import { browserRoot } from "./unused-browser-fixture";
import { directory } from "./unused-source-fixture";

const functionBase = "crates/katana-render-runtime/src/renderer/backends/html_runtime/";
export const functionRoute = [
  `${functionBase}dom_bootstrap_test.js`,
  `${functionBase}dom_bootstrap.js`,
];
export const functionRoot = fs.mkdtempSync(path.join(directory, "node-function-"));
for (const name of functionRoute) {
  const target = path.join(functionRoot, name);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.copyFileSync(path.join(browserRoot, name), target);
}
export const functionRaw = new Map<string, ReturnType<typeof physicalUnusedSource>>();
export const functionContext = nodeFunctionUnusedContext(functionRoot, functionRaw);
const selectedfunctionOrigin = functionContext.origin;
if (!(selectedfunctionOrigin instanceof BrowserUnusedOrigin))
  throw new Error("missing Function origin");
export const functionOrigin = selectedfunctionOrigin;

export function replaceNodeFunctionSource(source: string, before: string, after: string): string {
  if (!before) return `${source}${after}`;
  const occurrences = source.split(before).length - 1;
  if (occurrences !== 1) throw new Error(`expected one node Function mutation target: ${before}`);
  return source.replace(before, after);
}
