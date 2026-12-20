import { afterAll, expect, setDefaultTimeout, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import {
  prepareRustFactsHost,
  runRustFactsHost,
  rustFactsHostReceiptSchema,
  verifyRustFactsHost,
} from "./runtime-rust-facts-host";
import {
  currentRustFactsHostInputs,
  hostFileRecord,
  parseRustFactsHostMetadata,
} from "./runtime-rust-facts-host-inputs";
import { cleanupHostFixtures, fixture } from "./runtime-rust-facts-host-test-support";

// 実ツールとファイルの検証に、負荷が高い時は12秒以上かかった。
setDefaultTimeout(15_000);
afterAll(cleanupHostFixtures);

test.each(["metadata", "binary"])("prepared host rejects changed physical %s", (kind) => {
  const f = fixture();
  fs.appendFileSync(
    kind === "binary" ? f.value.binary.path : f.value.metadataBefore.stdout.path,
    "changed",
  );
  expect(() => verifyRustFactsHost(f.root, f.receipt)).toThrow("physical proof changed");
});

test("prepared host rejects a changed executable mode on the immutable copy", () => {
  const f = fixture();
  fs.chmodSync(f.value.binary.path, f.value.binary.mode ^ 0o111);
  expect(() => verifyRustFactsHost(f.root, f.receipt)).toThrow("mode changed");
});

test("receipt cannot rebind a changed copy mode while retaining producer mode", () => {
  if (process.platform === "win32") return;
  const f = fixture();
  const changedMode = f.value.binary.mode ^ 0o100;
  fs.chmodSync(f.value.binary.path, changedMode);
  f.value.binary.mode = changedMode;
  fs.writeFileSync(f.receipt, JSON.stringify(f.value));
  expect(() => verifyRustFactsHost(f.root, f.receipt)).toThrow("root/binary differs");
});

test("run-only rejects missing receipt and cannot fall back to compilation", () => {
  const f = fixture();
  const missing = `${f.receipt}.missing`;
  const attemptsBefore = fs
    .readdirSync(path.dirname(f.receipt))
    .filter((name) => name.startsWith("attempt-")).length;
  expect(() => runRustFactsHost(f.root, "classic", f.root, missing)).toThrow();
  expect(
    fs.readdirSync(path.dirname(f.receipt)).filter((name) => name.startsWith("attempt-")),
  ).toHaveLength(attemptsBefore);
});

test("preparation rejects a changed build recipe before any process starts", () => {
  const f = fixture();
  fs.appendFileSync(path.join(f.root, "Justfile"), "\n    cargo build\n");
  expect(() => prepareRustFactsHost(f.root, f.receipt)).toThrow("recipe changed");
});

test("strict receipt and physical readers reject unknown fields, symlinks, and invalid metadata", () => {
  const f = fixture();
  expect(() => rustFactsHostReceiptSchema.parse({ ...f.value, accepted: true })).toThrow();
  const link = path.join(f.root, "linked.rs");
  fs.symlinkSync(f.value.binary.path, link);
  expect(() => hostFileRecord(link)).toThrow("canonical regular file");
  expect(() => parseRustFactsHostMetadata(Buffer.from([0xff]))).toThrow();
  expect(() => parseRustFactsHostMetadata(Buffer.from("{}"))).toThrow();
  expect(() =>
    currentRustFactsHostInputs(
      f.root,
      { ...f.metadata, resolve: { nodes: [] } },
      f.value.inputs.tools,
    ),
  ).toThrow("incomplete");
});
