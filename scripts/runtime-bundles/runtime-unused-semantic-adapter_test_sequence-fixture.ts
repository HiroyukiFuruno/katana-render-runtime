import fs from "node:fs";
import path from "node:path";
import { parseSync } from "@swc/core";
import { sequenceVmUnusedContext } from "./runtime-unused-contexts";
import { astSpan, browserAstNodes, sequenceVmPaths } from "./runtime-unused-origin";
import {
  inspectSharedUnusedSemantics,
  type SharedUnusedSemanticManifest,
  semanticContextPin,
  sharedUnusedSemanticPoint,
} from "./runtime-unused-semantic-adapter";
import { root, suiteDirectory } from "./runtime-unused-semantic-adapter_test_common";
import { position } from "./runtime-unused-semantic-adapter_test_support";

export function sequenceVmFixture(rewrite: (code: string) => string = (code) => code) {
  const directory = fs.mkdtempSync(path.join(suiteDirectory, "sequence-vm-")),
    selectedRoot = path.join(directory, "root");
  for (const sourcePath of sequenceVmPaths) {
    const target = path.join(selectedRoot, sourcePath);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    const code = fs.readFileSync(path.join(root, sourcePath), "utf8");
    fs.writeFileSync(target, sourcePath === sequenceVmPaths[1] ? rewrite(code) : code);
  }
  fs.symlinkSync(path.join(root, "node_modules"), path.join(selectedRoot, "node_modules"));
  const context = () => sequenceVmUnusedContext(selectedRoot);
  const prepare = () => {
    const selected = context(),
      code = selected.origin.assembled;
    const module = parseSync(code, { syntax: "ecmascript" });
    const ranges = browserAstNodes(module)
      .filter(
        ({ node }) =>
          node.type === "Identifier" && node.value === "katanaNormalizeSequenceActivationSvg",
      )
      .map(({ node }) => {
        const span = astSpan.parse(node.span),
          bytes = Buffer.from(code);
        return {
          start: new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(0, span.start - 1))
            .length,
          end: new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(0, span.end - 1))
            .length,
        };
      });
    if (ranges.length !== 2 || !ranges[0] || !ranges[1])
      throw new Error("missing sequence VM declaration/read");
    const declaration = sharedUnusedSemanticPoint(
        selected,
        "assembled",
        ranges[0].start,
        ranges[0].end,
      ),
      read = sharedUnusedSemanticPoint(selected, "assembled", ranges[1].start, ranges[1].end);
    const source = selected.origin.raw.get(sequenceVmPaths[0]);
    if (!source) throw new Error("missing sequence VM raw source");
    const report = {
      summary: { errors: 0, warnings: 1, diagnosticsNotPrinted: 0 },
      diagnostics: [
        {
          severity: "warning",
          category: "lint/correctness/noUnusedVariables",
          message: "unused",
          location: {
            path: sequenceVmPaths[0],
            start: position(source.code, declaration.start),
            end: position(source.code, declaration.end),
          },
        },
      ],
    };
    const manifest: SharedUnusedSemanticManifest = {
      typescriptVersion: "7.1.2",
      api: "typescript/sync",
      sources: [...selected.origin.raw].map(([sourcePath, raw]) => ({
        sourcePath,
        sourceSha256: raw.sha256,
      })),
      contexts: [semanticContextPin(selected, "assembled")],
      candidates: [
        {
          diagnosticIndex: 0,
          symbol: "katanaNormalizeSequenceActivationSvg",
          raw: {
            sourcePath: declaration.sourcePath,
            sourceSha256: declaration.sourceSha256,
            start: declaration.start,
            end: declaration.end,
          },
          bindings: [{ realm: "sequence-vm-test", stage: "assembled", declaration, reads: [read] }],
        },
      ],
    };
    const run = () =>
      inspectSharedUnusedSemantics(
        selectedRoot,
        path.join(selectedRoot, "tmp/semantic"),
        [selected],
        report,
        1,
        manifest,
      );
    return { selected, manifest, report, run };
  };
  return { directory, selectedRoot, context, prepare };
}
