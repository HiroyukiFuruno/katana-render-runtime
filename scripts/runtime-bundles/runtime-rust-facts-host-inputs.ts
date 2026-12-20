import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { isDeepStrictEqual } from "node:util";
import type { z } from "zod";
import { packageRoots, sourceFiles } from "./runtime-rust-facts-host-metadata";

export { parseRustFactsHostMetadata } from "./runtime-rust-facts-host-metadata";

import {
  hostEnvironmentDigest,
  hostFileRecord,
  hostInputsSchema,
} from "./runtime-rust-facts-host-protocol";

export { hostFileRecord } from "./runtime-rust-facts-host-protocol";
export type RustFactsHostInputs = z.infer<typeof hostInputsSchema>;

export const hostAuthorityFiles = Object.freeze([
  "Cargo.toml",
  "Cargo.lock",
  "Justfile",
  "moon.yml",
  "package.json",
  "bun.lock",
  "scripts/runtime-bundles/runtime-rust-facts-host.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-inputs.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-protocol.ts",
  "scripts/runtime-bundles/mathjax-source-files.ts",
  "scripts/runtime-bundles/mathjax-owned-diagnostics.ts",
  "scripts/runtime-bundles/pre-split-mathjax-facts.ts",
  "scripts/runtime-bundles/pre-split-facts.ts",
  "scripts/runtime-bundles/pre-split-rust.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-metadata.ts",
  "crates/kdr-linter/tests/support/pre_split_fixture.rs",
  "scripts/runtime-bundles/runtime-unused-mathjax.ts",
  "scripts/runtime-bundles/runtime-unused-native-width-hash.ts",
  "scripts/runtime-bundles/runtime-unused-rust-classic.ts",
  "scripts/html/harness-contract-graph.ts",
  "scripts/html/harness-contract-policy.json",
  "scripts/quality/owned-validation-contract.ts",
] as const);

function configurationFiles(root: string, environment: NodeJS.ProcessEnv): string[] {
  const home = environment.HOME ?? os.homedir();
  const bases = [environment.CARGO_HOME ?? path.join(home, ".cargo")];
  const ancestors: string[] = [];
  let directory = root;
  for (;;) {
    bases.push(path.join(directory, ".cargo"));
    ancestors.push(directory);
    const parent = path.dirname(directory);
    if (parent === directory) break;
    directory = parent;
  }
  const files = [...new Set(bases)]
    .flatMap((base) => ["config", "config.toml"].map((name) => path.join(base, name)))
    .filter((file) => fs.lstatSync(file, { throwIfNoEntry: false }) !== undefined);
  files.push(
    ...ancestors
      .flatMap((ancestor) =>
        ["rust-toolchain", "rust-toolchain.toml"].map((name) => path.join(ancestor, name)),
      )
      .filter((file) => fs.lstatSync(file, { throwIfNoEntry: false }) !== undefined),
  );
  const settings = path.join(
    environment.RUSTUP_HOME ?? path.join(home, ".rustup"),
    "settings.toml",
  );
  if (fs.lstatSync(settings, { throwIfNoEntry: false }) !== undefined) files.push(settings);
  return files;
}

function toolLocation(
  root: string,
  name: keyof RustFactsHostInputs["tools"],
  environment: NodeJS.ProcessEnv,
): string | null {
  const options = { cwd: root, PATH: environment.PATH ?? "" };
  if (name === "rtk" && environment.RTK !== undefined)
    return environment.RTK === "" ? null : Bun.which(environment.RTK, options);
  if (name === "bun")
    return environment === process.env ? process.execPath : Bun.which("bun", options);
  return Bun.which(name, options);
}

export function resolveRustFactsHostJust(
  root: string,
  environment: NodeJS.ProcessEnv = process.env,
): RustFactsHostInputs["tools"]["just"] {
  const invocationPath = toolLocation(root, "just", environment);
  if (
    !invocationPath ||
    !path.isAbsolute(invocationPath) ||
    path.resolve(invocationPath) !== invocationPath
  )
    throw new Error("Rust facts host Just invocation path differs");
  const source = fs.readFileSync(path.join(root, "Justfile"), "utf8");
  const declarations = source.match(/^\s*NATIVE_JUST_EXECUTABLE\s*[:+?]?=/gm) ?? [];
  if (
    declarations.length !== 1 ||
    !source.split(/\r?\n/).includes("NATIVE_JUST_EXECUTABLE := just_executable()")
  )
    throw new Error("Rust facts host Just executable declaration differs");
  const launcher = hostFileRecord(fs.realpathSync(invocationPath));
  const output = execFileSync(invocationPath, ["--evaluate", "NATIVE_JUST_EXECUTABLE"], {
    encoding: "utf8",
    cwd: root,
    env: environment,
    timeout: 120_000,
  });
  const selected = output.replace(/\r?\n$/u, "");
  if (
    !selected ||
    /[\r\n]/u.test(selected) ||
    !path.isAbsolute(selected) ||
    path.normalize(selected) !== selected
  )
    throw new Error("Rust facts host Just resolution differs");
  const executable = hostFileRecord(fs.realpathSync(selected));
  if (!isDeepStrictEqual(launcher, hostFileRecord(fs.realpathSync(invocationPath))))
    throw new Error("Rust facts host Just launcher changed");
  return { launcher, executable, invocationPath };
}

function currentTools(
  root: string,
  prepared?: RustFactsHostInputs["tools"],
  environment: NodeJS.ProcessEnv = process.env,
): RustFactsHostInputs["tools"] {
  const names = ["just", "cargo", "rustc", "rtk", "python3", "bun"] as const;
  return hostInputsSchema.shape.tools.parse(
    Object.fromEntries(
      names.map((name) => {
        if (name === "just" && (!prepared || prepared.just.invocationPath !== undefined))
          return [name, resolveRustFactsHostJust(root, environment)];
        const located = toolLocation(root, name, environment);
        if (!located) {
          if (name === "rtk" && !environment.RTK) return [name, null];
          throw new Error(`missing Rust facts host tool: ${name}`);
        }
        const launcher = hostFileRecord(fs.realpathSync(located));
        let file = prepared?.[name]?.executable.path ?? launcher.path;
        const rustup = Bun.which("rustup", { cwd: root, PATH: environment.PATH ?? "" });
        if (
          !prepared &&
          ["cargo", "rustc"].includes(name) &&
          rustup &&
          hostFileRecord(fs.realpathSync(rustup)).sha256 === launcher.sha256
        )
          file = execFileSync(fs.realpathSync(rustup), ["which", name], {
            encoding: "utf8",
            cwd: root,
            env: environment,
          }).trim();
        return [name, { launcher, executable: hostFileRecord(file) }];
      }),
    ),
  );
}

export function currentRustFactsHostInputs(
  root: string,
  metadata: unknown,
  preparedTools?: RustFactsHostInputs["tools"],
  environment: NodeJS.ProcessEnv = process.env,
): RustFactsHostInputs {
  if (!path.isAbsolute(root) || fs.realpathSync(root) !== root || !fs.lstatSync(root).isDirectory())
    throw new Error("Rust facts host root is not canonical");
  const files = [
    ...packageRoots(root, metadata).flatMap(sourceFiles),
    // guard/lock/toml_loaderとvendored _tomliはPython sourceを使い、.pyc生成物は入力ではない。
    ...sourceFiles(path.join(root, "scripts/build")).filter((file) => file.endsWith(".py")),
    ...sourceFiles(path.join(root, "scripts/release")).filter((file) => file.endsWith(".py")),
    ...hostAuthorityFiles.map((relative) => path.join(root, relative)),
    ...configurationFiles(root, environment),
  ];
  return hostInputsSchema.parse({
    files: [...new Set(files)].sort().map(hostFileRecord),
    tools: currentTools(root, preparedTools, environment),
    environmentSha256: hostEnvironmentDigest(root, environment),
  });
}
