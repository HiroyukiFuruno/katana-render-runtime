import { afterAll, expect, setDefaultTimeout, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { verifyRustFactsHost } from "./runtime-rust-facts-host";
import { cleanupHostFixtures, fixture, write } from "./runtime-rust-facts-host-test-support";

// 実ツールとファイルの検証に、負荷が高い時は12秒以上かかった。
setDefaultTimeout(15_000);
afterAll(cleanupHostFixtures);

test.each([
  ["owned source changed", "crates/kdr-linter/src/bin/mathjax_consumer_facts.rs"],
  ["transitive source changed", "dependency/src/lib.rs"],
  ["capacity guard changed", "scripts/build/cargo_capacity_guard.py"],
  ["guard imported source changed", "scripts/release/toml_loader.py"],
  ["lock changed", "Cargo.lock"],
  ["validator changed", "scripts/runtime-bundles/runtime-rust-facts-host-inputs.ts"],
  ["mathjax-source-files.ts changed", "scripts/runtime-bundles/mathjax-source-files.ts"],
  ["mathjax-owned-diagnostics.ts changed", "scripts/runtime-bundles/mathjax-owned-diagnostics.ts"],
  ["pre-split-mathjax-facts.ts changed", "scripts/runtime-bundles/pre-split-mathjax-facts.ts"],
  ["pre-split-facts.ts changed", "scripts/runtime-bundles/pre-split-facts.ts"],
  ["pre-split-rust.ts changed", "scripts/runtime-bundles/pre-split-rust.ts"],
  [
    "runtime-rust-facts-host-metadata.ts changed",
    "scripts/runtime-bundles/runtime-rust-facts-host-metadata.ts",
  ],
  ["pre_split_fixture.rs changed", "crates/kdr-linter/tests/support/pre_split_fixture.rs"],
])("prepared host rejects %s", (_name, source) => {
  const f = fixture();
  fs.appendFileSync(path.join(f.root, source), "\nchanged");
  expect(() => verifyRustFactsHost(f.root, f.receipt)).toThrow("stale");
});

test.each(["dependency/src/added.rs", "crates/kdr-linter/src/added.rs", ".cargo/config.toml"])(
  "prepared host rejects a new input %s",
  (source) => {
    const f = fixture();
    write(f.root, source, "new input");
    expect(() => verifyRustFactsHost(f.root, f.receipt)).toThrow("stale");
  },
);
