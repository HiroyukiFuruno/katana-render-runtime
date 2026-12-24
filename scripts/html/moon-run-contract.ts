import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import {
  moonStaticTaskProjection,
  policyContract,
  REVIEWED_MOON_VERSION,
} from "./harness-contract-graph";
import moonAuthorityInputs from "./moon-authority-inputs.json";
import {
  bytesSha256,
  head,
  type MoonAuthorityName,
  type MoonRunContract,
  type moonAuthorityNames,
  moonAuthorityRegistry,
  type moonEntry,
  runContract,
} from "./moon-run-schema";

function authorityBytes(root: string, name: (typeof moonAuthorityNames)[number]): Buffer {
  const file = path.resolve(root, name);
  if (
    !file.startsWith(`${root}${path.sep}`) ||
    !fs.realpathSync(file).startsWith(`${root}${path.sep}`)
  )
    throw new Error(`external Moon authority: ${name}`);
  if (!fs.lstatSync(file).isFile()) throw new Error(`non-regular Moon authority: ${name}`);
  return fs.readFileSync(file);
}
function validatedMoonAuthorityNames(): readonly MoonAuthorityName[] {
  const registry = moonAuthorityRegistry.parse(moonAuthorityInputs);
  const names = Object.keys(registry.inputs);
  if (
    !names.includes("scripts/html/moon-authority-inputs.json") ||
    !names.includes("scripts/html/harness-contract-cli.ts") ||
    !names.includes("scripts/hooks/run_parallel_checks.py") ||
    names.some(
      (name) =>
        name.startsWith("/") ||
        name.includes("\\") ||
        name.split("/").some((part) => part.length === 0 || part === "." || part === ".."),
    )
  )
    throw new Error("invalid Moon authority input registry");
  return names as MoonAuthorityName[];
}

export function repositoryIdentity(root: string): { root: string; head: string } {
  const physicalRoot = fs.realpathSync(root);
  const environment = Object.fromEntries(
    Object.entries(process.env).filter(([name]) => !name.startsWith("GIT_")),
  );
  const git = Bun.spawnSync(
    ["git", "--no-replace-objects", "rev-parse", "--show-toplevel", "HEAD"],
    { cwd: physicalRoot, env: environment },
  );
  if (git.exitCode !== 0) throw new Error("current Git repository identity is unavailable");
  const [topLevel, currentHead, ...extra] = git.stdout.toString().trim().split(/\r?\n/);
  if (!topLevel || extra.length || fs.realpathSync(topLevel) !== physicalRoot)
    throw new Error("run Moon verification from the physical Git repository root");
  return { root: physicalRoot, head: head.parse(currentHead) };
}

function assertMoonLock(source: string): void {
  const lock = z
    .object({
      workspaces: z.object({
        "": z.object({
          devDependencies: z.object({ "@moonrepo/cli": z.literal(REVIEWED_MOON_VERSION) }),
        }),
      }),
      packages: z.record(z.string(), z.unknown()),
    })
    .parse(Bun.JSONC.parse(source));
  const entry = z
    .tuple([
      z.string(),
      z.string(),
      z.object({ optionalDependencies: z.record(z.string(), z.string()) }),
      z.string(),
    ])
    .parse(lock.packages["@moonrepo/cli"]);
  const platforms = [
    "linux-arm64-gnu",
    "linux-arm64-musl",
    "linux-x64-gnu",
    "linux-x64-musl",
    "macos-arm64",
    "macos-x64",
    "windows-x64-msvc",
  ];
  if (
    entry[0] !== `@moonrepo/cli@${REVIEWED_MOON_VERSION}` ||
    platforms.some(
      (platform) =>
        entry[2].optionalDependencies[`@moonrepo/core-${platform}`] !== REVIEWED_MOON_VERSION,
    )
  )
    throw new Error("Moon lock version or platform dependencies differ");
  for (const [name, version] of Object.entries(entry[2].optionalDependencies)) {
    const row = z.array(z.unknown()).min(1).parse(lock.packages[name]);
    if (
      !name.startsWith("@moonrepo/core-") ||
      version !== REVIEWED_MOON_VERSION ||
      row[0] !== `${name}@${REVIEWED_MOON_VERSION}`
    )
      throw new Error("Moon lock platform version differs");
  }
}

export function moonRunContract(
  root: string,
  entry: z.infer<typeof moonEntry> = "coverage",
): MoonRunContract {
  root = repositoryIdentity(root).root;
  const authorityNames = validatedMoonAuthorityNames();
  const contents = new Map(authorityNames.map((name) => [name, authorityBytes(root, name)]));
  const text = (name: (typeof moonAuthorityNames)[number]): string => {
    const bytes = contents.get(name);
    if (!bytes) throw new Error(`missing Moon authority: ${name}`);
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  };
  const workspace = z
    .looseObject({
      projects: z.looseObject({ krr: z.literal(".") }),
      versionConstraint: z.literal(`=${REVIEWED_MOON_VERSION}`),
      cache: z.strictObject({
        cas: z.strictObject({ verifyIntegrity: z.literal(true) }),
      }),
      experiments: z.strictObject({ casOutputsCache: z.literal(true) }),
      hasher: z.strictObject({
        ignorePatterns: z.tuple([z.literal("!/.moon/cache/**")]),
      }),
    })
    .parse(Bun.YAML.parse(text(".moon/workspace.yml")));
  z.looseObject({
    devDependencies: z.looseObject({ "@moonrepo/cli": z.literal(REVIEWED_MOON_VERSION) }),
  }).parse(JSON.parse(text("package.json")));
  assertMoonLock(text("bun.lock"));
  const policy = policyContract.parse(
    JSON.parse(text("scripts/html/harness-contract-policy.json")),
  );
  if (
    policy.moon?.project !== "krr" ||
    policy.moon.entry !== "coverage" ||
    policy.moon.workspace !== ".moon/workspace.yml" ||
    policy.moon.config !== "moon.yml"
  )
    throw new Error("unexpected KRR Moon policy");
  return runContract.parse({
    schema: 1,
    project: "krr",
    entry,
    version: workspace.versionConstraint.slice(1),
    inputSha256: Object.fromEntries(
      [...contents].map(([name, bytes]) => [name, bytesSha256(bytes)]),
    ),
    tasks: moonStaticTaskProjection(text("moon.yml"), "krr", entry),
  });
}
