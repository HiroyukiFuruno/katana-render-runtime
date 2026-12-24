import { expect, test } from "bun:test";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { terminalRequest, withTerminalFixture } from "./contract-terminal-fixture";
import { terminalAction } from "./contract-terminal-types";
import { REVIEWED_MOON_VERSION } from "./graph-moon-roots";
import {
  moonRunContract,
  runtimeBundleCacheActionAuthorized,
  verifyMoonRun,
} from "./harness-contract-cli";

export function contractMoonCli(): void {
  test("runtime bundle cache leaf is authorized in the coverage closure but synthetic proof is rejected", () => {
    withTerminalFixture((fixture) => {
      expect(runtimeBundleCacheActionAuthorized(fixture.contract, "krr:runtime-bundle-check")).toBe(
        true,
      );
      const action = terminalAction(fixture, "krr:runtime-bundle-check");
      action.status = "cached";
      action.operations = [
        { status: "passed", meta: { type: "hash-generation", hash: "1".repeat(64) } },
        { status: "cached", meta: { type: "task-execution" } },
      ];
      const request = terminalRequest(fixture);
      expect(() => verifyMoonRun(fixture.root, request)).toThrow(
        "cached Moon report is not the current on-disk run report",
      );
    });
  });

  const manifestCli = `"@moonrepo/cli": "${REVIEWED_MOON_VERSION}"`;
  test.each([
    ["workspace version", ".moon/workspace.yml", `=${REVIEWED_MOON_VERSION}`, "=2.6.4"],
    ["manifest version", "package.json", manifestCli, '"@moonrepo/cli": "2.6.4"'],
    ["lock workspace version", "bun.lock", manifestCli, '"@moonrepo/cli": "2.6.4"'],
    [
      "lock executable version",
      "bun.lock",
      `@moonrepo/cli@${REVIEWED_MOON_VERSION}`,
      "@moonrepo/cli@2.6.4",
    ],
    [
      "lock platform version",
      "bun.lock",
      `@moonrepo/core-macos-arm64@${REVIEWED_MOON_VERSION}`,
      "@moonrepo/core-macos-arm64@2.6.4",
    ],
  ] as const)("Moon run contract rejects mismatched %s", (_label, name, original, replacement) => {
    withTerminalFixture((fixture) => {
      const file = path.join(fixture.root, name);
      const source = fs.readFileSync(file, "utf8");
      const changed = source.replace(original, replacement);
      expect(changed).not.toBe(source);
      fs.writeFileSync(file, changed);
      expect(() => moonRunContract(fixture.root)).toThrow();
    });
  });

  test.each([
    [
      "additional exclusion",
      (source: string) =>
        source.replace('    - "!/.moon/cache/**"', '    - "!/.moon/cache/**"\n    - "!/target/**"'),
    ],
    [
      "broader cache exclusion",
      (source: string) => source.replace("!/.moon/cache/**", "!/.moon/**"),
    ],
    [
      "additional hasher setting",
      (source: string) =>
        source.replace(
          "hasher:\n  ignorePatterns:",
          "hasher:\n  cacheDirectory: .moon/cache\n  ignorePatterns:",
        ),
    ],
  ] as const)("Moon run contract rejects %s", (_mutation, mutate) => {
    withTerminalFixture((fixture) => {
      const workspacePath = path.join(fixture.root, ".moon/workspace.yml");
      const source = fs.readFileSync(workspacePath, "utf8");
      const changed = mutate(source);
      expect(changed).not.toBe(source);
      fs.writeFileSync(workspacePath, changed);
      expect(() => moonRunContract(fixture.root)).toThrow();
    });
  });

  test("private Moon CLI defaults omitted request entry to coverage", () => {
    withTerminalFixture((fixture) => {
      const workspacePath = path.join(fixture.root, ".moon/workspace.yml");
      const workspaceSha = createHash("sha256")
        .update(fs.readFileSync(workspacePath))
        .digest("hex");
      expect(fixture.contract.inputSha256[".moon/workspace.yml"]).toBe(workspaceSha);
      delete fixture.request.entry;
      expect(verifyMoonRun(fixture.root, terminalRequest(fixture)).status).toBe("verified");
    });
  });

  test("private Moon CLI rejects unknown arguments and a repository subdirectory", () => {
    withTerminalFixture((fixture) => {
      const request = terminalRequest(fixture);
      expect(() => verifyMoonRun(fixture.root, request)).not.toThrow();
      const unknown = Bun.spawnSync(
        [
          "bun",
          path.join(import.meta.dir, "harness-contract-cli.ts"),
          "--verify-moon-run",
          "--report-path",
          "private.html",
        ],
        { cwd: fixture.root, stdin: Buffer.from(JSON.stringify(request)), timeout: 4000 },
      );
      expect(unknown.exitCode).toBe(1);
      expect(unknown.stdout.toString()).toBe("");
      const subdirectory = Bun.spawnSync(
        ["bun", path.join(import.meta.dir, "harness-contract-cli.ts"), "--verify-moon-run"],
        {
          cwd: path.join(fixture.root, "scripts"),
          stdin: Buffer.from(JSON.stringify(request)),
          timeout: 4000,
        },
      );
      expect(subdirectory.exitCode).toBe(1);
      expect(subdirectory.stdout.toString()).toBe("");
      expect(subdirectory.stderr.toString()).toContain("physical Git repository root");
    });
  });
}
