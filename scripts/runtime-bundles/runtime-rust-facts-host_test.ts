import { afterAll, expect, setDefaultTimeout, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import {
  defaultRustFactsHostReceipt,
  rustFactsHostFingerprint,
  verifyRustFactsHost,
} from "./runtime-rust-facts-host";
import { hostFixtureInputs } from "./runtime-rust-facts-host-test-fixture";
import { cleanupHostFixtures, directory, fixture } from "./runtime-rust-facts-host-test-support";

export { fixture } from "./runtime-rust-facts-host-test-support";

// 実ツールとファイルの検証に、負荷が高い時は12秒以上かかった。
setDefaultTimeout(15_000);
afterAll(cleanupHostFixtures);

test("fixture permits an explicitly unavailable optional rtk", () => {
  const inputs = hostFixtureInputs(directory, { ...process.env, RTK: "" });
  expect(inputs.tools.rtk).toBeNull();
});

test("physical unit receipt validation does not claim an actual host build or execution", () => {
  const f = fixture();
  expect(verifyRustFactsHost(f.root, f.receipt)).toEqual(f.value);
  expect(defaultRustFactsHostReceipt(f.root)).toBe(f.receipt);
  expect(f.value.inputs.files.some((file) => file.path.endsWith("dependency/src/lib.rs"))).toBe(
    true,
  );
});

test("host fingerprint is stable and binds verified inputs and binary bytes", () => {
  const f = fixture();
  const first = rustFactsHostFingerprint(f.root, f.receipt);
  expect(first).toMatch(/^[a-f0-9]{64}$/);
  expect(rustFactsHostFingerprint(f.root, f.receipt)).toBe(first);
  const changed = structuredClone(f.value);
  changed.inputs.environmentSha256 = "0".repeat(64);
  fs.writeFileSync(f.receipt, JSON.stringify(changed));
  expect(() => rustFactsHostFingerprint(f.root, f.receipt)).toThrow();
});

test("host fingerprint CLI emits the stable schema", () => {
  const f = fixture();
  const child = Bun.spawnSync(
    [
      process.execPath,
      "scripts/runtime-bundles/runtime-rust-facts-host.ts",
      "fingerprint",
      f.root,
      f.receipt,
    ],
    {
      cwd: path.resolve(import.meta.dir, "../.."),
      stdout: "pipe",
      stderr: "pipe",
    },
  );
  expect(child.exitCode).toBe(0);
  expect(JSON.parse(Buffer.from(child.stdout).toString("utf8"))).toMatchObject({
    schema: "krr-rust-facts-host-fingerprint-v1",
    fingerprint: expect.stringMatching(/^[a-f0-9]{64}$/),
  });
});
