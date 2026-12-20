import fs from "node:fs";
import path from "node:path";
export function safeRelative(name: string): boolean {
  return (
    name.length > 0 &&
    !name.includes("\\") &&
    !name.includes("\0") &&
    !path.posix.isAbsolute(name) &&
    !path.win32.isAbsolute(name) &&
    path.posix.normalize(name) === name &&
    !name.split("/").some((part) => part === "." || part === "..")
  );
}
export function safeFile(root: string, name: string): string {
  if (!safeRelative(name)) throw new Error(`unsafe repository-relative source: ${name}`);
  let current = root;
  for (const part of name.split("/")) {
    current = path.join(current, part);
    if (fs.lstatSync(current).isSymbolicLink())
      throw new Error(`source path contains symlink: ${name}`);
  }
  const physical = fs.realpathSync(current);
  if (!fs.lstatSync(current).isFile() || !physical.startsWith(`${root}${path.sep}`))
    throw new Error(`source is not an in-repository regular file: ${name}`);
  return physical;
}
