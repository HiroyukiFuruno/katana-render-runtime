import { expect, test } from "bun:test";
import path from "node:path";
import MagicString, { Bundle } from "magic-string";
import type { RuntimeUnusedContext } from "./runtime-unused-contexts";
import {
  BrowserUnusedOrigin,
  type BrowserUnusedProgram,
  unusedProgramAffixes,
} from "./runtime-unused-origin";
import {
  inspectSharedUnusedSemantics,
  semanticContextPin,
  sharedUnusedSemanticPoint,
} from "./runtime-unused-semantic-adapter";
import { root } from "./runtime-unused-semantic-adapter_test_common";
import { fixture } from "./runtime-unused-semantic-adapter_test_support";

test("current browser map mutation with recomputed manifest cannot reuse cached old points", () => {
  const item = fixture(),
    raw = item.context.origin.raw,
    bundle = new Bundle({ separator: "\n;\n" });
  const programs: BrowserUnusedProgram[] = [...raw].map(([sourcePath, source]) => ({
    sourcePath,
    sourceSha256: source.sha256,
    role: "provider",
    mode: "owned-reference",
    start: 0,
    end: source.code.length,
    removals: [],
    data: null,
  }));
  for (const [occurrence, program] of programs.entries()) {
    const source = raw.get(program.sourcePath);
    if (!source) throw new Error("missing browser regression source");
    const { prefix, suffix } = unusedProgramAffixes(program, "browser", occurrence);
    bundle.addSource({
      content: new MagicString(source.code).prepend(prefix).append(suffix),
      filename: program.sourcePath,
    });
  }
  const code = bundle.toString(),
    origin = new BrowserUnusedOrigin(
      code,
      bundle.generateMap({ hires: true, includeContent: true }).toString(),
      programs,
      raw,
    );
  const context: RuntimeUnusedContext = {
    name: "official-mermaid-browser",
    stages: ["assembled"],
    origin,
    codeBytesEqual: false,
  };
  const candidate = item.manifest.candidates[0];
  if (!candidate) throw new Error("missing browser candidate");
  const declarationAt = code.indexOf("candidate"),
    readAt = code.lastIndexOf("candidate");
  candidate.bindings = [
    {
      realm: "official-mermaid-browser",
      stage: "assembled",
      declaration: sharedUnusedSemanticPoint(
        context,
        "assembled",
        declarationAt,
        declarationAt + 9,
      ),
      reads: [sharedUnusedSemanticPoint(context, "assembled", readAt, readAt + 9)],
    },
  ];
  item.manifest.contexts = [semanticContextPin(context, "assembled")];
  expect(
    inspectSharedUnusedSemantics(
      root,
      path.join(item.directory, "browser-good"),
      [context],
      item.report,
      1,
      item.manifest,
    ).dispositions[0]?.provenLive,
  ).toBe(true);
  const before = item.manifest.contexts[0];
  Object.assign(origin, { map: "{}" });
  const after = semanticContextPin(context, "assembled");
  expect(after.originSha256).not.toBe(before?.originSha256);
  item.manifest.contexts = [after];
  expect(() =>
    inspectSharedUnusedSemantics(
      root,
      path.join(item.directory, "browser-corrupt"),
      [context],
      item.report,
      1,
      item.manifest,
    ),
  ).toThrow();
});
