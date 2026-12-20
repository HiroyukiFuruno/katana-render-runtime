import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { sha256 } from "./mermaid-pair-manifest";
import { digestStringRecord } from "./native-build-receipt";
import { readerCommandRecorder } from "./native-cli-managed-lifecycle-test-fixture";
import { prepareReaderSource } from "./native-cli-managed-source-test-fixture";
import { prepareReaderTools, toolPin } from "./native-cli-managed-tools-test-fixture";

function inventory(source: string, name: string): string[] {
  const block = source.match(new RegExp(`const ${name} = \\[([\\s\\S]*?)\\];`));
  if (block?.[1] === undefined) throw new Error("Managed reader fixture inventory is absent");
  return [...block[1].matchAll(/"([^"\n]+)"/g)].map((match) => match[1] ?? "");
}

export function createManagedReaderInputs(withJustDispatcher = false) {
  // 全reader入口の単体data graph。Cargo/native/コピーしたTSを実行しない。
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "managed-reader-unit-")));
  try {
    return prepareReaderSnapshot(root, withJustDispatcher);
  } catch (error) {
    fs.rmSync(root, { recursive: true, force: true });
    throw error;
  }
}

function prepareReaderSnapshot(root: string, withJustDispatcher: boolean) {
  const inputs = prepareReaderSource(root);
  const { save, json, source, control } = inputs;
  const { tools, tool, toolLaunchers, python, launcherDirectory } = prepareReaderTools(
    inputs,
    withJustDispatcher,
  );
  const literalSource = fs.readFileSync(
    path.join(process.cwd(), "scripts/mermaid/native-cli-managed-inputs.ts"),
    "utf8",
  );
  const protectedPin = save("tmp/protected", "unit protected bytes"),
    protectedStat = fs.statSync(protectedPin.path);
  const refs = [
    { ...protectedPin, dev: protectedStat.dev, ino: protectedStat.ino, mode: protectedStat.mode },
  ];
  const registry = json("tmp/approved-registry.json", {
    schema: "krr-protected-refs-successor-v1",
    physicalRefCount: refs.length,
    refs,
  });
  const policy = {
    metric: "unique-inode-allocated-bytes",
    metric_version: 1,
    baseline_bytes: 8053063680,
    factor: 2,
    threshold_bytes: 16106127360,
    target: path.join(root, "target"),
  };
  const state = json("tmp/.cargo-capacity-guard-v2.json", policy),
    protectedEnv = JSON.stringify(refs.map((pin) => pin.path));
  const capacity = {
    state,
    protectedRegistry: registry,
    refs,
    capacityPolicy: policy,
    environmentValue: protectedEnv,
    environmentSha256: sha256(Buffer.from(protectedEnv)),
  };
  const environment = {
    PATH: launcherDirectory + path.delimiter + process.env.PATH,
    HOME: path.join(root, "tmp/home"),
    PWD: root,
    _: python,
    SHLVL: "0",
    RUSTFLAGS: "-D warnings",
    RUSTUP_TOOLCHAIN: "1.99.1",
    CARGO: `${path.join(launcherDirectory, "rtk")} proxy cargo`,
    CARGO_BUILD_JOBS: "2",
    TEST_THREADS: "2",
    CARGO_CAPACITY_PROTECTED_REFS: protectedEnv,
    ...Object.fromEntries(inventory(literalSource, "emptySelectors").map((name) => [name, ""])),
  };
  const bases: string[] = [];
  for (let base = root; ; base = path.dirname(base)) {
    bases.push(base);
    if (base === path.dirname(base)) break;
  }
  const chains = bases.flatMap((base) => [
    path.join(base, "rust-toolchain"),
    path.join(base, "rust-toolchain.toml"),
  ]);
  const absentConfigs = [
    ...new Set([
      ...bases.flatMap((base) => [
        path.join(base, ".cargo/config"),
        path.join(base, ".cargo/config.toml"),
      ]),
      path.join(environment.HOME, ".cargo/config"),
      path.join(environment.HOME, ".cargo/config.toml"),
    ]),
  ];
  const snapshot = {
    source: source.files,
    tools,
    toolLaunchers,
    control,
    environment,
    environmentSha256: digestStringRecord(environment),
    capacityAdmission: capacity,
    toolchainFiles: chains.filter((file) => fs.existsSync(file)).map(toolPin),
    toolchainAbsent: chains.filter((file) => !fs.existsSync(file)),
  };
  return {
    ...inputs,
    tool,
    registry,
    policy,
    capacity,
    environment,
    absentConfigs,
    snapshot,
    owned: readerCommandRecorder(inputs, tool, environment),
  };
}

export function duplicateManagedFixtureJson(bytes: string, key: string, escaped = false): string {
  const value = JSON.parse(bytes) as { [key: string]: unknown };
  const spelling = escaped
    ? `"\\u${key.charCodeAt(0).toString(16).padStart(4, "0")}${key.slice(1)}"`
    : JSON.stringify(key);
  return `{${spelling}:${JSON.stringify(value[key])},${bytes.slice(1)}`;
}
