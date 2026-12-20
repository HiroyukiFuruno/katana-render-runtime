import fs from "node:fs";
import path from "node:path";
import { publishedInputs, registryConsumerRoot, runtime } from "./published-inputs";

const prefix = `${runtime}src/markdown/mermaid_renderer/`;

export function isPublishedMermaidInput(root: string, name: string): boolean {
  return (
    path.resolve(root) === registryConsumerRoot && name.startsWith(prefix) && name.endsWith(".rs")
  );
}

export function publishedMermaidInputs() {
  return publishedInputs("mermaid");
}

export function readMermaidEntrypoint(root: string): string {
  const key = `${prefix}js_runtime_scripts.rs`;
  return isPublishedMermaidInput(root, key)
    ? publishedMermaidInputs()(key).source
    : fs.readFileSync(path.join(root, key), "utf8");
}
