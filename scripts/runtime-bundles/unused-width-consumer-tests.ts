import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import {
  inspectNativeWidthResultLiteral,
  nativeWidthUnusedContext,
  verifyUnusedSources,
} from "./runtime-unused-contexts";
import { MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS } from "./unused-mathjax-fixture";
import { diagnosticAt } from "./unused-source-fixture";
import {
  nativeHelper,
  nativeRawIdentityRoute,
  nativeRoute,
  nativeScripts,
  nativeTrace,
  nativeWidthFixture,
  nativeWidthSources,
} from "./unused-width-fixture";
import { nativeDiagramRouteMutations, nativeRouteMutations } from "./unused-width-route-mutations";

export function unusedWidthConsumerTests(): void {
  test.each([...nativeDiagramRouteMutations])(
    "native width rejects changed diagram route: %s",
    (_kind, mutate) => {
      const { nativeRoot } = nativeWidthSources();
      const target = path.join(
        nativeRoot,
        "crates/katana-render-runtime/src/markdown/diagram_js_runtime.rs",
      );
      const before = fs.readFileSync(target);
      try {
        const original = before.toString();
        const changed = mutate(original);
        expect(changed).not.toBe(original);
        fs.writeFileSync(target, changed);
        expect(() => nativeWidthUnusedContext(nativeRoot, new Map())).toThrow(
          "changed native width consumer",
        );
      } finally {
        fs.writeFileSync(target, before);
      }
    },
    MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS,
  );

  test.each(nativeRoute.filter((name) => name !== nativeScripts))(
    "native width rejects changed consumer/trace %s",
    (name) => {
      const { nativeRoot, nativeRaw } = nativeWidthSources();
      const target = path.join(nativeRoot, name);
      const before = fs.readFileSync(target);
      try {
        const original = before.toString();
        const changed =
          nativeRouteMutations.get(name)?.(original) ?? `${original}\n// changed consumer\n`;
        fs.writeFileSync(target, changed);
        if (nativeRawIdentityRoute.has(name))
          expect(() => nativeWidthUnusedContext(nativeRoot, new Map(nativeRaw))).toThrow(
            "changed native width input",
          );
        else
          expect(() => nativeWidthUnusedContext(nativeRoot, new Map())).toThrow(
            "changed native width consumer",
          );
      } finally {
        fs.writeFileSync(target, before);
      }
    },
    MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS,
  );

  test.each(["unknown producer", "missing", "duplicate", "different callee", "comment", "escape"])(
    "native width result rejects %s",
    (kind) => {
      const { nativeRaw } = nativeWidthSources();
      const raw = nativeRaw.get(nativeHelper);
      if (!raw) throw new Error("missing Rust helper");
      let code = raw.code;
      if (kind === "missing") code = code.replace("fn result_script()", "fn other_script()");
      if (kind === "duplicate") code += code;
      if (kind === "different callee")
        code = code.replace("probes: nativeWidthProbeResult()", "probes: otherResult()");
      if (kind === "comment")
        code = code.replace(
          "probes: nativeWidthProbeResult()",
          "probes: /* nativeWidthProbeResult() */ null",
        );
      if (kind === "escape")
        code = code.replace("JSON.stringify({ calls:", "JSON.stringify({\\n calls:");
      expect(() =>
        inspectNativeWidthResultLiteral(
          kind === "unknown producer" ? "other.rs" : nativeHelper,
          code,
        ),
      ).toThrow();
    },
  );

  test("native width input drift and generated labels remain unmapped", () => {
    const { nativeRoot, nativeRaw, nativeOrigin } = nativeWidthFixture();
    const trace = nativeRaw.get(nativeTrace);
    if (!trace) throw new Error("missing trace");
    const target = path.join(nativeRoot, nativeTrace);
    try {
      fs.appendFileSync(target, "\n// drift");
      expect(() => verifyUnusedSources(nativeRoot, nativeRaw)).toThrow();
    } finally {
      fs.writeFileSync(target, trace.code);
    }
    expect(() =>
      nativeOrigin.resolve(diagnosticAt(nativeOrigin.assembled, 0, 4), "assembled"),
    ).toThrow();
  });
}
