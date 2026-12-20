import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import {
  performanceHarnessFixture,
  performanceManifest,
  performanceRoot,
} from "./validation-performance-recipe";

export const inheritedCandidateFixtureVersion = "9.8.7";

export const inheritedCandidateVersionLine = `version = "${inheritedCandidateFixtureVersion}"`;

export function inheritedPerformanceCandidateFixture(): string {
  const root = performanceHarnessFixture();
  const actual = path.resolve(import.meta.dir, "../..");
  const manifest = fs.readFileSync(
    path.join(actual, "crates/katana-render-runtime/Cargo.toml"),
    "utf8",
  );
  write(root, "crates/katana-render-runtime/Cargo.toml", manifest);
  write(
    root,
    "Cargo.toml",
    `[workspace]
members = ["crates/demo", "crates/katana-render-runtime"]
[workspace.package]
${inheritedCandidateVersionLine}
`,
  );
  const name = `${performanceRoot}/Cargo.lock`;
  const lock = fs
    .readFileSync(path.join(root, name), "utf8")
    .replace(
      '"katana-render-runtime 0.1.0"',
      `"katana-render-runtime ${inheritedCandidateFixtureVersion}"`,
    )
    .replace(
      'name = "katana-render-runtime"\nversion = "0.1.0"',
      `name = "katana-render-runtime"\n${inheritedCandidateVersionLine}`,
    );
  write(root, name, lock);
  return root;
}
export function validationPerformanceWorkspace(): void {
  test("standalone performance candidate inherits the root workspace package version", () => {
    const root = inheritedPerformanceCandidateFixture();
    const candidate = z
      .object({ package: z.object({ version: z.object({ workspace: z.literal(true) }) }) })
      .parse(
        Bun.TOML.parse(
          fs.readFileSync(path.join(root, "crates/katana-render-runtime/Cargo.toml"), "utf8"),
        ),
      );
    expect(candidate.package.version).toEqual({ workspace: true });
    const report = inspectOwnedValidationContract(root);
    expect(report.issues).toEqual([]);
    expect(report.standalonePerformanceHarness?.verification).toBe("not-executed");
  });

  test.each([
    [
      "false inheritance",
      "crates/katana-render-runtime/Cargo.toml",
      "version.workspace = true",
      "version.workspace = false",
    ],
    [
      "unknown inheritance",
      "crates/katana-render-runtime/Cargo.toml",
      "version.workspace = true",
      "version.workspace = true\nversion.unknown = true",
    ],
    [
      "outside workspace",
      "crates/katana-render-runtime/Cargo.toml",
      "version.workspace = true",
      'version.workspace = true\nworkspace = "../../../outside"',
    ],
    [
      "missing inherited version",
      "Cargo.toml",
      `[workspace.package]\n${inheritedCandidateVersionLine}`,
      "",
    ],
    ["fake inherited version", "Cargo.toml", inheritedCandidateVersionLine, 'version = "fake"'],
    ["nonstring inherited version", "Cargo.toml", inheritedCandidateVersionLine, "version = 424"],
    ["missing member", "Cargo.toml", ', "crates/katana-render-runtime"', ""],
  ])("standalone inherited candidate rejects %s", (_kind, name, before, after) => {
    const root = inheritedPerformanceCandidateFixture();
    const original = fs.readFileSync(path.join(root, name), "utf8");
    expect(original).toContain(before);
    write(root, name, original.replace(before, after));
    expect(codes(root)).toContain(`performance-harness-manifest-unverified:${performanceManifest}`);
  });

  test.each(["excluded member", "candidate workspace", "intermediate workspace", "lock mismatch"])(
    "standalone inherited candidate rejects %s authority drift",
    (kind) => {
      const root = inheritedPerformanceCandidateFixture();
      if (kind === "excluded member")
        write(
          root,
          "Cargo.toml",
          `[workspace]\nmembers = ["crates/demo", "crates/katana-render-runtime"]\nexclude = ["crates/katana-render-runtime"]\n[workspace.package]\n${inheritedCandidateVersionLine}\n`,
        );
      else if (kind === "candidate workspace")
        write(
          root,
          "crates/katana-render-runtime/Cargo.toml",
          '[package]\nname = "katana-render-runtime"\nversion.workspace = true\n[workspace]\n',
        );
      else if (kind === "intermediate workspace") write(root, "crates/Cargo.toml", "[workspace]\n");
      else
        write(
          root,
          "Cargo.toml",
          '[workspace]\nmembers = ["crates/demo", "crates/katana-render-runtime"]\n[workspace.package]\nversion = "9.8.8"\n',
        );
      track(root);
      expect(codes(root)).toContain(
        `performance-harness-${kind === "lock mismatch" ? "lock" : "manifest"}-unverified:${kind === "lock mismatch" ? `${performanceRoot}/Cargo.lock` : performanceManifest}`,
      );
    },
  );
}
