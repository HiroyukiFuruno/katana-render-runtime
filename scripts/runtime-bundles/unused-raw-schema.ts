import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";

import type { standardRawSnapshot } from "./unused-raw-report";

export const standardRawSchema = z.object({
  summary: z.object({
    errors: z.number().int().nonnegative(),
    warnings: z.number().int().nonnegative(),
    infos: z.number().int().nonnegative(),
    changed: z.number().int().nonnegative(),
    unchanged: z.number().int().nonnegative(),
    skipped: z.number().int().nonnegative(),
    diagnosticsNotPrinted: z.number().int().nonnegative(),
  }),
  diagnostics: z.array(
    z
      .object({
        severity: z.enum(["error", "warning", "info"]),
        category: z.string(),
        message: z.string(),
      })
      .passthrough(),
  ),
});
type StandardRawSnapshot = ReturnType<typeof standardRawSnapshot>;
export const collectedRawRuns = new WeakMap<object, string>();
export interface StandardUnusedRawRun {
  readonly root: string;
  readonly directory: string;
  readonly reportPath: string;
  readonly reportSha256: string;
  readonly exitCode: number;
  readonly argv: readonly string[];
  readonly snapshot: StandardRawSnapshot;
  readonly elapsedMs: number;
}
export const digest = (bytes: Uint8Array | string) =>
  createHash("sha256").update(bytes).digest("hex");

export function unusedGateDirectory(root: string, directory: string) {
  if (
    fs.realpathSync(root) !== root ||
    !path.isAbsolute(directory) ||
    path.resolve(directory) !== directory ||
    !directory.startsWith(`${root}${path.sep}tmp${path.sep}`)
  )
    throw new Error("unused gate directory/root mismatch");
  let current = root;
  for (const part of path.relative(root, directory).split(path.sep)) {
    current = path.join(current, part);
    if (!fs.existsSync(current)) fs.mkdirSync(current);
    if (
      fs.lstatSync(current).isSymbolicLink() ||
      !fs.lstatSync(current).isDirectory() ||
      fs.realpathSync(current) !== current
    )
      throw new Error("unused gate evidence symlink/non-directory");
  }
}
