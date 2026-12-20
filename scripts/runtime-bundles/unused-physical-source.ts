import fs from "node:fs";
import path from "node:path";
import { preSplitRust } from "./pre-split-rust";
import {
  type BrowserUnusedOrigin,
  type BrowserUnusedProgram,
  physicalUnusedSource,
  type RawUnusedSource,
  type RuntimeUnusedOrigin,
  type UnusedStage,
} from "./runtime-unused-origin";
import { nativeWidthRoute } from "./unused-native-width-route";

export interface RuntimeUnusedContext {
  readonly name: string;
  readonly origin: RuntimeUnusedOrigin | BrowserUnusedOrigin;
  readonly stages: readonly UnusedStage[];
  readonly programs?: readonly BrowserUnusedProgram[];
  readonly codeBytesEqual: boolean;
  readonly externalInputs?: readonly OfficialStrictExternalInput[];
}
export const incompleteUnusedConsumers = [
  "official strict realm, external vendor programs and imported capture/image callbacks",
  "Rust generated runtime/vendor/result-script consumers",
  "VM template/provider and regex-selected function consumers",
] as const;

export function readUnusedPhysicalSource(root: string, name: string): RawUnusedSource {
  if (
    path.posix.normalize(name) !== name ||
    path.isAbsolute(name) ||
    path.win32.isAbsolute(name) ||
    name.includes("\\") ||
    name.split("/").includes("..")
  )
    throw new Error("unsafe raw source path");
  let file = root;
  for (const part of name.split("/")) {
    file = path.join(file, part);
    if (fs.lstatSync(file).isSymbolicLink()) throw new Error("raw source symlink");
  }
  if (!fs.lstatSync(file).isFile() || !fs.realpathSync(file).startsWith(`${root}${path.sep}`))
    throw new Error("raw source not a regular repository file");
  return physicalUnusedSource(fs.readFileSync(file));
}

export interface OfficialStrictExternalInput {
  readonly option: "mermaidJs" | "mermaidZenumlJs";
  readonly absolutePath: string;
  readonly sha256: string;
  readonly byteLength: number;
}

// ネイティブの幅計測だけが分離前のRustコードを参照する。JSと任意の変異入力は実ファイルを読む。
export function readInspectionSource(root: string, name: string): RawUnusedSource {
  if (
    name.endsWith(".rs") &&
    nativeWidthRoute.includes(name) &&
    root === fs.realpathSync(path.resolve(import.meta.dir, "../.."))
  )
    return physicalUnusedSource(Buffer.from(preSplitRust(name)));
  return readUnusedPhysicalSource(root, name);
}

export function verifyUnusedSources(root: string, raw: ReadonlyMap<string, RawUnusedSource>): void {
  for (const [name, previous] of raw)
    if (readInspectionSource(root, name).sha256 !== previous.sha256)
      throw new Error(`physical raw source changed: ${name}`);
}
