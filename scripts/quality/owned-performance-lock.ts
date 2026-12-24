import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { add, type ContractContext } from "./owned-context";
import { PERFORMANCE_HARNESS, strings } from "./owned-input-paths";
import { parsePerformanceManifest } from "./owned-performance-manifest";

function readLock(context: ContractContext, name: string) {
  return z
    .object({
      version: z.literal(4),
      package: z.array(
        z
          .object({
            name: z.string(),
            version: z.string(),
            source: z.string().optional(),
            checksum: z.string().optional(),
            dependencies: strings.default([]),
          })
          .passthrough(),
      ),
    })
    .strict()
    .parse(Bun.TOML.parse(context.read(name)));
}

export function performanceManifestAndLock(context: ContractContext, members: string[]): void {
  const manifest = parsePerformanceManifest(context);
  const lock = readLock(context, `${PERFORMANCE_HARNESS}/Cargo.lock`);
  const rootLock = readLock(context, "Cargo.lock");
  const version = z
    .string()
    .regex(/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/)
    .refine((value) => Bun.semver.satisfies(value, value));
  const candidate = z
    .object({
      package: z.object({
        name: z.literal("katana-render-runtime"),
        version: z.union([version, z.object({ workspace: z.literal(true) }).strict()]),
        workspace: z.literal("../..").optional(),
      }),
      workspace: z.never().optional(),
    })
    .parse(Bun.TOML.parse(context.read("crates/katana-render-runtime/Cargo.toml")));
  let candidateVersion = candidate.package.version;
  if (typeof candidateVersion !== "string") {
    // 固定candidateだけを既存member一覧へ拘束し、別workspaceの版を借りない。
    if (
      (context.policy.rust?.workspace ?? "Cargo.toml") !== "Cargo.toml" ||
      !members.includes("crates/katana-render-runtime")
    )
      throw new Error("candidate workspace membership is unverified");
    const intermediate = path.join(context.root, "crates/Cargo.toml");
    if (
      candidate.package.workspace === undefined &&
      fs.lstatSync(intermediate, { throwIfNoEntry: false })
    ) {
      z.object({ workspace: z.never().optional() }).parse(
        Bun.TOML.parse(context.read("crates/Cargo.toml")),
      );
    }
    const root = z
      .object({ workspace: z.object({ package: z.object({ version }) }) })
      .parse(Bun.TOML.parse(context.read("Cargo.toml")));
    candidateVersion = root.workspace.package.version;
  }
  const armPackages = lock.package.filter((row) => row.name === "katana-render-runtime");
  const harness = lock.package.filter((row) => row.name === manifest.package.name);
  const captureDependencies = [
    ["image", manifest.dependencies.image.version],
    ["url", manifest.dependencies.url.version],
  ] as const;
  const html = "katana-render-html";
  const owner = lock.package.filter((row) => row.name === html);
  const pinned = rootLock.package.filter((row) => row.name === html);
  const viaHtml =
    owner.length === 1 &&
    pinned.length === 1 &&
    owner[0]?.source === "registry+https://github.com/rust-lang/crates.io-index" &&
    owner[0].source === pinned[0]?.source &&
    owner[0].version === pinned[0].version &&
    /^[a-f0-9]{64}$/.test(owner[0].checksum ?? "") &&
    owner[0].checksum === pinned[0].checksum &&
    captureDependencies.every(
      ([name]) => owner[0]?.dependencies.includes(name) && pinned[0]?.dependencies.includes(name),
    );
  const registryDependencyPinned = ([name, version]: (typeof captureDependencies)[number]) => {
    const registry = "registry+https://github.com/rust-lang/crates.io-index";
    const harnessRows = lock.package.filter((row) => row.name === name);
    const rootRows = rootLock.package.filter((row) => row.name === name);
    const resolved = harnessRows[0]?.version;
    const immutableReferenceUrl =
      !viaHtml &&
      name === "url" &&
      harnessRows[0]?.checksum ===
        "ff67a8a4397373c3ef660812acab3268222035010ab8680ec4215f38ba3d0eed" &&
      rootRows[0]?.version === "2.5.9" &&
      rootRows[0]?.checksum === "f00cd2407bb42c0ef17be88d4cf020f5cceffd121665bac9b8b9493a369b3b1a";
    return (
      harnessRows.length === 1 &&
      rootRows.length === 1 &&
      resolved !== undefined &&
      (viaHtml ? Bun.semver.satisfies(resolved, `^${version}`) : resolved === version) &&
      harnessRows[0]?.source === registry &&
      rootRows[0]?.source === registry &&
      /^[a-f0-9]{64}$/.test(harnessRows[0]?.checksum ?? "") &&
      ((rootRows[0]?.version === resolved && harnessRows[0]?.checksum === rootRows[0]?.checksum) ||
        immutableReferenceUrl) &&
      harness[0]?.dependencies.includes(name) === true
    );
  };
  if (
    harness.length !== 1 ||
    harness[0]?.version !== manifest.package.version ||
    !harness[0]?.dependencies.includes("katana-render-runtime 0.4.23") ||
    !harness[0]?.dependencies.includes(`katana-render-runtime ${candidateVersion}`) ||
    !captureDependencies.every(registryDependencyPinned) ||
    armPackages.length !== 2 ||
    !armPackages.some(
      (row) =>
        row.version === "0.4.23" &&
        row.source === "registry+https://github.com/rust-lang/crates.io-index" &&
        /^[a-f0-9]{64}$/.test(row.checksum ?? ""),
    ) ||
    !armPackages.some(
      (row) =>
        row.version === candidateVersion &&
        row.source === undefined &&
        (row.dependencies.includes(html)
          ? viaHtml
          : owner.length === 0 &&
            pinned.length === 0 &&
            captureDependencies.every(([name]) => row.dependencies.includes(name))),
    )
  ) {
    add(context, "performance-harness-lock-unverified", `${PERFORMANCE_HARNESS}/Cargo.lock`);
  }
}
