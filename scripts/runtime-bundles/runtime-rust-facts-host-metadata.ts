import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { canonicalRegularFile } from "../mermaid/native-build-receipt";

const metadataSchema = z.object({
  packages: z.array(z.object({ id: z.string(), name: z.string(), manifest_path: z.string() })),
  resolve: z.object({
    nodes: z.array(z.object({ id: z.string(), dependencies: z.array(z.string()) })),
  }),
  target_directory: z.string(),
});

export function parseRustFactsHostMetadata(bytes: Buffer): unknown {
  const value: unknown = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  return metadataSchema.parse(value);
}

export function packageRoots(root: string, value: unknown): string[] {
  const metadata = metadataSchema.parse(value);
  if (metadata.target_directory !== path.join(root, "target"))
    throw new Error("Rust facts host metadata target differs");
  const host = metadata.packages.filter(
    (item) =>
      item.name === "kdr-linter" &&
      item.manifest_path === path.join(root, "crates/kdr-linter/Cargo.toml"),
  );
  if (host.length !== 1 || !host[0]) throw new Error("Rust facts host package is not unique");
  const nodes = new Map(metadata.resolve.nodes.map((node) => [node.id, node]));
  const packages = new Map(metadata.packages.map((item) => [item.id, item]));
  if (nodes.size !== metadata.resolve.nodes.length || packages.size !== metadata.packages.length)
    throw new Error("Rust facts host dependency metadata is ambiguous");
  const queue = [host[0].id];
  const visited = new Set<string>();
  const roots: string[] = [];
  for (const id of queue) {
    if (visited.has(id)) continue;
    visited.add(id);
    const node = nodes.get(id);
    const item = packages.get(id);
    if (!node || !item) throw new Error("Rust facts host dependency metadata is incomplete");
    roots.push(path.dirname(canonicalRegularFile(item.manifest_path, "host dependency manifest")));
    queue.push(...node.dependencies);
  }
  return [...new Set(roots)].sort();
}

export function sourceFiles(directory: string): string[] {
  if (
    !path.isAbsolute(directory) ||
    fs.realpathSync(directory) !== directory ||
    !fs.lstatSync(directory).isDirectory()
  )
    throw new Error("unsafe host source directory");
  return fs
    .readdirSync(directory, { withFileTypes: true })
    .sort((a, b) => a.name.localeCompare(b.name))
    .flatMap((item) => {
      const file = path.join(directory, item.name);
      if (item.isSymbolicLink()) throw new Error("host source closure contains a symlink");
      return item.isDirectory() ? sourceFiles(file) : [canonicalRegularFile(file, "host source")];
    });
}
