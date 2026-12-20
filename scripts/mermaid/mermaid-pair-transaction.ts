import { randomUUID } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import type { MermaidPairInput, MermaidPairManifest } from "./mermaid-pair-contract";
import type { pairPaths } from "./mermaid-pair-invariants";

export function createAttemptWorkspace(input: MermaidPairInput): string {
  const attemptDirectory = input.attemptDirectory ?? input.directory;
  if (!fs.existsSync(attemptDirectory) || fs.lstatSync(attemptDirectory).isSymbolicLink()) {
    throw new Error(`Mermaid pair attempt directory is missing or unsafe: ${attemptDirectory}`);
  }
  if (fs.lstatSync(input.directory).isSymbolicLink()) {
    throw new Error("Mermaid pair output and attempt paths must not use symlink aliases");
  }
  const realOutput = fs.realpathSync(input.directory);
  const realAttempt = fs.realpathSync(attemptDirectory);
  const relativeAttempt = path.relative(realOutput, realAttempt);
  if (relativeAttempt.startsWith("..") || path.isAbsolute(relativeAttempt)) {
    throw new Error(`Mermaid pair attempt directory escapes output directory: ${attemptDirectory}`);
  }
  return fs.mkdtempSync(path.join(attemptDirectory, `.publish-${input.slug}-${randomUUID()}-`));
}

export function assertPairTargetsSafe(paths: ReturnType<typeof pairPaths>) {
  for (const target of Object.values(paths)) {
    if (fs.existsSync(target) && fs.lstatSync(target).isSymbolicLink()) {
      throw new Error(`Mermaid pair target must not be a symlink: ${target}`);
    }
  }
}

export function writeStagedPair(
  staged: ReturnType<typeof pairPaths>,
  input: MermaidPairInput,
  manifest: MermaidPairManifest,
) {
  fs.writeFileSync(staged.svg, input.sourceSvg, { flag: "wx" });
  fs.writeFileSync(staged.renderedSvg, input.renderedSvg, { flag: "wx" });
  fs.writeFileSync(staged.png, input.png, { flag: "wx" });
  fs.writeFileSync(staged.manifest, `${JSON.stringify(manifest, null, 2)}\n`, { flag: "wx" });
}

export function commitPair(
  paths: ReturnType<typeof pairPaths>,
  staged: ReturnType<typeof pairPaths>,
  attemptDir: string,
  backups: Map<string, string | null>,
) {
  for (const key of ["svg", "renderedSvg", "png"] as const) {
    backupTarget(paths[key], path.join(attemptDir, `previous-${key}`), backups);
    fs.renameSync(staged[key], paths[key]);
  }
  backupTarget(paths.manifest, path.join(attemptDir, "previous-manifest"), backups);
  fs.renameSync(staged.manifest, paths.manifest);
}

function backupTarget(target: string, backup: string, backups: Map<string, string | null>) {
  if (!fs.existsSync(target)) {
    backups.set(target, null);
    return;
  }
  fs.renameSync(target, backup);
  backups.set(target, backup);
}

export function rollbackPair(
  paths: ReturnType<typeof pairPaths>,
  backups: Map<string, string | null>,
  attemptDir: string,
) {
  for (const target of Object.values(paths)) {
    if (backups.has(target) && fs.existsSync(target)) {
      const failed = path.join(attemptDir, `failed-${path.basename(target)}`);
      fs.renameSync(target, failed);
    }
  }
  for (const [target, backup] of backups) {
    if (backup !== null && fs.existsSync(backup)) fs.renameSync(backup, target);
  }
}
