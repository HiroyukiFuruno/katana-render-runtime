import fs from "node:fs";
import path from "node:path";
import { preSplitRust } from "./pre-split-rust";

const repository = fs.realpathSync(path.resolve(import.meta.dir, "../.."));

// 旧パーサーの変異回帰用。Rustコードだけを移植前から取り、解析器とJSは現行に合わせる。
export function preSplitFactBytes(name: string): Buffer {
  if (
    !name ||
    name.split("/").some((part) => !part || part === "." || part === "..") ||
    name.includes("\\") ||
    path.isAbsolute(name) ||
    name.includes(":")
  )
    throw new Error(`Invalid fact fixture path: ${name}`);
  if (name.endsWith(".rs")) return Buffer.from(preSplitRust(name));
  const source = path.join(repository, name);
  if (fs.realpathSync(source) !== source || !fs.lstatSync(source).isFile())
    throw new Error(`Expected a canonical regular file: ${name}`);
  return fs.readFileSync(source);
}

export function preSplitFactRoot(parent: string, names: readonly string[]): string {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(parent, "pre-split-facts-")));
  try {
    for (const name of names) {
      const bytes = preSplitFactBytes(name);
      const target = path.join(root, name);
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.writeFileSync(target, bytes, { flag: "wx" });
    }
    return root;
  } catch (error) {
    fs.rmSync(root, { recursive: true, force: true });
    throw error;
  }
}
