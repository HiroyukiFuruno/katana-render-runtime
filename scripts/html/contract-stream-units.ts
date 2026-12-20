import { expect, test } from "bun:test";
import {
  actualNativeUnitSources,
  nativeUnitCaller,
  nativeUnitWrapper,
} from "./contract-stream-fixtures";
import { sourceCode, type UnitExecutableBinding } from "./harness-contract-graph";

export function contractStreamUnits(): void {
  test("binds the actual finite unit program without claiming a KRR artifact", () => {
    const actual = actualNativeUnitSources();
    const bindings: UnitExecutableBinding[] = [];
    const references = sourceCode(actual.wrapper, {
      name: nativeUnitWrapper,
      importer: nativeUnitCaller,
      importerSource: actual.caller,
      read: (name) => (name === nativeUnitCaller ? actual.caller : undefined),
      onUnitBinding: (binding) => bindings.push(binding),
    });
    expect(references).not.toContain("!unresolved-executable");
    expect(bindings).toHaveLength(1);
    expect(bindings[0]?.proofKind).toBe("reviewed-canonical-unit-source");
    expect(bindings[0]?.artifactVerified).toBe(false);
    expect(bindings[0]?.caller).toBe(nativeUnitCaller);
    expect(bindings[0]?.wrapper).toBe(nativeUnitWrapper);
    expect(bindings[0]?.executions.slice(0, 2)).toEqual([
      { kind: "unit-self-runtime-version", executable: "process.execPath", argv: ["--version"] },
      {
        kind: "unit-known-absent-temp-path",
        executable: "streamFixture().missingBinary",
        argv: [[], ["--version"]],
      },
    ]);
    expect(bindings[0]?.executions[2]).toEqual({
      kind: "unit-self-runtime-temp-environment",
      executable: "process.execPath",
      argv: ["-e", "childProgram"],
      temporaryDirectory: "tempRoots.entries().tempRoot",
    });
    expect(bindings[0]?.executions).toHaveLength(3);
  });

  test("rechecks reader bytes when the same wrapper source is analyzed again", () => {
    const actual = actualNativeUnitSources();
    let callerBytes = actual.caller;
    let readerCalls = 0;
    const references = () =>
      sourceCode(actual.wrapper, {
        name: nativeUnitWrapper,
        importer: nativeUnitCaller,
        importerSource: actual.caller,
        read: (name) => {
          if (name !== nativeUnitCaller) return undefined;
          readerCalls += 1;
          return callerBytes;
        },
      });

    expect(references()).not.toContain("!unresolved-executable");
    const priorReaderCalls = readerCalls;
    callerBytes = actual.caller.replace("process.execPath", "unknownBinary");
    expect(callerBytes).not.toBe(actual.caller);
    expect(references()).toContain("!unresolved-executable");
    expect(readerCalls).toBeGreaterThan(priorReaderCalls);
  });

  test.each([
    ["caller unknown target", "caller", "process.execPath", "unknownBinary"],
    ["caller eval argv", "caller", '"--version"', '"-e"'],
    ["caller preload argv", "caller", '"--version"', '"--require"'],
    [
      "caller executable fixture write",
      "caller",
      "  return {\n",
      '  fs.writeFileSync(path.join(root, "missing-binary"), "executable fixture");\n  return {\n',
    ],
    [
      "caller namespace alias",
      "caller",
      'import { spawnNativeCli } from "./native-cli-process";',
      'import { spawnNativeCli } from "./native-cli-process"; const launch = spawnNativeCli;',
    ],
    [
      "caller extra process call",
      "caller",
      "const root = fs.mkdtempSync",
      'spawnNativeCli(process.execPath, [process.execPath, "-e", "hidden"], "out", "err");\n  const root = fs.mkdtempSync',
    ],
    [
      "caller changed temp expression",
      "caller",
      "        tempRoot,",
      "        process.env.TMPDIR,",
    ],
    [
      "caller general Node eval",
      "caller",
      'const os = require("node:os");',
      'const os = require("node:child_process");',
    ],
    [
      "wrapper changed temp override",
      "wrapper",
      "environment.TMPDIR = temporaryDirectory",
      "environment.PATH = temporaryDirectory",
    ],
    [
      "wrapper changed no-temp behavior",
      "wrapper",
      "temporaryDirectory === undefined ? undefined",
      "temporaryDirectory === undefined ? {}",
    ],
    ["wrapper changed argv", "wrapper", "argv.slice(1)", '["-e", "hidden"]'],
    ["wrapper changed target", "wrapper", "spawn(binary,", "spawn(unknownBinary,"],
    [
      "wrapper extra call",
      "wrapper",
      "const child = spawn(",
      'spawn("node", ["-e", "hidden"]); const child = spawn(',
    ],
  ] as const)(
    "%s rejects instead of recalculating a candidate baseline",
    (_name, target, original, replacement) => {
      const actual = actualNativeUnitSources();
      expect(actual[target]).toContain(original);
      const changed = { ...actual, [target]: actual[target].replace(original, replacement) };
      const bindings: UnitExecutableBinding[] = [];
      const references = sourceCode(changed.wrapper, {
        name: nativeUnitWrapper,
        importer: nativeUnitCaller,
        importerSource: changed.caller,
        read: (name) => (name === nativeUnitCaller ? changed.caller : undefined),
        onUnitBinding: (binding) => bindings.push(binding),
      });
      expect(references).toContain("!unresolved-executable");
      expect(bindings).toEqual([]);
    },
  );
}
