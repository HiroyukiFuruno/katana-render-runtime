import { included } from "../quality/biome-glob";
import { rustRegistered } from "./harness-contract-rust";
import { pythonRegistered, shellRegistered } from "./harness-contract-scripts";
import type { RegisteredSnapshot } from "./harness-contract-types";

function covered(file: string, includes: string[], excludes: string[] = []): boolean {
  return (
    includes.some((pattern) => !pattern.startsWith("!") && new Bun.Glob(pattern).match(file)) &&
    ![
      ...includes.filter((pattern) => pattern.startsWith("!")).map((pattern) => pattern.slice(1)),
      ...excludes,
    ].some((pattern) => new Bun.Glob(pattern).match(file))
  );
}

export function staticScopeErrors(name: string, snapshot: RegisteredSnapshot): string[] {
  const registeredErrors = registeredLanguageErrors(name, snapshot);
  if (registeredErrors !== undefined) return registeredErrors;
  if (!/\.[cm]?[jt]sx?$/.test(name))
    return [`required static checks unavailable for code language: ${name}`];
  const errors: string[] = [];
  if (!included(name, snapshot.biomeIncludes)) errors.push(`lint scope missing: ${name}`);
  errors.push(...typedScopeErrors(name, snapshot));
  return errors;
}

function registeredLanguageErrors(
  name: string,
  snapshot: RegisteredSnapshot,
): string[] | undefined {
  if (name.endsWith(".sh"))
    return shellRegistered(name, snapshot)
      ? []
      : [`Bash syntax and ShellCheck registration unavailable: ${name}`];
  if (name.endsWith(".py"))
    return pythonRegistered(name, snapshot)
      ? []
      : [`Python Ruff + strict type check registration unavailable: ${name}`];
  if (name.endsWith(".rs"))
    return rustRegistered(name, snapshot)
      ? []
      : [`Rust workspace/Clippy registration unavailable: ${name}`];
  return undefined;
}

function typedScopeErrors(name: string, snapshot: RegisteredSnapshot): string[] {
  if (!/\.[cm]?jsx?$/.test(name))
    return covered(name, snapshot.typeIncludes, snapshot.typeExcludes)
      ? []
      : [`type scope missing: ${name}`];
  try {
    return snapshot.javaScriptTyped?.(name) === true ? [] : [`type scope missing: ${name}`];
  } catch (error) {
    return [`TypeScript project authority unavailable: ${name}: ${String(error)}`];
  }
}

export function languageRegistered(name: string, snapshot: RegisteredSnapshot): boolean {
  if (name.endsWith(".sh")) return shellRegistered(name, snapshot);
  if (name.endsWith(".py")) return pythonRegistered(name, snapshot);
  return name.endsWith(".rs") && rustRegistered(name, snapshot);
}
