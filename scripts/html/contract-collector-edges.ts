import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import {
  nativeRouteProcess,
  nativeRouteProducer,
  observerRouteSource,
  processRouteFixture,
} from "./contract-route-fixtures";
import { checkHarnessContract } from "./harness-contract";
import { sourceCode } from "./harness-contract-graph";

export function contractCollectorEdges(): void {
  test.each([
    [
      "guard absent",
      "requireApprovedBrowserObservationRoute(request.observerPython);",
      "unguarded(request.observerPython);",
    ],
    [
      "tool identity absent",
      "physicalFileIdentity(observerPython);",
      "unverified(observerPython);",
    ],
    [
      "collector identity absent",
      "physicalFileIdentity(collectorPath());",
      "unverified(collectorPath());",
    ],
    ["collector replaced", "browser-process-observe.py", "different-collector.py"],
    [
      "identity in false branch",
      "physicalFileIdentity(observerPython);",
      "if (false) physicalFileIdentity(observerPython);",
    ],
    [
      "identity in unrelated callback",
      "physicalFileIdentity(observerPython);",
      "callback(() => physicalFileIdentity(observerPython));",
    ],
    [
      "guard returns before identity",
      "physicalFileIdentity(observerPython);",
      "return; physicalFileIdentity(observerPython);",
    ],
    [
      "spread collector is not script argv",
      '[collectorPath(), "1", "2"]',
      '[...collectorPath(), "1", "2"]',
    ],
    [
      "spread interpreter is not a fixed tool",
      "spawnSync(request.observerPython",
      "spawnSync(...request.observerPython",
    ],
    [
      "shadowed path",
      "export function collectorPath()",
      "export function collectorPath(path: Unknown)",
    ],
    [
      "shadowed identity",
      "function requireApprovedBrowserObservationRoute(observerPython: string)",
      "function requireApprovedBrowserObservationRoute(observerPython: string, physicalFileIdentity: Unknown)",
    ],
    ["unknown executable", "spawnSync(request.observerPython", "spawnSync(unknownBinary"],
    ["unknown interpreter argv", '[collectorPath(), "1", "2"]', "unknownArguments"],
    [
      "mutated request",
      "const result = spawnSync",
      "request.observerPython = replacement; const result = spawnSync",
    ],
  ])("rejects Python collector route %s", (_label, before, after) => {
    const snapshot = processRouteFixture();
    replaceSources(snapshot, {
      "scripts/mermaid/raster-browser-observation.ts": observerRouteSource.replace(before, after),
    });
    expect(checkHarnessContract(snapshot)).toContain(
      "unresolved/external code: !unresolved-executable",
    );
  });

  test("retains Python static and local/CI contract failures", () => {
    const snapshot = processRouteFixture();
    replaceSources(snapshot, {
      Justfile: (snapshot.read("Justfile") ?? "").replace("mypy --strict scripts", "mypy scripts"),
    });
    expect(checkHarnessContract(snapshot)).toContain(
      "Python Ruff + strict type check registration unavailable: scripts/mermaid/browser-process-observe.py",
    );
    snapshot.graph.local.delete("scripts/mermaid/browser-process-observe.py");
    snapshot.graph.ci.delete("scripts/mermaid/browser-process-observe.py");
    snapshot.codeFiles.push("scripts/mermaid/browser-process-observe.py");
    expect(checkHarnessContract(snapshot)).toContain(
      "local registration missing: scripts/mermaid/browser-process-observe.py",
    );
    expect(checkHarnessContract(snapshot)).toContain(
      "CI registration missing: scripts/mermaid/browser-process-observe.py",
    );
  });

  test("does not grant a domain route to identical code at an arbitrary module path", () => {
    expect(
      sourceCode(nativeRouteProcess, {
        name: "scripts/html/native-cli-process.ts",
        read: () => nativeRouteProducer,
      }),
    ).toContain("!unresolved-executable");
    expect(
      sourceCode(observerRouteSource, {
        name: "scripts/html/raster-browser-observation.ts",
        read: () => observerRouteSource,
      }),
    ).toContain("!unresolved-executable");
  });

  test("rejects an unverified caller even after a verified producer imported the wrapper", () => {
    const snapshot = processRouteFixture();
    replaceSources(snapshot, {
      "scripts/html/main.ts": 'import "../mermaid/native-render-provenance"; import "./rogue";',
      "scripts/html/rogue.ts":
        'import { spawnNativeCli } from "../mermaid/native-cli-process"; spawnNativeCli(binary, args, stdout, stderr);',
    });
    snapshot.tracked.add("scripts/html/rogue.ts");
    expect(checkHarnessContract(snapshot)).toContain(
      "unresolved/external code: !unresolved-executable",
    );
  });
}
