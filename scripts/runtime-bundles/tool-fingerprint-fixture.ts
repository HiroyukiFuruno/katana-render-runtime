import path from "node:path";

export const repositoryRoot = path.resolve(import.meta.dir, "../..");
export const secretName = "KRR_TOOL_FINGERPRINT_TEST_SECRET";
export const secretValue = "test-only-secret-value-must-not-appear";
export const hash = /^[a-f0-9]{64}$/;
export const allowedEnvironmentNames = [
  "BUN_CONFIG_NO_CLEAR_TERMINAL",
  "LANG",
  "LC_ALL",
  "LC_CTYPE",
  "NODE_ENV",
  "PATH",
  "SOURCE_DATE_EPOCH",
  "TZ",
  "npm_config_user_agent",
].sort();
type CliResult = { exitCode: number; stdout: string; stderr: string };
export type FingerprintRuns = {
  baseline: CliResult;
  repeated: CliResult;
  changedTimezone: CliResult;
  changedSecret: CliResult;
  missingTools: CliResult;
  unsupportedOverride: CliResult;
  baseEnvironment: NodeJS.ProcessEnv;
};

export function fingerprintCli(env: NodeJS.ProcessEnv): {
  exitCode: number;
  stdout: string;
  stderr: string;
} {
  const fingerprintScript = path.join(import.meta.dir, "runtime-bundle-tool-fingerprint.ts");
  const result = Bun.spawnSync([process.execPath, fingerprintScript], {
    cwd: repositoryRoot,
    env,
    stdin: "ignore",
    stdout: "pipe",
    stderr: "pipe",
  });
  if (result.exitCode === null)
    throw new Error("runtime bundle tool fingerprint command terminated without an exit code");
  return {
    exitCode: result.exitCode,
    stdout: new TextDecoder().decode(result.stdout),
    stderr: new TextDecoder().decode(result.stderr),
  };
}
