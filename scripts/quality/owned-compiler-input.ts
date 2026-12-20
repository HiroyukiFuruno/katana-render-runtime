import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import type { ExternalToolBinding } from "../html/harness-contract-graph";
import { safeFile } from "./owned-compiler-path";
export const compilerRoot = path.resolve(import.meta.dir, "../..");
export type CompilerPin = ExternalToolBinding["inputPins"][number];
export const reviewedCompilerFiles: Record<string, string> = {
  "node_modules/typescript/package.json":
    "b9a1c544017a92c964254335b6baf8f26a4e5f0f41b5b0db800e3dea4019fec7",
  "node_modules/typescript/bin/tsc":
    "2219f428a7e55aaf1f7ad85b9b0f0cf5078aeb76ccc9a7c6036c92d48f492ffd",
  "node_modules/typescript/lib/tsc.js":
    "9c6ad88c8d3d040610d30368ee6bfcdca9499701e00361622206b99df7048cd3",
  "node_modules/typescript/lib/getExePath.js":
    "083bf332df9da3e16e19ad65c458255f14467aaa8f607e4adaa19b461a495bfa",
};
// registry identityはreview済みlock集合へ固定し、installed native bytesの公式認証とは区別する。
const reviewedCompilerLockSha256 =
  "25d889f81f65b0d76ba0dc7107d82c0c574c7be4cee64aa713c6b678380d8c50";

export function fileSha256(file: string): string {
  return createHash("sha256").update(fs.readFileSync(file)).digest("hex");
}

export function compilerInputPins(): CompilerPin[] {
  const names = [
    ...Object.keys(reviewedCompilerFiles),
    `node_modules/@typescript/typescript-${process.platform}-${process.arch}/package.json`,
    `node_modules/@typescript/typescript-${process.platform}-${process.arch}/lib/tsc${process.platform === "win32" ? ".exe" : ""}`,
  ];
  return names.map((name) => {
    const physicalPath = safeFile(compilerRoot, name);
    return { name, physicalPath, sha256: fileSha256(physicalPath) };
  });
}

export function verifyCompilerInputs(pins: CompilerPin[]): void {
  for (const input of pins) {
    const physical = safeFile(compilerRoot, input.name);
    if (physical !== input.physicalPath || fileSha256(physical) !== input.sha256)
      throw new Error(`TypeScript compiler input changed: ${input.name}`);
  }
}

export function compilerLockIdentities(root: string): ExternalToolBinding["lockIdentities"] {
  const selected = `@typescript/typescript-${process.platform}-${process.arch}`;
  const pkg = z
    .object({ devDependencies: z.object({ typescript: z.literal("7.1.2") }) })
    .parse(JSON.parse(fs.readFileSync(safeFile(root, "package.json"), "utf8")));
  const lock = z
    .object({
      workspaces: z.object({
        "": z.object({ devDependencies: z.object({ typescript: z.string() }) }),
      }),
      packages: z.record(z.string(), z.unknown()),
    })
    .parse(Bun.JSONC.parse(fs.readFileSync(safeFile(root, "bun.lock"), "utf8")));
  const rows = Object.entries(lock.packages)
    .filter(([name]) => name === "typescript" || name.startsWith("@typescript/typescript-"))
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  if (
    lock.workspaces[""].devDependencies.typescript !== pkg.devDependencies.typescript ||
    createHash("sha256").update(JSON.stringify(rows)).digest("hex") !== reviewedCompilerLockSha256
  )
    throw new Error("unreviewed TypeScript registry identity");
  return ["typescript", selected].map((name) => {
    const row = z
      .tuple([
        z.literal(`${name}@7.1.2`),
        z.literal(""),
        z.record(z.string(), z.unknown()),
        z.string().regex(/^sha512-[A-Za-z0-9+/]{86}==$/),
      ])
      .parse(lock.packages[name]);
    return { name, version: "7.1.2", defaultRegistry: true, integrity: row[3] };
  });
}

export function compilerPackageIdentity(): void {
  const selected = `@typescript/typescript-${process.platform}-${process.arch}`;
  const pkg = z
    .object({
      name: z.literal("typescript"),
      version: z.literal("7.1.2"),
      bin: z.object({ tsc: z.literal("./bin/tsc") }).strict(),
      type: z.literal("module"),
      imports: z.never().optional(),
      optionalDependencies: z.record(z.string(), z.string()),
    })
    .parse(
      JSON.parse(
        fs.readFileSync(safeFile(compilerRoot, "node_modules/typescript/package.json"), "utf8"),
      ),
    );
  if (pkg.optionalDependencies[selected] !== "7.1.2")
    throw new Error("unknown TypeScript native package");
  z.object({
    name: z.literal(selected),
    version: z.literal("7.1.2"),
    os: z.tuple([z.literal(process.platform)]),
    cpu: z.tuple([z.literal(process.arch)]),
  }).parse(
    JSON.parse(
      fs.readFileSync(safeFile(compilerRoot, `node_modules/${selected}/package.json`), "utf8"),
    ),
  );
}

export function compilerRuntime(): ExternalToolBinding["runtime"] {
  const version = Bun.version;
  const physical = fs.realpathSync(process.execPath);
  if (
    physical !== process.execPath ||
    !fs.lstatSync(physical).isFile() ||
    fs.lstatSync(process.execPath).isSymbolicLink() ||
    process.versions.bun !== "1.4.5" ||
    version !== process.versions.bun
  )
    throw new Error("unverified TypeScript Bun runtime");
  return { kind: "bun", version, path: physical, sha256: fileSha256(physical) };
}
