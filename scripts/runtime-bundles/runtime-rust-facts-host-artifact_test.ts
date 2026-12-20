import { afterAll, expect, setDefaultTimeout, spyOn, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { verifyRustFactsHost } from "./runtime-rust-facts-host";
import {
  hostBuildOutputRecord,
  publishRustFactsHostBinary,
  rustFactsHostArtifactName,
} from "./runtime-rust-facts-host-protocol";
import { cleanupHostFixtures, fixture } from "./runtime-rust-facts-host-test-support";

// 実ツールとファイルの検証に、負荷が高い時は12秒以上かかった。
setDefaultTimeout(15_000);
afterAll(cleanupHostFixtures);

test("content-addressed host artifact name preserves the Windows executable suffix", () => {
  expect(rustFactsHostArtifactName("a".repeat(64), "win32")).toBe(
    `mathjax_consumer_facts-${"a".repeat(64)}.exe`,
  );
  expect(rustFactsHostArtifactName("a".repeat(64), "darwin").endsWith(".exe")).toBe(false);
});

test("receipt rejects a symlink at its content-addressed artifact path", () => {
  const f = fixture();
  const moved = `${f.value.binary.path}.saved`;
  fs.renameSync(f.value.binary.path, moved);
  fs.symlinkSync(moved, f.value.binary.path);
  expect(() => verifyRustFactsHost(f.root, f.receipt)).toThrow();
});

test("artifact capture rejects a changed target output after its identity was recorded", () => {
  const f = fixture();
  const artifactDirectory = path.dirname(f.value.binary.path);
  const entriesBefore = fs.readdirSync(artifactDirectory);
  fs.appendFileSync(f.value.buildOutput.path, "changed after build output snapshot");
  expect(() =>
    publishRustFactsHostBinary(f.root, f.receipt, f.value.attempt, f.value.buildOutput),
  ).toThrow("changed during capture");
  expect(fs.readdirSync(artifactDirectory)).toEqual(entriesBefore);
});

test("artifact publication never overwrites an existing content-addressed copy", () => {
  const f = fixture();
  const before = fs.readFileSync(f.value.binary.path);
  const entriesBefore = fs.readdirSync(path.dirname(f.value.binary.path));
  expect(() =>
    publishRustFactsHostBinary(f.root, f.receipt, f.value.attempt, f.value.buildOutput),
  ).toThrow("artifact already exists");
  expect(fs.readFileSync(f.value.binary.path)).toEqual(before);
  expect(fs.readdirSync(path.dirname(f.value.binary.path))).toEqual(entriesBefore);
});

test("exclusive copy preserves a late-created content-addressed destination", () => {
  const f = fixture();
  const target = f.value.buildOutput.path;
  fs.appendFileSync(target, "distinct artifact digest");
  const buildOutput = hostBuildOutputRecord(target);
  const expected = path.join(
    path.dirname(f.receipt),
    `attempt-${f.value.attempt}`,
    `mathjax_consumer_facts-${buildOutput.sha256}${process.platform === "win32" ? ".exe" : ""}`,
  );
  const sentinel = Buffer.from("preexisting destination");
  const originalCopy = fs.copyFileSync;
  const copySpy = spyOn(fs, "copyFileSync").mockImplementation((source, destination, flags) => {
    fs.writeFileSync(destination, sentinel, { flag: "wx" });
    return originalCopy(source, destination, flags);
  });
  try {
    expect(() =>
      publishRustFactsHostBinary(f.root, f.receipt, f.value.attempt, buildOutput),
    ).toThrow();
    expect(expected).toBeTruthy();
  } finally {
    copySpy.mockRestore();
  }
  expect(fs.readFileSync(expected)).toEqual(sentinel);
});
