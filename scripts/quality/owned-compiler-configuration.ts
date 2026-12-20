import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { shellWords } from "../html/harness-contract-graph";
import { safeFile, safeRelative } from "./owned-compiler-path";

const strings = z.array(z.string());
export const typeConfiguration = z.object({
  files: strings.default([]),
  include: strings.optional(),
  compilerOptions: z.object({
    strict: z.boolean().optional(),
    noImplicitAny: z.boolean().optional(),
    strictNullChecks: z.boolean().optional(),
    noUnusedLocals: z.boolean().optional(),
    noUnusedParameters: z.boolean().optional(),
    useUnknownInCatchVariables: z.boolean().optional(),
    allowJs: z.boolean().optional(),
    checkJs: z.boolean().optional(),
    skipLibCheck: z.boolean().optional(),
    skipDefaultLibCheck: z.boolean().optional(),
    noCheck: z.boolean().optional(),
    noEmit: z.boolean().optional(),
    noUncheckedIndexedAccess: z.boolean().optional(),
    exactOptionalPropertyTypes: z.boolean().optional(),
    types: strings.optional(),
    lib: strings.optional(),
  }),
});
export function typeProjectNames(pkg: { scripts: { typecheck?: string | undefined } }): string[] {
  const commands = pkg.scripts.typecheck?.split(/\s*&&\s*/) ?? [];
  if (commands.length === 0) throw new Error("missing package typecheck script");
  return commands.map(typeProject);
}
function typeProject(command: string): string {
  const words = shellWords(command);
  if (/[;|`$<>]/.test(command) || words[0] !== "tsc" || !words.includes("--noEmit"))
    throw new Error("unsupported TypeScript checking command");
  let project = "tsconfig.json";
  let selected = false;
  for (let index = 1; index < words.length; index += 1) {
    const word = words[index];
    if (word === "--noEmit") continue;
    if ((word !== "-p" && word !== "--project") || selected || !words[index + 1])
      throw new Error("unsupported TypeScript checking option");
    project = words[index + 1] ?? "";
    selected = true;
    index += 1;
  }
  return project;
}
function typeSelectionPaths(name: string, base: string, patterns: string[]): void {
  for (const pattern of patterns) {
    if (
      path.posix.isAbsolute(pattern) ||
      path.win32.isAbsolute(pattern) ||
      !safeRelative(path.posix.join(base, pattern))
    )
      throw new Error(`external TypeScript selection: ${name}`);
  }
}

export function typeAuthorities(root: string, name: string, seen = new Set<string>()): string[] {
  if (seen.has(name)) throw new Error(`cyclic TypeScript config: ${name}`);
  seen.add(name);
  safeFile(root, name);
  const authorities = [name];
  const config = z
    .object({
      extends: z.union([z.string(), strings]).optional(),
      files: strings.optional(),
      include: strings.optional(),
      exclude: strings.optional(),
    })
    .parse(JSON.parse(fs.readFileSync(safeFile(root, name), "utf8")));
  const base = path.posix.dirname(name);
  typeSelectionPaths(name, base, [
    ...(config.files ?? []),
    ...(config.include ?? []),
    ...(config.exclude ?? []),
  ]);
  const parents = typeof config.extends === "string" ? [config.extends] : (config.extends ?? []);
  for (const parent of parents) {
    if (!parent.startsWith(".")) throw new Error(`unsupported package TypeScript config: ${name}`);
    const selected = path.posix.join(base, parent.endsWith(".json") ? parent : `${parent}.json`);
    authorities.push(...typeAuthorities(root, selected, new Set(seen)));
  }
  return authorities;
}
