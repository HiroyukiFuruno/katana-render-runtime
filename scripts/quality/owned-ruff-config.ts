import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { z } from "zod";
import { add, type ContractContext, read } from "./owned-context";
import { safeFile } from "./owned-type-projects";

function hasRuffConfiguration(root: string, name: string): boolean {
  if (name.endsWith("ruff.toml")) return true;
  const parsed: unknown = Bun.TOML.parse(read(root, name));
  if (typeof parsed !== "object" || parsed === null || !("tool" in parsed)) return false;
  const tool = z.record(z.string(), z.unknown()).safeParse(parsed.tool);
  return tool.success && Object.hasOwn(tool.data, "ruff");
}
function ancestorDirectories(file: string): string[] {
  const directories: string[] = [];
  let directory = path.posix.dirname(file);
  while (true) {
    directories.push(directory);
    if (directory === ".") return directories;
    const parent = path.posix.dirname(directory);
    directory = parent === directory ? "." : parent;
  }
}
function activeRuffConfig(context: ContractContext, name: string): boolean {
  const absolute = path.join(context.root, name);
  try {
    fs.lstatSync(absolute);
  } catch (error) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT") return false;
    throw error;
  }
  try {
    safeFile(context.root, name);
  } catch (error) {
    add(
      context,
      "unsafe-ruff-config",
      name,
      error instanceof Error ? error.message : String(error),
    );
    return true;
  }
  return hasRuffConfiguration(context.root, name);
}
export function ruffConfigAncestors(context: ContractContext, pythonFiles: string[]): string[] {
  const directories = new Set(pythonFiles.flatMap(ancestorDirectories));
  const names = [...directories].flatMap((directory) =>
    ["ruff.toml", ".ruff.toml", "pyproject.toml"].map((config) =>
      path.posix.join(directory, config),
    ),
  );
  return names.filter((name) => activeRuffConfig(context, name)).sort();
}
function externalConfigExists(absolute: string): boolean {
  try {
    fs.lstatSync(absolute);
    return true;
  } catch (error) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT") return false;
    throw error;
  }
}
function externalConfigComponentsSafe(context: ContractContext, absolute: string): boolean {
  let current = path.parse(absolute).root;
  const segments = absolute.slice(current.length).split(path.sep);
  for (const [index, segment] of segments.entries()) {
    current = path.join(current, segment);
    const stat = fs.lstatSync(current);
    if (stat.isSymbolicLink() || (index < segments.length - 1 && !stat.isDirectory())) {
      add(context, "unsafe-ruff-config", absolute);
      return false;
    }
    if (index === segments.length - 1 && !stat.isFile()) {
      add(context, "unsafe-ruff-config", absolute);
      return false;
    }
  }
  return true;
}
function externalRuffConfigStatus(
  context: ContractContext,
  absolute: string,
): "missing" | "unsafe" | "file" {
  if (!externalConfigExists(absolute)) return "missing";
  return externalConfigComponentsSafe(context, absolute) ? "file" : "unsafe";
}
function activeExternalRuffConfig(context: ContractContext, absolute: string): boolean {
  const status = externalRuffConfigStatus(context, absolute);
  if (status === "missing") return false;
  if (status === "unsafe") return true;
  if (path.basename(absolute) !== "pyproject.toml") return true;
  const parsed: unknown = Bun.TOML.parse(fs.readFileSync(absolute, "utf8"));
  if (typeof parsed !== "object" || parsed === null || !("tool" in parsed)) return false;
  const tool = z.record(z.string(), z.unknown()).safeParse(parsed.tool);
  return tool.success && Object.hasOwn(tool.data, "ruff");
}
export function externalRuffConfigs(context: ContractContext): string[] {
  const directories = new Set<string>();
  let parent = path.dirname(context.root);
  while (true) {
    directories.add(parent);
    const next = path.dirname(parent);
    if (next === parent) break;
    parent = next;
  }
  const configHome = process.env.XDG_CONFIG_HOME || path.join(os.homedir(), ".config");
  directories.add(path.join(configHome, "ruff"));
  const names = [...directories].flatMap((directory) =>
    ["ruff.toml", ".ruff.toml", "pyproject.toml"].map((config) => path.join(directory, config)),
  );
  return [...new Set(names)].filter((name) => activeExternalRuffConfig(context, name)).sort();
}
