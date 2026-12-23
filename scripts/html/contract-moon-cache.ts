import { expect, test } from "bun:test";
import { createHash } from "node:crypto";
import path from "node:path";
import { contractNativeReceipt } from "./contract-native-receipt";
import { terminalValidationCases } from "./contract-terminal-cases";
import { terminalRequest, withTerminalFixture } from "./contract-terminal-fixture";
import {
  validateRuntimeBundleCacheArray,
  validateRuntimeBundleCacheBlob,
} from "./harness-contract-cli";

export function contractMoonCache(): void {
  contractNativeReceipt();

  test("Moon cache manifest binds the observed string version", () => {
    const fingerprint = {
      schema: "krr-runtime-bundle-tool-fingerprint-v1",
      platform: "darwin",
      arch: "arm64",
      tools: {
        bun: { version: "1.4.5", executableSha256: "1".repeat(64) },
        just: { version: "1.46.0", executableSha256: "2".repeat(64) },
        node: { version: "v24.0.0", executableSha256: "3".repeat(64) },
        bash: { version: "5.2", executableSha256: "4".repeat(64) },
        moon: {
          version: "2.6.8",
          executableSha256: "5".repeat(64),
          wrapperSha256: "6".repeat(64),
          utilsSha256: "7".repeat(64),
          packageSha256: "8".repeat(64),
        },
      },
      environment: [],
    };
    const manifest = (version: unknown) => [
      {
        args: ["runtime-bundle-check"],
        command: "just",
        deps: {},
        env: {},
        inputEnv: {},
        inputs: {},
        outputs: [],
        projectDeps: [],
        target: "krr:runtime-bundle-check",
        toolchains: ["system"],
        version,
      },
      {
        checks: {
          "bun scripts/runtime-bundles/runtime-bundle-tool-fingerprint.ts": {
            stdout: JSON.stringify(fingerprint),
          },
        },
      },
    ];
    expect(() => validateRuntimeBundleCacheArray(manifest("3"))).not.toThrow();
    expect(() => validateRuntimeBundleCacheArray(manifest(3))).toThrow(
      "Moon hash manifest task binding changed",
    );
    expect(() => validateRuntimeBundleCacheArray(manifest("3").slice(0, 1))).toThrow(
      "unknown Moon hash manifest shape",
    );
    const extraFingerprint = manifest("3");
    const checkEntry = extraFingerprint[1] as { checks: Record<string, unknown> } | undefined;
    if (!checkEntry) throw new Error("check fingerprint missing");
    checkEntry.checks["another-script"] = { stdout: "{}" };
    expect(() => validateRuntimeBundleCacheArray(extraFingerprint)).toThrow(
      "Moon task check fingerprint binding changed",
    );
    const extraOutput = manifest("3");
    const outputEntry = extraOutput[1] as
      | { checks: Record<string, Record<string, unknown>> }
      | undefined;
    if (!outputEntry) throw new Error("check fingerprint missing");
    const fingerprintOutput =
      outputEntry.checks["bun scripts/runtime-bundles/runtime-bundle-tool-fingerprint.ts"];
    if (!fingerprintOutput) throw new Error("fingerprint output missing");
    fingerprintOutput.stderr = "unexpected";
    expect(() => validateRuntimeBundleCacheArray(extraOutput)).toThrow(
      "Moon task check fingerprint output changed",
    );
    const invalidFingerprint = manifest("3");
    const invalidEntry = invalidFingerprint[1] as
      | { checks: Record<string, { stdout: string }> }
      | undefined;
    if (!invalidEntry) throw new Error("check fingerprint missing");
    invalidEntry.checks["bun scripts/runtime-bundles/runtime-bundle-tool-fingerprint.ts"] = {
      stdout: "{}",
    };
    expect(() => validateRuntimeBundleCacheArray(invalidFingerprint)).toThrow();
    const blob = Buffer.from(JSON.stringify(manifest("3")));
    const taskHash = createHash("sha256").update(blob).digest("hex");
    expect(() => validateRuntimeBundleCacheBlob(blob, taskHash)).not.toThrow();
    expect(() =>
      validateRuntimeBundleCacheBlob(Buffer.concat([blob, Buffer.from(" ")]), taskHash),
    ).toThrow("Moon hash manifest content hash differs from task hash");
  });

  test.each(terminalValidationCases)("private Moon CLI validates %s", (_name, mutate, succeeds) => {
    withTerminalFixture((fixture) => {
      mutate(fixture);
      const request = terminalRequest(fixture);
      const child = Bun.spawnSync(
        ["bun", path.join(import.meta.dir, "harness-contract-cli.ts"), "--verify-moon-run"],
        { cwd: fixture.root, stdin: Buffer.from(JSON.stringify(request)), timeout: 4000 },
      );
      expect(child.exitCode).toBe(succeeds ? 0 : 1);
      if (succeeds) {
        const proof: unknown = JSON.parse(child.stdout.toString());
        expect(proof).toEqual({
          schema: 1,
          status: "verified",
          reportSha256: request.reportSha256,
          inputSha256: request.inputSha256Before,
          head: request.headBefore,
          startedNs: request.startedNs,
          finishedNs: request.finishedNs,
          reportMtimeNs: request.reportMtimeNs,
        });
      } else {
        expect(child.stdout.toString()).toBe("");
        expect(child.stderr.toString()).toMatch(/Error/);
      }
    });
  });
}
