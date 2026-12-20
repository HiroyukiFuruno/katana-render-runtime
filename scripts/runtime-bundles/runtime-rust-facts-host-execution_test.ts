import { afterAll, expect, setDefaultTimeout, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import {
  runRustFactsHost,
  runRustFactsHostPair,
  verifyRustFactsHost,
} from "./runtime-rust-facts-host";
import { hostEnvironmentDigest } from "./runtime-rust-facts-host-protocol";
import {
  cleanupHostFixtures,
  directory,
  fixture,
  publishFixtureExecutable,
} from "./runtime-rust-facts-host-test-support";

// 実ツールとファイルの検証に、負荷が高い時は12秒以上かかった。
setDefaultTimeout(15_000);
afterAll(cleanupHostFixtures);

test("host command runs the verified immutable copy after the target output changes", () => {
  const f = fixture();
  const executable = "#!/bin/sh\nprintf 'immutable host ran\\n'\n";
  const { target, binary } = publishFixtureExecutable(f, executable);
  fs.writeFileSync(target, "later Cargo output replaced the mutable target\n");

  const result = runRustFactsHost(f.root, "mathjax", f.root, f.receipt);
  expect(result.proof.exitCode).toBe(0);
  expect(result.stdout).toEqual(Buffer.from("immutable host ran\n"));
  expect(result.proof.argv[0]).toBe(binary.path);
  expect(fs.readFileSync(binary.path, "utf8")).toBe(executable);
});

test("Mach-O facts mode passes a canonical manifest file to the verified host", () => {
  const f = fixture();
  const executable = '#!/bin/sh\nprintf "%s\\n" "$@"\n';
  const { binary } = publishFixtureExecutable(f, executable);
  const manifest = path.join(f.root, "macho-input.json");
  fs.writeFileSync(manifest, '{"schema":"krr-macho-noso-input/v1","files":[]}\n');

  const result = runRustFactsHost(f.root, "macho-noso", manifest, f.receipt);
  expect(result.proof.argv).toEqual([binary.path, "--macho-noso", manifest]);
  expect(result.stdout.toString("utf8")).toContain("--macho-noso\n");
  expect(result.proof.exitCode).toBe(0);
});

test("paired host command runs native-width then classic with separate physical proofs", () => {
  const f = fixture();
  const executable = `#!/bin/sh
if [ "$1" = "--native-width-hash" ]; then printf '{"mode":"native-width"}\\n'; else printf '{"mode":"classic"}\\n'; fi
`;
  const { binary } = publishFixtureExecutable(f, executable);

  const result = runRustFactsHostPair(f.root, f.root, f.receipt);
  expect(JSON.parse(result.nativeWidth.stdout.toString("utf8"))).toEqual({
    mode: "native-width",
  });
  expect(JSON.parse(result.classic.stdout.toString("utf8"))).toEqual({ mode: "classic" });
  expect(result.nativeWidth.proof.argv).toEqual([binary.path, "--native-width-hash", f.root]);
  expect(result.classic.proof.argv).toEqual([binary.path, "--mermaid-classic-scripts", f.root]);
  expect(result.nativeWidth.proof.stdout.path).not.toBe(result.classic.proof.stdout.path);
  expect(result.nativeWidth.proof.stderr.path).not.toBe(result.classic.proof.stderr.path);
  expect(result.nativeWidth.proof.exitCode).toBe(0);
  expect(result.classic.proof.exitCode).toBe(0);
});

test("paired host command preserves a failed child's exit, stderr, and error JSON", () => {
  const f = fixture();
  const executable = `#!/bin/sh
if [ "$1" = "--native-width-hash" ]; then printf '{"error":"native-width rejected"}\\n'; printf 'native-width stderr\\n' >&2; exit 7; fi
printf '{"mode":"classic"}\\n'
`;

  publishFixtureExecutable(f, executable);
  const result = runRustFactsHostPair(f.root, f.root, f.receipt);
  expect(result.nativeWidth.proof.exitCode).toBe(7);
  expect(result.nativeWidth.stdout.toString("utf8")).toContain("native-width rejected");
  expect(result.nativeWidth.stderr.toString("utf8")).toContain("native-width stderr");
  expect(result.classic.proof.exitCode).toBe(0);
});

test.each(["empty", "invalid JSON"])(
  "pair CLI preserves stderr and child exit without a wrapper for %s native stdout",
  (outputKind) => {
    const f = fixture();
    const nativeOutput = outputKind === "empty" ? "" : "invalid-json";
    const executable = `#!/bin/sh
if [ "$1" = "--native-width-hash" ]; then printf '${nativeOutput}'; printf 'native-width stderr\\n' >&2; exit 7; fi
printf '{"mode":"classic"}\\n'
`;
    publishFixtureExecutable(f, executable);
    const child = Bun.spawnSync(
      [
        process.execPath,
        "scripts/runtime-bundles/runtime-rust-facts-host.ts",
        "run",
        f.root,
        "native-width-classic",
        f.root,
        f.receipt,
      ],
      { cwd: path.resolve(import.meta.dir, "../.."), stdout: "pipe", stderr: "pipe" },
    );
    expect(child.exitCode).toBe(7);
    expect(Buffer.from(child.stdout)).toEqual(Buffer.alloc(0));
    expect(Buffer.from(child.stderr).toString("utf8")).toContain("native-width stderr");
    if (outputKind === "invalid JSON")
      expect(Buffer.from(child.stderr).toString("utf8")).toContain("invalid-json");
  },
);

test("paired host command rejects a stale receipt before either child starts", () => {
  const f = fixture();
  const attemptsBefore = fs
    .readdirSync(path.dirname(f.receipt))
    .filter((name) => name.startsWith("attempt-")).length;
  fs.appendFileSync(path.join(f.root, "Cargo.lock"), "\nstale");
  expect(() => runRustFactsHostPair(f.root, f.root, f.receipt)).toThrow("stale");
  expect(
    fs.readdirSync(path.dirname(f.receipt)).filter((name) => name.startsWith("attempt-")),
  ).toHaveLength(attemptsBefore);
});

test("target environment preserves canonical default and rejects a different target", () => {
  const previous = process.env.CARGO_TARGET_DIR;
  try {
    delete process.env.CARGO_TARGET_DIR;
    const implicit = hostEnvironmentDigest(directory);
    process.env.CARGO_TARGET_DIR = path.join(directory, "target");
    expect(hostEnvironmentDigest(directory)).toBe(implicit);
    process.env.CARGO_TARGET_DIR = path.join(directory, "other-target");
    expect(() => hostEnvironmentDigest(directory)).toThrow("target override");
  } finally {
    if (previous === undefined) delete process.env.CARGO_TARGET_DIR;
    else process.env.CARGO_TARGET_DIR = previous;
  }
});

test("a successful summary cannot replace a failed physical process observation", () => {
  const f = fixture();
  const failed = { ...f.value.build, exitCode: 1 };
  const file = path.basename(failed.stdout.path, ".stdout");
  fs.writeFileSync(
    path.join(path.dirname(failed.stdout.path), `${file}.process.json`),
    JSON.stringify(failed),
  );
  expect(() => verifyRustFactsHost(f.root, f.receipt)).toThrow("process observation differs");
});
