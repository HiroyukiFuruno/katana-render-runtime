import { expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { inspectStandalonePerformanceRoute } from "./owned-validation-contract";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import {
  performanceHarnessFixture,
  performanceManifest,
  performanceRoot,
} from "./validation-performance-recipe";

export function validationPerformancePackages(): void {
  test("standalone performance retains the verified URL version of its immutable reference", () => {
    const root = performanceHarnessFixture();
    const lock = fs.readFileSync(path.join(root, "Cargo.lock"), "utf8");
    const updated = lock
      .replace('name = "url"\nversion = "2.5.8"', 'name = "url"\nversion = "2.5.9"')
      .replace(
        "ff67a8a4397373c3ef660812acab3268222035010ab8680ec4215f38ba3d0eed",
        "f00cd2407bb42c0ef17be88d4cf020f5cceffd121665bac9b8b9493a369b3b1a",
      );
    write(root, "Cargo.lock", updated);
    expect(inspectStandalonePerformanceRoute(root).issues).toEqual([]);
  });

  test.each([
    [
      "image root lock version",
      'name = "image"\nversion = "0.25.10"',
      'name = "image"\nversion = "0.25.11"',
    ],
    ["url root lock version", 'name = "url"\nversion = "2.5.8"', 'name = "url"\nversion = "2.5.9"'],
    [
      "image root lock checksum",
      'name = "image"\nversion = "0.25.10"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\nchecksum = "85ab80394333c02fe689eaf900ab500fbd0c2213da414687ebf995a65d5a6104"',
      `name = "image"\nversion = "0.25.10"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\nchecksum = "${"a".repeat(64)}"`,
    ],
  ] as const)(
    "standalone performance capture dependency rejects %s drift",
    (_name, before, after) => {
      const root = performanceHarnessFixture();
      const source = fs.readFileSync(path.join(root, "Cargo.lock"), "utf8");
      expect(source).toContain(before);
      const changed = source.replace(before, after);
      write(root, "Cargo.lock", changed);
      expect(codes(root)).toContain(
        `performance-harness-lock-unverified:${performanceRoot}/Cargo.lock`,
      );
    },
  );

  test.each(["Cargo.toml", "Cargo.lock", "src/main.rs"])(
    "standalone performance input %s cannot become untracked",
    (name) => {
      const root = performanceHarnessFixture();
      execFileSync("git", ["rm", "--cached", "--", `${performanceRoot}/${name}`], { cwd: root });
      expect(codes(root)).toContain(`untracked-authority:${performanceRoot}/${name}`);
    },
  );

  test("standalone performance lock association rejects a different candidate version", () => {
    const root = performanceHarnessFixture();
    const name = `${performanceRoot}/Cargo.lock`;
    write(
      root,
      name,
      fs
        .readFileSync(path.join(root, name), "utf8")
        .replace('version = "0.1.0"\n', 'version = "0.2.0"\n'),
    );
    expect(codes(root)).toContain(`performance-harness-lock-unverified:${name}`);
  });

  test("standalone performance scope rejects nested workspace and unowned root Rust", () => {
    const root = performanceHarnessFixture();
    write(root, `${performanceRoot}/nested/Cargo.toml`, "[workspace]\n");
    write(root, "scripts/other/src/main.rs", "fn main() {}\n");
    track(root);
    const issues = codes(root);
    expect(issues).toContain(`performance-harness-nested-workspace-unknown:${performanceManifest}`);
    expect(issues).toContain("rust-workspace-scope-missing:scripts/other/src/main.rs");
  });
}
