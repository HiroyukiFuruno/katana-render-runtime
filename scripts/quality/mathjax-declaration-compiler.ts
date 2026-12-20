import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import type { MathJaxTypeProject } from "./mathjax-declaration-contract";

export const MATHJAX_RUNTIME =
  "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime/render_mathjax.js";

export function sha(source: string): string {
  return createHash("sha256").update(source).digest("hex");
}
export function samePaths(actual: Iterable<string>, expected: Iterable<string>): boolean {
  return [...actual].sort().join("\0") === [...expected].sort().join("\0");
}
export function requireBoundary(valid: boolean, reason: string): void {
  if (!valid) throw new Error(reason);
}
export function profileFlags(project: MathJaxTypeProject, consumer: boolean): void {
  const options = project.options;
  for (const flag of [
    "strict",
    "noImplicitAny",
    "strictNullChecks",
    "noUncheckedIndexedAccess",
    "exactOptionalPropertyTypes",
    "useUnknownInCatchVariables",
    "noUnusedLocals",
    "noUnusedParameters",
    "noEmit",
  ])
    requireBoundary(options[flag] === true, `MathJax strict option missing: ${flag}`);
  for (const flag of ["allowJs", "checkJs", "skipLibCheck"])
    requireBoundary(options[flag] === consumer, `MathJax profile option mismatch: ${flag}`);
  requireBoundary(
    JSON.stringify(options.lib) === '["es2024"]' && JSON.stringify(options.types) === "[]",
    "MathJax profile must use ES2024/types[] without DOM",
  );
}
export function lockEntry(source: string, name: string): string {
  const prefix = `"${name}": [`;
  const rows = source
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line.startsWith(prefix));
  requireBoundary(rows.length === 1, `missing or ambiguous Bun lock entry: ${name}`);
  const row = rows[0];
  if (!row) throw new Error("missing Bun lock entry");
  const entry: unknown = JSON.parse(row.slice(row.indexOf(":") + 1).replace(/,$/, ""));
  return sha(JSON.stringify(entry));
}
const installedRoot = fs.realpathSync(path.resolve(import.meta.dir, "../.."));
export function installed(name: string): string {
  const file = path.join(installedRoot, name);
  requireBoundary(fs.realpathSync(file) === file, `symlinked compiler input: ${name}`);
  return fs.readFileSync(file, "utf8");
}
export function compilerFiles(root: string, profile: string): string[] {
  const result = execFileSync(
    "bunx",
    [
      "--no-install",
      "tsc",
      "--listFilesOnly",
      "--pretty",
      "false",
      "--project",
      path.join(root, profile),
    ],
    { cwd: installedRoot, encoding: "utf8" },
  );
  return result.split(/\r?\n/).filter(Boolean);
}
export function closure(
  root: string,
  inputs: string[],
  read: (name: string) => string,
  vendor: ReadonlyMap<string, string>,
  libs: ReadonlyMap<string, string>,
  pins: string[],
): Set<string> {
  const owned = new Set<string>();
  const foundVendor = new Set<string>();
  const foundLibs = new Set<string>();
  const nativeLib = path.join(
    installedRoot,
    "node_modules/@typescript",
    `typescript-${process.platform}-${process.arch}`,
    "lib",
  );
  for (const file of inputs) {
    requireBoundary(path.isAbsolute(file), "nonphysical compiler input");
    const relative = path.relative(root, file).replaceAll(path.sep, "/");
    let source: string;
    if (path.dirname(file) === nativeLib) {
      const name = path.basename(file);
      source = installed(path.relative(installedRoot, file));
      requireBoundary(libs.get(name) === sha(source), `unknown or changed compiler lib: ${name}`);
      foundLibs.add(name);
    } else {
      source = read(relative);
      if (vendor.has(relative)) {
        requireBoundary(
          vendor.get(relative) === sha(source),
          `changed official MathJax declaration: ${relative}`,
        );
        foundVendor.add(relative);
      } else {
        requireBoundary(
          !relative.startsWith("node_modules/"),
          `unapproved external declaration: ${relative}`,
        );
        requireBoundary(
          relative === MATHJAX_RUNTIME || relative.endsWith(".d.ts"),
          `unexpected owned compiler input: ${relative}`,
        );
        if (relative.endsWith(".d.ts")) owned.add(relative);
      }
    }
    pins.push(`${file}\0${sha(source)}\n`);
  }
  requireBoundary(samePaths(foundLibs, libs.keys()), "incomplete compiler ES declaration closure");
  if (vendor.size)
    requireBoundary(
      samePaths(foundVendor, vendor.keys()),
      "MathJax official declaration closure changed",
    );
  return owned;
}
