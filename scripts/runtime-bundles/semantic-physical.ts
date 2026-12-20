import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { type RuntimeUnusedContext, readUnusedPhysicalSource } from "./runtime-unused-contexts";
import { BrowserUnusedOrigin, RuntimeUnusedOrigin } from "./runtime-unused-origin";

import type { readPoint } from "./semantic-manifest";

export const resultSchema = z
  .object({
    nodeVersion: z.string(),
    typescriptVersion: z.literal("7.1.2"),
    api: z.literal("typescript/sync"),
    ownerVerified: z.boolean(),
    vmOwnerVerified: z.boolean(),
    rows: z.array(
      z
        .object({
          symbol: z.string(),
          reads: z.array(z.object({ start: z.number().int(), end: z.number().int() }).strict()),
        })
        .strict(),
    ),
  })
  .strict();

export function verifySemanticResult(
  row: z.infer<typeof resultSchema>["rows"][number] | undefined,
  symbol: string,
  reads: readonly z.infer<typeof readPoint>[],
) {
  if (
    row?.symbol !== symbol ||
    JSON.stringify(row.reads) !==
      JSON.stringify(reads.map((read) => ({ start: read.generatedStart, end: read.generatedEnd })))
  )
    throw new Error("unregistered/changed semantic read/tool");
}

export function admitSemanticDirectory(root: string, directory: string) {
  if (
    fs.realpathSync(root) !== root ||
    !path.isAbsolute(directory) ||
    path.resolve(directory) !== directory ||
    !directory.startsWith(`${root}${path.sep}tmp${path.sep}`)
  )
    throw new Error("semantic adapter directory/root mismatch");
  let existing = directory;
  while (!fs.existsSync(existing)) existing = path.dirname(existing);
  if (fs.realpathSync(existing) !== existing)
    throw new Error("semantic adapter destination symlink");
  fs.mkdirSync(directory, { recursive: true });
  if (fs.realpathSync(directory) !== directory)
    throw new Error("semantic adapter destination changed");
}

function verifyPhysicalContextSources(root: string, contexts: readonly RuntimeUnusedContext[]) {
  for (const context of contexts)
    for (const [name, source] of context.origin.raw) {
      const physical = readUnusedPhysicalSource(root, name);
      if (source.sha256 !== physical.sha256 || source.code !== physical.code)
        throw new Error("changed physical semantic source bytes");
    }
}

export function currentSemanticContexts(root: string, contexts: readonly RuntimeUnusedContext[]) {
  verifyPhysicalContextSources(root, contexts);
  // Originは構築時にmapをcacheするため、現在のprovenanceから同epochを再検証する。
  return contexts.map((context): RuntimeUnusedContext => {
    const previous = context.origin;
    if (
      (context.name === "sequence-vm-test") !==
      (previous instanceof BrowserUnusedOrigin && previous.projectionLabel === "sequence-vm-test")
    )
      throw new Error("sequence VM realm requires finite owned projection");
    const raw = new Map(
      [...previous.raw].map(([name]) => [name, readUnusedPhysicalSource(root, name)]),
    );
    const origin =
      previous instanceof RuntimeUnusedOrigin
        ? new RuntimeUnusedOrigin(structuredClone(previous.provenance), raw)
        : new BrowserUnusedOrigin(
            previous.assembled,
            previous.map,
            structuredClone(previous.programs),
            raw,
            previous.projectionLabel,
          );
    return { ...context, origin };
  });
}
