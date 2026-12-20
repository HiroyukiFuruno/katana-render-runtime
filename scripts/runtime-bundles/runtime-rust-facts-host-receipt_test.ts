import { afterAll, expect, setDefaultTimeout, test } from "bun:test";
import fs from "node:fs";
import { type RustFactsHostReceipt, verifyRustFactsHost } from "./runtime-rust-facts-host";
import { cleanupHostFixtures, directory, fixture } from "./runtime-rust-facts-host-test-support";

// 実ツールとファイルの検証に、負荷が高い時は12秒以上かかった。
setDefaultTimeout(15_000);
afterAll(cleanupHostFixtures);

test.each([
  [
    "failed build",
    (value: RustFactsHostReceipt) => {
      value.build.exitCode = 1;
    },
  ],
  [
    "signalled build",
    (value: RustFactsHostReceipt) => {
      value.build.signal = "SIGKILL";
    },
  ],
  [
    "spawn error",
    (value: RustFactsHostReceipt) => {
      value.build.error = "spawn failed";
    },
  ],
  [
    "wrong command",
    (value: RustFactsHostReceipt) => {
      value.build.argv.push("--release");
    },
  ],
  [
    "wrong cwd",
    (value: RustFactsHostReceipt) => {
      value.build.cwd = directory;
    },
  ],
  [
    "wrong binary",
    (value: RustFactsHostReceipt) => {
      value.binary.path = value.build.stdout.path;
    },
  ],
  [
    "legacy receipt schema",
    (value: RustFactsHostReceipt) => {
      Reflect.set(value, "schema", "krr-rust-facts-host/v1");
    },
  ],
  [
    "wrong build output",
    (value: RustFactsHostReceipt) => {
      value.buildOutput.path = value.build.stdout.path;
    },
  ],
  [
    "artifact mode",
    (value: RustFactsHostReceipt) => {
      value.binary.mode ^= 0o111;
    },
  ],
  [
    "artifact hash",
    (value: RustFactsHostReceipt) => {
      value.binary.sha256 = "0".repeat(64);
    },
  ],
  [
    "tool SHA",
    (value: RustFactsHostReceipt) => {
      value.inputs.tools.cargo.executable.sha256 = "0".repeat(64);
    },
  ],
  [
    "environment SHA",
    (value: RustFactsHostReceipt) => {
      value.inputs.environmentSha256 = "0".repeat(64);
    },
  ],
  [
    "replayed input set",
    (value: RustFactsHostReceipt) => {
      value.inputs.files.pop();
    },
  ],
])("prepared host rejects %s", (_name, mutate) => {
  const f = fixture();
  mutate(f.value);
  fs.writeFileSync(f.receipt, JSON.stringify(f.value));
  expect(() => verifyRustFactsHost(f.root, f.receipt)).toThrow();
});
