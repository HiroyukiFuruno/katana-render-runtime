import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { bytesSha256, type MoonRunContract, record, sha256 } from "./moon-run-schema";

const fingerprintIdentity = z.strictObject({
  version: z.string().min(1),
  executableSha256: sha256,
});
const runtimeBundleToolFingerprint = z.strictObject({
  schema: z.literal("krr-runtime-bundle-tool-fingerprint-v1"),
  platform: z.string().min(1),
  arch: z.string().min(1),
  tools: z.strictObject({
    bun: fingerprintIdentity,
    just: fingerprintIdentity,
    node: fingerprintIdentity,
    bash: fingerprintIdentity,
    moon: z.strictObject({
      version: z.string().min(1),
      executableSha256: sha256,
      wrapperSha256: sha256,
      utilsSha256: sha256,
      packageSha256: sha256,
    }),
  }),
  environment: z.array(z.strictObject({ name: z.string().min(1), valueSha256: sha256 })),
});
const runtimeBundleFingerprintScript =
  "bun scripts/runtime-bundles/runtime-bundle-tool-fingerprint.ts";

export function runtimeBundleCacheActionAuthorized(
  contract: MoonRunContract,
  target: string,
): boolean {
  const task = contract.tasks["runtime-bundle-check"];
  return (
    target === "krr:runtime-bundle-check" &&
    task?.leaf === "runtime-bundle-check" &&
    task.deps.length === 0 &&
    task.options.cache === true
  );
}

export function validateRuntimeBundleCacheManifest(root: string, taskHash: string): void {
  const relative = `.moon/cache/blobs/${taskHash.slice(0, 2)}/${taskHash.slice(2)}`;
  const file = path.resolve(root, relative);
  if (!file.startsWith(`${root}${path.sep}`) || !fs.existsSync(file))
    throw new Error("Moon cache hash manifest is unavailable");
  const physical = fs.realpathSync(file);
  if (!physical.startsWith(`${root}${path.sep}`) || !fs.lstatSync(file).isFile())
    throw new Error("Moon cache hash manifest is not a repository file");
  const manifest = validateRuntimeBundleCacheBlob(fs.readFileSync(file), taskHash);
  validateRuntimeBundleCacheInputs(root, record(manifest.inputs));
}

export function validateRuntimeBundleCacheBlob(
  bytes: Uint8Array,
  taskHash: string,
): Record<string, unknown> {
  if (bytesSha256(bytes) !== sha256.parse(taskHash))
    throw new Error("Moon hash manifest content hash differs from task hash");
  const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  return validateRuntimeBundleCacheArray(JSON.parse(text));
}

export function validateRuntimeBundleCacheArray(raw: unknown): Record<string, unknown> {
  if (!Array.isArray(raw) || raw.length !== 2) throw new Error("unknown Moon hash manifest shape");
  const manifest = record(raw[0]);
  validateRuntimeBundleCacheManifestBinding(manifest);
  validateRuntimeBundleCheckFingerprint(raw[1]);
  return manifest;
}

function validateRuntimeBundleCheckFingerprint(raw: unknown): void {
  const binding = record(raw);
  if (Object.keys(binding).join("\0") !== "checks")
    throw new Error("unknown Moon task check fingerprint fields");
  const checks = record(binding.checks);
  if (Object.keys(checks).join("\0") !== runtimeBundleFingerprintScript)
    throw new Error("Moon task check fingerprint binding changed");
  const output = record(checks[runtimeBundleFingerprintScript]);
  if (Object.keys(output).join("\0") !== "stdout" || typeof output.stdout !== "string")
    throw new Error("Moon task check fingerprint output changed");
  runtimeBundleToolFingerprint.parse(JSON.parse(output.stdout));
}

function validateRuntimeBundleCacheManifestBinding(manifest: Record<string, unknown>): void {
  const expectedKeys = [
    "args",
    "command",
    "deps",
    "env",
    "inputEnv",
    "inputs",
    "outputs",
    "projectDeps",
    "target",
    "toolchains",
    "version",
  ];
  if (Object.keys(manifest).sort().join("\0") !== expectedKeys.sort().join("\0"))
    throw new Error("unknown Moon hash manifest fields");
  if (
    manifest.command !== "just" ||
    JSON.stringify(manifest.args) !== JSON.stringify(["runtime-bundle-check"]) ||
    JSON.stringify(manifest.deps) !== "{}" ||
    JSON.stringify(manifest.env) !== "{}" ||
    JSON.stringify(manifest.inputEnv) !== "{}" ||
    JSON.stringify(manifest.outputs) !== "[]" ||
    JSON.stringify(manifest.projectDeps) !== "[]" ||
    manifest.target !== "krr:runtime-bundle-check" ||
    JSON.stringify(manifest.toolchains) !== JSON.stringify(["system"]) ||
    manifest.version !== "3"
  )
    throw new Error("Moon hash manifest task binding changed");
}

function validateRuntimeBundleCacheInputs(root: string, inputs: Record<string, unknown>): void {
  const requiredInputs = [
    ".moon/workspace.yml",
    "moon.yml",
    "package.json",
    "bun.lock",
    "Justfile",
    "scripts/runtime-bundles/runtime-bundle-tool-fingerprint.ts",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/generated/mermaid-runtime.min.js",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/generated/drawio-runtime.min.js",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/generated/zenuml-runtime.min.js",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/generated/mathjax-runtime.min.js",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/generated/runtime-bundles.sha256",
    "crates/katana-render-runtime/src/renderer/backends/html_runtime/parser_body_onload.ts",
    "crates/katana-render-runtime/src/renderer/backends/html_runtime/parser_body_onload.js",
  ];
  if (requiredInputs.some((name) => !(name in inputs)))
    throw new Error("Moon cache hash manifest omits a required runtime bundle input");
  for (const [name, value] of Object.entries(inputs))
    validateRuntimeBundleCacheInput(root, name, value);
}

function validateRuntimeBundleCacheInput(root: string, name: string, value: unknown): void {
  if (
    name.startsWith("tmp/") ||
    name.startsWith(".moon/cache/") ||
    typeof value !== "string" ||
    !/^[0-9a-f]{64}$/.test(value)
  )
    throw new Error(`invalid or excluded Moon cache input: ${name}`);
  const current = path.resolve(root, name);
  if (
    !current.startsWith(`${root}${path.sep}`) ||
    path.relative(root, current).replaceAll(path.sep, "/") !== name ||
    !fs.existsSync(current)
  )
    throw new Error(`Moon cache input is missing: ${name}`);
  const real = fs.realpathSync(current);
  if (!real.startsWith(`${root}${path.sep}`) || !fs.lstatSync(current).isFile())
    throw new Error(`Moon cache input is not a repository file: ${name}`);
  if (bytesSha256(fs.readFileSync(current)) !== value)
    throw new Error(`Moon cache input changed: ${name}`);
}
