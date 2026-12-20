import fs from "node:fs";
import path from "node:path";
import { MATHJAX_ABI, MATHJAX_RUNTIME } from "../quality/mathjax-declaration-contract";
import { root } from "./bundle-compiler-fixture";
export const mathJaxRuntime = path.join(root, MATHJAX_RUNTIME);
export const mathJaxHost = path.join(root, MATHJAX_ABI);
export function mathJaxOriginalBody(): string {
  const current = fs.readFileSync(mathJaxRuntime, "utf8");
  const restored = current
    .replace(/\/\*\*[\s\S]*?\*\//g, "")
    .replace(/\(error\)\.stack/g, "error.stack");
  // 型注釈と必要な括弧だけの差を、原演算のtoken列と既存minifierで検査する。
  return restored;
}
export function errorResponseOperation(source: string): (error: unknown) => unknown {
  const marker = "  } catch (error) {";
  const begin = source.indexOf(marker) + marker.length;
  const end = source.indexOf("\n  }\n};", begin);
  if (begin < marker.length || end < begin) throw new Error("MathJax error body is missing");
  const program = new Function("error", source.slice(begin, end));
  return (error: unknown): unknown => program(error);
}
