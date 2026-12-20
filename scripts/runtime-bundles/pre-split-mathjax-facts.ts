import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { preSplitFactRoot } from "./pre-split-facts";
import { runRustFactsHost } from "./runtime-rust-facts-host";
import { MATHJAX_RUST_INPUT_PATHS } from "./runtime-unused-mathjax";

// 旧20入力の契約を維持し、構文解析器とビルド証跡は現リポジトリのものを使用する。
const [command, root, mode, source, receipt, ...extra] = process.argv.slice(2);
const repository = fs.realpathSync(path.resolve(import.meta.dir, "../.."));
if (
  command !== "run" ||
  root !== repository ||
  source !== root ||
  mode !== "mathjax" ||
  receipt !== path.join(repository, "tmp/quality/rust-facts-host/current/receipt.json") ||
  extra.length !== 0
)
  throw new Error("Expected the registered MathJax regression command");

const fixture = preSplitFactRoot(os.tmpdir(), MATHJAX_RUST_INPUT_PATHS);
try {
  const result = runRustFactsHost(root, mode, fixture, receipt);
  process.stdout.write(result.stdout);
  process.stderr.write(result.stderr);
  if (result.proof.error) process.stderr.write(result.proof.error);
  process.exitCode = result.proof.exitCode ?? 1;
} finally {
  fs.rmSync(fixture, { recursive: true, force: true });
}
