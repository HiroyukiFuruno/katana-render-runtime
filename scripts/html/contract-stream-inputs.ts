import { expect, test } from "bun:test";
import { fixture, replaceSources } from "./contract-base-fixtures";
import {
  actualNativeUnitSources,
  nativeUnitCaller,
  nativeUnitWrapper,
} from "./contract-stream-fixtures";
import { executionGraph, sourceCode } from "./harness-contract-graph";

export function contractStreamInputs(): void {
  test.each([
    {
      name: "unknown caller",
      importer: "scripts/mermaid/unknown_test.ts",
      source: "actual",
      reader: "actual",
    },
    {
      name: "missing caller snapshot",
      importer: nativeUnitCaller,
      source: "missing",
      reader: "actual",
    },
    {
      name: "missing caller reader",
      importer: nativeUnitCaller,
      source: "actual",
      reader: "missing",
    },
    {
      name: "changed caller after analysis",
      importer: nativeUnitCaller,
      source: "actual",
      reader: "changed",
    },
    {
      name: "earlier unknown caller cannot use later canonical bytes",
      importer: nativeUnitCaller,
      source: "changed",
      reader: "actual",
    },
  ])("%j keeps the target unresolved", ({ importer, source, reader }) => {
    const actual = actualNativeUnitSources();
    const changed = actual.caller.replace("process.execPath", "unknownBinary");
    const references = sourceCode(actual.wrapper, {
      name: nativeUnitWrapper,
      importer,
      ...(source === "missing"
        ? {}
        : { importerSource: source === "actual" ? actual.caller : changed }),
      read: () =>
        reader === "missing" ? undefined : reader === "actual" ? actual.caller : changed,
    });
    expect(references).toContain("!unresolved-executable");
  });

  test("wrapper raw source cannot be replaced by a later reader value", () => {
    const actual = actualNativeUnitSources();
    const references = sourceCode(`${actual.wrapper}\n// changed raw source\n`, {
      name: nativeUnitWrapper,
      importer: nativeUnitCaller,
      importerSource: actual.caller,
      read: (name) => (name === nativeUnitCaller ? actual.caller : actual.wrapper),
    });
    expect(references).toContain("!unresolved-executable");
  });

  test("both lanes record the actual unit proof and caller bytes remain live", () => {
    const actual = actualNativeUnitSources();
    const snapshot = fixture();
    replaceSources(snapshot, {
      "scripts/html/main.ts": 'import "../mermaid/native-cli-process_test";',
      [nativeUnitCaller]: actual.caller,
      [nativeUnitWrapper]: actual.wrapper,
    });
    expect(snapshot.graph.errors).toEqual([]);
    expect(snapshot.graph.unitExecutableBindings?.map((binding) => binding.lane)).toEqual([
      "local",
      "ci",
    ]);
    expect(snapshot.graph.local.has(nativeUnitCaller)).toBe(true);
    expect(snapshot.graph.ci.has(nativeUnitWrapper)).toBe(true);
    const prior = snapshot.read;
    let reads = 0;
    const graph = executionGraph(
      snapshot.policy,
      (name) => {
        if (name !== nativeUnitCaller) return prior(name);
        reads += 1;
        return reads === 1
          ? actual.caller.replace("process.execPath", "unknownBinary")
          : actual.caller;
      },
      {},
      new Set(),
    );
    expect(graph.errors).toContain("unresolved/external code: !unresolved-executable");
    expect(graph.unitExecutableBindings?.map((binding) => binding.lane)).toEqual(["ci"]);
  });
}
