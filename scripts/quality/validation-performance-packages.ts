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

function rendererLocks(root: string, mutation: string) {
  const harness = `${performanceRoot}/Cargo.lock`;
  const owner = `[[package]]
name = "katana-render-html"
version = "0.4.26"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "${"c".repeat(64)}"
dependencies = ["image", "url"]
`;
  const text = (name: string) => fs.readFileSync(path.join(root, name), "utf8");
  const selected = text(harness).replace(
    'dependencies = ["image", "url"]',
    'dependencies = ["katana-render-html"]',
  );
  let candidate = owner;
  if (mutation === "missing capture") candidate = owner.replace('["image", "url"]', '["image"]');
  if (mutation === "different bytes") candidate = owner.replace("c".repeat(64), "d".repeat(64));
  if (mutation === "local path") candidate = owner.replace(/^source = .*\n/m, "");
  if (mutation === "ambiguous") candidate = owner.repeat(2);
  write(root, harness, `${selected}${candidate}`);
  write(root, "Cargo.lock", `${text("Cargo.lock")}${owner}`);
}

function upgradeUrl(root: string, name: string) {
  const previous = fs.readFileSync(path.join(root, name), "utf8");
  const updated = previous
    .replace('name = "url"\nversion = "2.5.8"', 'name = "url"\nversion = "2.5.9"')
    .replace(
      "ff67a8a4397373c3ef660812acab3268222035010ab8680ec4215f38ba3d0eed",
      "f00cd2407bb42c0ef17be88d4cf020f5cceffd121665bac9b8b9493a369b3b1a",
    );
  expect(updated).not.toBe(previous);
  write(root, name, updated);
}

export function validationPerformancePackages(): void {
  test("split HTML verifies the resolved URL version and checksum on both sides", () => {
    const root = performanceHarnessFixture();
    rendererLocks(root, "");
    upgradeUrl(root, "Cargo.lock");
    expect(codes(root)).toContain(
      `performance-harness-lock-unverified:${performanceRoot}/Cargo.lock`,
    );
    upgradeUrl(root, `${performanceRoot}/Cargo.lock`);
    expect(inspectStandalonePerformanceRoute(root).issues).toEqual([]);
  });
  test("split HTML lock preserves the authenticated image and URL dependencies", () => {
    const root = performanceHarnessFixture();
    rendererLocks(root, "");
    expect(inspectStandalonePerformanceRoute(root).issues).toEqual([]);
  });
  test.each(["missing capture", "different bytes", "local path", "ambiguous"])(
    "split HTML lock rejects %s",
    (mutation) => {
      const root = performanceHarnessFixture();
      rendererLocks(root, mutation);
      expect(inspectStandalonePerformanceRoute(root).issues.map((issue) => issue.code)).toContain(
        "performance-harness-lock-unverified",
      );
    },
  );
  test("standalone performance retains the verified URL version of its immutable reference", () => {
    const root = performanceHarnessFixture();
    upgradeUrl(root, "Cargo.lock");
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
