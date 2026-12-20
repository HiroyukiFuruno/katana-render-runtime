import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";

const runtime = "crates/katana-render-runtime/";
const prefix = `${runtime}src/markdown/mermaid_renderer/`;
const repo = fs.realpathSync(path.resolve(import.meta.dir, "../.."));
const schema = z.strictObject({
  directory: z.string().min(1),
  digests: z.record(z.string(), z.string().regex(/^[a-f0-9]{64}$/)),
});

function inputInventory() {
  const text = execFileSync("python3", ["scripts/release/module_packages.py", "mermaid-sources"], {
    cwd: repo,
    encoding: "utf8",
  });
  return schema.parse(JSON.parse(text));
}

export function isPublishedMermaidInput(root: string, name: string): boolean {
  return path.resolve(root) === repo && name.startsWith(prefix) && name.endsWith(".rs");
}

export function publishedMermaidInputs() {
  const { directory, digests } = inputInventory();
  return (name: string) => {
    const relative = name.slice(runtime.length);
    const expected = digests[relative];
    if (!name.startsWith(prefix) || !expected) throw new Error(`Unknown Mermaid input: ${name}`);
    const file = path.join(directory, relative);
    if (fs.realpathSync(file) !== file || !fs.lstatSync(file).isFile())
      throw new Error(`Unsafe Mermaid input: ${name}`);
    const bytes = fs.readFileSync(file);
    if (createHash("sha256").update(bytes).digest("hex") !== expected)
      throw new Error(`Mermaid input changed: ${name}`);
    return { source: bytes.toString("utf8"), sha256: expected };
  };
}

export function readMermaidEntrypoint(root: string): string {
  const key = `${prefix}js_runtime_scripts.rs`;
  return isPublishedMermaidInput(root, key)
    ? publishedMermaidInputs()(key).source
    : fs.readFileSync(path.join(root, key), "utf8");
}
