import fs from "node:fs";
import path from "node:path";
import { MATHJAX_INPUT_PATHS, type MathJaxModuleSource } from "./mathjax-module-schema";
import { physicalUnusedSource, type RawUnusedSource } from "./runtime-unused-origin";

function safeRelative(root: string, name: string): string {
  if (
    name.length === 0 ||
    name.includes("\\") ||
    path.posix.isAbsolute(name) ||
    path.win32.isAbsolute(name) ||
    path.posix.normalize(name) !== name ||
    name.split("/").some((part) => part === "." || part === "..")
  )
    throw new Error(`unsafe MathJax source path: ${name}`);
  const absolute = path.resolve(root, name);
  if (absolute !== root && !absolute.startsWith(`${root}${path.sep}`))
    throw new Error(`MathJax source escapes repository: ${name}`);
  let current = root;
  for (const part of name.split("/")) {
    current = path.join(current, part);
    if (fs.lstatSync(current).isSymbolicLink())
      throw new Error(`MathJax source path contains symlink: ${name}`);
  }
  if (!fs.lstatSync(absolute).isFile()) throw new Error(`MathJax source is not a file: ${name}`);
  if (fs.realpathSync(absolute) !== absolute)
    throw new Error(`MathJax source path is not canonical: ${name}`);
  return absolute;
}

export function readSource(root: string, name: string): RawUnusedSource {
  return physicalUnusedSource(fs.readFileSync(safeRelative(root, name)));
}

export function readInputPins(root: string): MathJaxModuleSource[] {
  return MATHJAX_INPUT_PATHS.map((sourcePath) => {
    const source = readSource(root, sourcePath);
    return { sourcePath, sourceSha256: source.sha256, rawLength: source.code.length };
  });
}

export function relativeModuleId(root: string, id: string): string {
  if (!path.isAbsolute(id)) throw new Error(`unresolved MathJax module id: ${id}`);
  const relative = path.relative(root, id).split(path.sep).join("/");
  if (relative === "" || relative.startsWith("../") || relative === "..")
    throw new Error(`MathJax module escapes repository: ${id}`);
  safeRelative(root, relative);
  return relative;
}
