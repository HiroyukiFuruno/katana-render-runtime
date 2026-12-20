import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";

export const runtime = "crates/katana-render-runtime/";
type Owner = "mermaid" | "mathjax";
export const registryConsumerRoot = fs.realpathSync(path.resolve(import.meta.dir, "../.."));
const schema = z.strictObject({
  directory: z.string().min(1),
  digests: z.record(z.string(), z.string().regex(/^[a-f0-9]{64}$/)),
});

function inputInventory(owner: Owner) {
  const text = execFileSync("python3", ["scripts/release/module_packages.py", `${owner}-sources`], {
    cwd: registryConsumerRoot,
    encoding: "utf8",
  });
  return schema.parse(JSON.parse(text));
}

export function publishedInputs(owner: Owner) {
  const prefix = `${runtime}src/markdown/${owner}_renderer/`;
  const { directory, digests } = inputInventory(owner);
  return (name: string) => {
    const relative = name.slice(runtime.length);
    const expected = digests[relative];
    if (!name.startsWith(prefix) || !Object.hasOwn(digests, relative) || !expected)
      throw new Error(`Unknown ${owner} input: ${name}`);
    const file = path.join(directory, relative);
    if (fs.realpathSync(file) !== file || !fs.lstatSync(file).isFile())
      throw new Error(`Unsafe ${owner} input: ${name}`);
    const bytes = fs.readFileSync(file);
    if (createHash("sha256").update(bytes).digest("hex") !== expected)
      throw new Error(`${owner} input changed: ${name}`);
    return { source: bytes.toString("utf8"), sha256: expected };
  };
}
