import fs from "node:fs";
import path from "node:path";
import type { z } from "zod";
import type { ContractPolicy } from "../html/harness-contract-graph";
import { MANAGED_FULL_COMPARE_COMMAND, MANAGED_FULL_COMPARE_RECIPE } from "./owned-input-sets";
import type { OwnedValidationIssue, OwnedValidationReport } from "./owned-report";
import { safeFile, type typeConfiguration } from "./owned-type-projects";

export interface ContractContext {
  root: string;
  index: { tracked: string[]; untracked: string[] };
  tracked: Set<string>;
  visible: Set<string>;
  policy: ContractPolicy;
  recipes: Map<string, string>;
  localRecipes: Set<string>;
  ciRecipes: Set<string>;
  local: Set<string>;
  ci: Set<string>;
  rtkProxyCommandVerified: boolean;
  pythonEntries?: Map<string, string>;
  issues: OwnedValidationIssue[];
  moonCacheFixtureBinding?: OwnedValidationReport["moonCacheFixture"];
  parserBodyOnloadBinding?: OwnedValidationReport["parserBodyOnload"];
  mathJaxInputDigest?: string;
  read: (name: string) => string;
}
export interface TypeScope {
  name: string;
  files: Set<string>;
  options: z.infer<typeof typeConfiguration>["compilerOptions"];
}

export function add(context: ContractContext, code: string, name: string, detail = ""): void {
  context.issues.push({ code, path: name, detail });
}
export function relative(root: string, absolute: string): string {
  return path.relative(root, absolute).replaceAll(path.sep, "/");
}
export function read(root: string, name: string): string {
  return fs.readFileSync(safeFile(root, name), "utf8");
}
export function createContractRead(root: string): (name: string) => string {
  const cache = new Map<string, string>();
  return (name) => {
    const file = safeFile(root, name);
    const key = `${file}\0utf8`;
    const cached = cache.get(key);
    if (cached !== undefined) return cached;
    const source = fs.readFileSync(file, "utf8");
    cache.set(key, source);
    return source;
  };
}
export function json(root: string, name: string): unknown {
  return JSON.parse(read(root, name));
}
export function matches(name: string, pattern: string): boolean {
  return new Bun.Glob(pattern).match(name) || new Bun.Glob(`${pattern}/**`).match(name);
}
export function included(name: string, patterns: string[]): boolean {
  return (
    patterns.some((pattern) => !pattern.startsWith("!") && matches(name, pattern)) &&
    !patterns.some((pattern) => pattern.startsWith("!") && matches(name, pattern.slice(1)))
  );
}
export function registered(context: ContractContext, recipe: string): boolean {
  return context.local.has(recipe) && context.ci.has(recipe);
}

export function verifyManagedFullCompareLockRoute(context: ContractContext): boolean {
  if (context.recipes.get(MANAGED_FULL_COMPARE_RECIPE)?.trim() !== MANAGED_FULL_COMPARE_COMMAND) {
    add(context, "managed-full-compare-lock-unverified", "Justfile", MANAGED_FULL_COMPARE_RECIPE);
    return false;
  }
  return true;
}
