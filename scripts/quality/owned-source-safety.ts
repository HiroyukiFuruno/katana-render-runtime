import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import type { z } from "zod";
import { shellWords } from "../html/harness-contract-graph";
import { MATHJAX_TYPE_PROFILE } from "./mathjax-declaration-contract";
import { add, type ContractContext, matches, registered } from "./owned-context";
import { safeFile, type typeConfiguration } from "./owned-type-projects";

export function sourceSafety(context: ContractContext, names: string[]): boolean {
  let valid = true;
  for (const name of names) {
    try {
      safeFile(context.root, name);
    } catch (error) {
      valid = false;
      add(
        context,
        "unsafe-or-missing-source",
        name,
        error instanceof Error ? error.message : String(error),
      );
    }
  }
  return valid;
}
export function checksumAsset(context: ContractContext, name: string): boolean {
  const manifest = name.includes("/diagram_runtime/generated/")
    ? path.posix.join(path.posix.dirname(name), "runtime-bundles.sha256")
    : `${name}.sha256`;
  if (!fs.existsSync(path.join(context.root, manifest))) return false;
  const records = context
    .read(manifest)
    .trim()
    .split("\n")
    .map((line) => /^(\w{64})\s+\*?(.+)$/.exec(line));
  const selected = records.filter((record) => record?.[2] === path.posix.basename(name));
  const expected = selected[0]?.[1];
  if (
    selected.length !== 1 ||
    !expected ||
    !/^[a-f0-9]{64}$/.test(expected) ||
    sha(fs.readFileSync(safeFile(context.root, name))) !== expected
  )
    throw new Error(`asset checksum mismatch: ${name}`);
  if (!context.tracked.has(manifest)) add(context, "untracked-authority", manifest);
  return true;
}
export function sha(value: string | Uint8Array): string {
  return createHash("sha256").update(value).digest("hex");
}

export function staleIncludes(
  context: ContractContext,
  name: string,
  patterns: string[],
  base = "",
): void {
  const visible = context.index;
  const candidates = [...visible.tracked, ...visible.untracked];
  for (const pattern of patterns) {
    if (pattern.startsWith("!")) continue;
    const resolved = path.posix.join(base, pattern);
    if (
      /^(scripts|crates|tests)\//.test(resolved) &&
      !candidates.some((file) => matches(file, resolved))
    )
      add(context, "stale-static-include", name, resolved);
  }
}

export function typeSkippingIssues(
  context: ContractContext,
  name: string,
  options: z.infer<typeof typeConfiguration>["compilerOptions"],
): void {
  if (options.skipLibCheck === true && name !== MATHJAX_TYPE_PROFILE)
    add(context, "type-project-declaration-skipping", name);
  if (options.skipDefaultLibCheck === true || options.noCheck === true)
    add(context, "type-project-check-disabled", name);
}
export function verifyTypecheckDispatch(context: ContractContext): void {
  if (!registered(context, "typecheck")) add(context, "static-recipe-unregistered", "typecheck");
  if (shellWords(context.recipes.get("typecheck") ?? "").join("\0") !== "bun\0run\0typecheck")
    add(context, "typecheck-dispatch-unverified", "Justfile");
}
