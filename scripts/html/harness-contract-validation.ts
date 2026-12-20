import { createHash } from "node:crypto";
import path from "node:path";
import {
  externalToolBindingMatches,
  isCode,
  justRecipes,
  readJustfile,
  sourceCode,
} from "./harness-contract-graph";
import { languageRegistered, staticScopeErrors } from "./harness-contract-scopes";
import type { HarnessSnapshot } from "./harness-contract-types";

export function declaredValidationCode(value: unknown): string[] {
  if (Array.isArray(value)) return value.flatMap(declaredValidationCode);
  if (value === null || typeof value !== "object") return [];
  return Object.entries(value).flatMap(([key, member]) => {
    if (/^(?:codePaths|executableCodePaths)$/.test(key)) {
      if (
        !Array.isArray(member) ||
        !member.every((name) => typeof name === "string" && isCode(name))
      )
        throw new Error(`invalid ${key}`);
      return member as string[];
    }
    if (
      /(?:caller|runner|driver|worker|helper|wrapper|collector|freezer|evaluator|analyzer|owned|r6f|capture)(?:Path)?$/i.test(
        key,
      )
    ) {
      if (typeof member !== "string") throw new Error(`invalid declared code ${key}`);
      return isCode(member) ? [member] : [];
    }
    return declaredValidationCode(member);
  });
}

function emptyScopeErrors(matches: HarnessSnapshot["scopeMatches"]): string[] {
  return Object.entries(matches ?? {}).flatMap(([kind, patterns]) =>
    Object.entries(patterns)
      .filter(([, count]) => count === 0)
      .map(([pattern]) => `empty managed ${kind} include: ${pattern}`),
  );
}

function externalToolErrors(snapshot: HarnessSnapshot): string[] {
  const errors: string[] = [];
  for (const { lane, ...binding } of snapshot.graph.externalToolBindings ?? []) {
    const request = {
      kind: binding.kind,
      caller: binding.caller,
      target: binding.target,
      executable: binding.executable,
      argvClass: binding.argvClass,
      callerSourceSha256: binding.callerSourceSha256,
      callerAstSha256: binding.callerAstSha256,
      swcVersion: binding.swcVersion,
    };
    try {
      const source = snapshot.read(binding.caller);
      const current = snapshot.externalToolResolver?.(request);
      if (
        binding.caller !== "scripts/quality/owned-type-projects.ts" ||
        binding.target !== "node_modules/typescript/bin/tsc" ||
        !snapshot.tracked.has(binding.caller) ||
        !snapshot.graph[lane].has(binding.caller) ||
        source === undefined ||
        createHash("sha256").update(source).digest("hex") !== binding.callerSourceSha256 ||
        !externalToolBindingMatches(request, binding) ||
        !current ||
        !externalToolBindingMatches(request, current) ||
        JSON.stringify(current) !== JSON.stringify(binding)
      )
        errors.push(`external tool binding changed/unverified: ${binding.target}`);
    } catch {
      errors.push(`external tool binding unavailable: ${binding.target}`);
    }
  }
  return errors;
}

export function checkHarnessContract(input: HarnessSnapshot): string[] {
  const justfile = readJustfile(input.read);
  const snapshot = { ...input, justfile, recipes: justRecipes(justfile) };
  const errors = [
    ...snapshot.graph.errors,
    ...externalToolErrors(snapshot),
    ...emptyScopeErrors(snapshot.scopeMatches),
    ...(snapshot.authorityFiles ?? [])
      .filter((file) => !snapshot.tracked.has(file))
      .map((file) => `untracked contract authority: ${file}`),
  ];
  const names = new Set([
    ...snapshot.codeFiles,
    ...snapshot.declaredCode,
    ...snapshot.graph.local,
    ...snapshot.graph.ci,
  ]);
  const normalize = (name: string): string =>
    path.relative(snapshot.root, path.resolve(snapshot.root, name)).replaceAll(path.sep, "/");
  const check = (raw: string): void => {
    const name = normalize(raw);
    if (name.startsWith("../") || !snapshot.policy.codeRoots.some((root) => name.startsWith(root)))
      errors.push(`misplaced code: ${raw}`);
    if (!snapshot.tracked.has(name)) errors.push(`untracked code: ${name}`);
    errors.push(...staticScopeErrors(name, snapshot));
    if (!snapshot.graph.local.has(name) && !languageRegistered(name, snapshot))
      errors.push(`local registration missing: ${name}`);
    if (!snapshot.graph.ci.has(name) && !languageRegistered(name, snapshot))
      errors.push(`CI registration missing: ${name}`);
  };
  for (const raw of names) check(raw);
  for (const raw of snapshot.declaredCode) {
    const name = normalize(raw);
    if (
      !snapshot.policy.codeRoots.some((root) => name.startsWith(root)) ||
      !/\.[cm]?[jt]sx?$/.test(name)
    )
      continue;
    const source = snapshot.read(name);
    if (source === undefined) {
      errors.push(`missing declared code: ${name}`);
      continue;
    }
    for (const reference of sourceCode(source)) {
      if (reference.startsWith(".") && isCode(reference))
        check(path.posix.join(path.posix.dirname(name), reference));
    }
  }
  return [...new Set(errors)].sort();
}
