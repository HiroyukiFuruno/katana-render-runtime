import fs from "node:fs";
import path from "node:path";
import {
  javaScriptTypeReader,
  typeScriptToolBinding,
  typeScriptToolInspectionScope,
} from "../quality/owned-type-projects";
import { executionGraph, policyContract } from "./harness-contract-graph";
import { record } from "./moon-run-schema";

function strings(value: unknown): string[] {
  if (!Array.isArray(value) || !value.every((member) => typeof member === "string"))
    throw new Error("expected string array");
  return value as string[];
}
export function readJson(root: string, name: string): Record<string, unknown> {
  const file = path.resolve(root, name);
  if (
    !file.startsWith(`${root}${path.sep}`) ||
    !fs.realpathSync(file).startsWith(`${root}${path.sep}`)
  )
    throw new Error(`external configuration: ${name}`);
  return record(JSON.parse(fs.readFileSync(file, "utf8")));
}

export function resolveRepositoryCode(
  root: string,
  codeRoots: string[],
  reference: string,
  importer: string | undefined,
): string {
  const resolved = Bun.resolveSync(reference, path.resolve(root, importer ?? "package.json"));
  const physical = fs.realpathSync(resolved);
  if (!physical.startsWith(`${root}${path.sep}`))
    throw new Error(`external code resolution: ${reference}`);
  const name = path.relative(root, physical).replaceAll(path.sep, "/");
  if (!codeRoots.some((codeRoot) => name.startsWith(codeRoot)))
    throw new Error(`unmanaged code resolution: ${reference}`);
  return name;
}
export function repositorySnapshot(root: string, declaredCode: string[]) {
  const policy = policyContract.parse(readJson(root, "scripts/html/harness-contract-policy.json"));
  if (
    policy.schema !== 1 ||
    !policy.codeRoots.every((name) => ["scripts/", "crates/"].includes(name))
  )
    throw new Error("invalid contract policy");
  const read = (name: string): string | undefined => {
    const file = path.resolve(root, name);
    if (!file.startsWith(`${root}${path.sep}`)) return undefined;
    if (!fs.existsSync(file)) return undefined;
    if (!fs.realpathSync(file).startsWith(`${root}${path.sep}`))
      throw new Error(`external source symlink: ${name}`);
    return fs.readFileSync(file, "utf8");
  };
  const pkg = readJson(root, "package.json");
  const scripts = Object.fromEntries(
    Object.entries(record(pkg.scripts)).map(([key, value]) => {
      if (typeof value !== "string") throw new Error("invalid package script");
      return [key, value];
    }),
  );
  const biome = record(readJson(root, "biome.json").files);
  const types = readJson(root, "tsconfig.json");
  const git = Bun.spawnSync(["git", "ls-files", "--cached", "-z"], { cwd: root });
  if (git.exitCode !== 0) throw new Error("Git tracked-file authority unavailable");
  const codeFiles = [
    ...new Bun.Glob("scripts/html/**/*.{ts,tsx,js,mjs,cjs,py,sh}").scanSync({ cwd: root }),
  ];
  const includeMatches = (patterns: string[]): Record<string, number> =>
    Object.fromEntries(
      patterns
        .filter(
          (pattern) =>
            !pattern.startsWith("!") &&
            /^(scripts\/|crates\/|tests\/fixtures\/quality-cache\/)/.test(pattern),
        )
        .map((pattern) => [
          pattern,
          [...new Bun.Glob(pattern).scanSync({ cwd: root, onlyFiles: true, followSymlinks: false })]
            .length,
        ]),
    );
  const tracked = new Set(git.stdout.toString().split("\0").filter(Boolean));
  const javaScriptTyped = javaScriptTypeReader(root, { scripts }, tracked);
  const externalToolScope = typeScriptToolInspectionScope(root);
  const scopedExternalToolResolver = externalToolScope.resolve;
  const externalToolResolver = typeScriptToolBinding(root);
  const snapshot = {
    root,
    policy,
    read,
    graph: executionGraph(
      policy,
      read,
      scripts,
      new Set(Object.keys(record(pkg.devDependencies))),
      codeFiles,
      (reference, importer) => resolveRepositoryCode(root, policy.codeRoots, reference, importer),
      scopedExternalToolResolver,
    ),
    codeFiles,
    declaredCode,
    tracked,
    javaScriptTyped,
    externalToolResolver,
    biomeIncludes: strings(biome.includes),
    typeIncludes: strings(types.include),
    typeExcludes: strings(types.exclude),
    scopeMatches: {
      biome: includeMatches(strings(biome.includes)),
      types: includeMatches(strings(types.include)),
    },
    authorityFiles: [
      "scripts/html/harness-contract-policy.json",
      "Justfile",
      "package.json",
      "biome.json",
      "tsconfig.json",
      policy.ciWorkflow,
      policy.localBridge.source,
      ...(policy.moon ? [policy.moon.workspace, policy.moon.config] : []),
      ...(policy.rust ? [policy.rust.workspace] : []),
    ],
  };
  externalToolScope.verify();
  return snapshot;
}
