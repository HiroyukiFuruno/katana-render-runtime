import { execFileSync } from "node:child_process";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { z } from "zod";
import { canonicalRegularFile } from "../mermaid/native-build-receipt";

import { digest } from "./unused-raw-schema";

function standardBiomeToolPin(lookupPath: string) {
  const physicalPath = canonicalRegularFile(fs.realpathSync(lookupPath), "standard Biome tool");
  return {
    lookupPath,
    physicalPath,
    symlink: fs.lstatSync(lookupPath).isSymbolicLink() ? fs.readlinkSync(lookupPath) : null,
    sha256: digest(fs.readFileSync(physicalPath)),
    size: fs.statSync(physicalPath).size,
  };
}

function standardBiomeNativePackage(platform: string, arch: string) {
  if (!["darwin", "linux", "win32"].includes(platform) || !["arm64", "x64"].includes(arch))
    throw new Error("unknown standard Biome platform");
  let musl = false;
  if (platform === "linux") {
    let output: Buffer;
    try {
      output = execFileSync("ldd", ["--version"], { stdio: ["pipe", "pipe", "pipe"] });
    } catch (error) {
      output = z.object({ stderr: z.instanceof(Buffer) }).parse(error).stderr;
    }
    musl = output.includes("musl");
  }
  return `@biomejs/cli-${platform}-${arch}${musl ? "-musl" : ""}`;
}

export function standardBiomeTools(root: string) {
  if (process.env.BIOME_BINARY) throw new Error("unknown standard Biome binary override");
  const searchPath = process.env.PATH ?? "",
    bunPath = Bun.which("bun", { cwd: root, PATH: searchPath });
  if (!bunPath) throw new Error("missing standard Biome Bun lookup");
  const runtime = standardBiomeToolPin(process.execPath),
    bun = standardBiomeToolPin(bunPath),
    alias = standardBiomeToolPin(path.join(root, "node_modules/.bin/biome")),
    wrapper = standardBiomeToolPin(path.join(root, "node_modules/@biomejs/biome/bin/biome")),
    packagePin = standardBiomeToolPin(path.join(root, "node_modules/@biomejs/biome/package.json")),
    pkg = z
      .object({
        name: z.literal("@biomejs/biome"),
        version: z.string(),
        bin: z.object({ biome: z.literal("bin/biome") }),
        optionalDependencies: z.record(z.string(), z.string()),
      })
      .parse(JSON.parse(fs.readFileSync(packagePin.physicalPath, "utf8")));
  // この公式launcherの有限platform選択を使い、未知wrapperからnative経路を推定しない。
  if (
    wrapper.sha256 !== "604b5fb4a8a461602c7d15dca699bd654ee5543dd580a2e986032aaa7bb6cfe3" ||
    alias.physicalPath !== wrapper.physicalPath ||
    bun.physicalPath !== runtime.physicalPath
  )
    throw new Error("changed standard Biome launcher/runtime resolution");
  const configured = z
    .object({ scripts: z.record(z.string(), z.string()) })
    .parse(JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8")));
  if (configured.scripts.node !== undefined)
    throw new Error("unknown standard Biome Node script lookup");
  const nodePath = Bun.which("node", {
    cwd: root,
    PATH: `${path.join(root, "node_modules/.bin")}${path.delimiter}${searchPath}`,
  });
  if (!nodePath) throw new Error("missing standard Biome Node lookup");
  const nodeRuntime = z
      .object({ execPath: z.string(), platform: z.string(), arch: z.string(), version: z.string() })
      .strict()
      .parse(
        JSON.parse(
          execFileSync(
            bun.physicalPath,
            [
              "run",
              "--silent",
              "node",
              "-p",
              "JSON.stringify({execPath:process.execPath,platform:process.platform,arch:process.arch,version:process.version})",
            ],
            { cwd: root, encoding: "utf8" },
          ),
        ),
      ),
    node = standardBiomeToolPin(nodeRuntime.execPath),
    nodeLookup = standardBiomeToolPin(nodePath),
    selected = standardBiomeNativePackage(nodeRuntime.platform, nodeRuntime.arch),
    require = createRequire(wrapper.physicalPath),
    native = standardBiomeToolPin(
      require.resolve(`${selected}/biome${nodeRuntime.platform === "win32" ? ".exe" : ""}`),
    ),
    nativePackage = standardBiomeToolPin(require.resolve(`${selected}/package.json`));
  if (node.physicalPath !== nodeLookup.physicalPath)
    throw new Error("changed standard Biome Node runtime resolution");
  z.object({
    name: z.literal(selected),
    version: z.literal(pkg.version),
    os: z.tuple([z.literal(nodeRuntime.platform)]),
    cpu: z.tuple([z.literal(nodeRuntime.arch)]),
  }).parse(JSON.parse(fs.readFileSync(nativePackage.physicalPath, "utf8")));
  if (pkg.optionalDependencies[selected] !== pkg.version)
    throw new Error("changed standard Biome native package identity");
  return {
    runtime,
    bun,
    node,
    nodeLookup,
    nodeRuntime,
    alias,
    wrapper,
    packagePin,
    native,
    nativePackage,
    searchPathSha256: digest(searchPath),
    version: pkg.version,
    platform: process.platform,
    arch: process.arch,
  };
}
