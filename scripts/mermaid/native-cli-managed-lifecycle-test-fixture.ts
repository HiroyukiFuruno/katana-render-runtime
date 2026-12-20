import fs from "node:fs";
import { digestStringRecord, type FileRecord } from "./native-build-receipt";
import { managedOwnedSchema } from "./native-cli-managed-build-schema";
import type { ReaderSource } from "./native-cli-managed-source-test-fixture";

export function readerCommandRecorder(
  { root, save, json, token }: ReaderSource,
  tool: (name: string) => FileRecord,
  environment: Record<string, string>,
) {
  const owned = (
    role: "build" | "metadata" | "preflight" | "tool-query",
    name: string,
    argv: string[],
    pid: number,
    label: string,
    bytes: string,
    env: { [key: string]: string } = environment,
    time?: { startedNs: string; endedNs: string },
  ) => {
    const preflightFolder =
      name === "capacity-preflight-refresh" ? "capacity-preflight-refresh" : "capacity-preflight";
    const folder =
      role === "preflight"
        ? `tmp/${token}/${preflightFolder}/preflight-unit`
        : `tmp/${token}/lifecycle/${name}`;
    const stdout = save(`${folder}/stdout.raw`, bytes),
      stderr = save(`${folder}/stderr.raw`, "");
    const startedNs = time?.startedNs ?? (role === "build" ? "30" : "10");
    const endedNs = time?.endedNs ?? (role === "build" ? "50" : "20");
    const observation = managedOwnedSchema.parse({
      argv,
      stdout,
      stderr,
      label,
      cwd: root,
      attemptToken: token,
      environment: env,
      environmentSha256: digestStringRecord(env),
      pid,
      actualExit: 0,
      startedNs,
      endedNs,
      reaped: true,
      errors: [],
    });
    const lifecycle = json(`${folder}/lifecycle.json`, {
      schema: "krr-performance-command-lifecycle-v1",
      argv,
      role,
      cwd: root,
      identity: {
        pid,
        parentPid: 99,
        sessionId: pid,
        processGroupId: pid,
        spawnObservedMonotonic: 1,
        observationLimit: "trusted dedicated session/group; non-atomic PID observations",
      },
      runLimitSeconds: { build: 1800, metadata: 120, preflight: 120, "tool-query": 30 }[role],
      cleanupLimitSeconds: 10,
      elapsedSeconds: 0.1,
      groupClosed: true,
      rawFdsClosed: true,
      descendantClosureProved: false,
      nativeRawFdClosure: {
        schema: "krr-native-raw-fd-closure-v1",
        toolBefore: tool("lsof"),
        toolAfter: tool("lsof"),
        argv: [tool("lsof").path, "-nP", "-FpgfatiD", "--", stdout.path, stderr.path],
        cwd: root,
        attemptToken: token,
        environment: env,
        environmentSha256: digestStringRecord(env),
        identity: {
          pid: pid + 10000,
          parentPid: 99,
          sessionId: pid + 10000,
          processGroupId: pid + 10000,
        },
        actualExit: 1,
        startedNs: String(BigInt(startedNs) + 1n),
        endedNs: String(BigInt(startedNs) + 2n),
        reaped: true,
        groupClosed: true,
        rawFdsClosed: true,
        runLimitSeconds: 1,
        cleanupLimitSeconds: 10,
        stdout: save(`${folder}/native-fd-stdout.raw`, ""),
        stderr: save(`${folder}/native-fd-stderr.raw`, ""),
        rawIdentities: [stdout, stderr].map((pin) => {
          const stat = fs.statSync(pin.path);
          return { device: stat.dev, inode: stat.ino };
        }),
        holders: [],
        descendantClosureProved: false,
      },
      exitCode: 0,
      failure: null,
      cleanupFailure: null,
      exitedLeaderSignalObservations: [],
      raw: [stdout, stderr].map(({ path, sha256 }) => ({ path, sha256 })),
    });
    return { observation, lifecycle };
  };
  return owned;
}
