import { beforeAll, describe, expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { MathJaxRuntimeBundleDefinition } from "../../crates/katana-render-runtime/src/markdown/diagram_runtime/source/mathjax/runtime_definition";
import { RuntimeBundleChecks } from "./runtime-bundle-checks";
import { RuntimeBundlePaths } from "./runtime-bundle-paths";
import type { GeneratedBundle } from "./runtime-bundle-types";
import { RuntimeRollupBundler } from "./runtime-rollup-bundler";
import { MATHJAX_GENERATED_OUTPUT_PATH } from "./runtime-unused-check";
import {
  createMathJaxModuleInspector,
  inspectMathJaxRustFacts,
  MATHJAX_SOURCE_PATH,
  type MathJaxModuleInspectionInput,
  type MathJaxModuleInspector,
  validateMathJaxRustFacts,
} from "./runtime-unused-mathjax";
import {
  checkedBundles,
  isolatedMathJaxRoot,
  MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS,
} from "./unused-mathjax-fixture";
import { EXTERNAL_FACTS_SETUP_TIMEOUT_MS, repositoryRoot } from "./unused-source-fixture";

export function unusedMathjaxBoundaryTests(): void {
  test("checked MathJax bundle boundary rejects content, checksum, and definition drift", async () => {
    const bundles = await checkedBundles();
    const mathjaxIndex = bundles.findIndex(({ definition }) => definition.name === "mathjax");
    const bundle = bundles[mathjaxIndex];
    if (bundle === undefined) throw new Error("checked MathJax bundle is missing");
    const checks = new RuntimeBundleChecks(new RuntimeBundlePaths(repositoryRoot));
    const assertRejected = (candidate: GeneratedBundle) => {
      const changed = [...bundles];
      changed[mathjaxIndex] = candidate;
      expect(() => checks.checkGeneratedBundles(changed)).toThrow();
    };

    assertRejected({ ...bundle, content: `${bundle.content}\n` });
    assertRejected({ ...bundle, checksum: "0".repeat(64) });
    assertRejected({
      ...bundle,
      definition: { ...bundle.definition, outputFile: "not-mathjax.min.js" },
    });
  });

  test(
    "Rust facts validator rejects a mutated generated MathJax source pin",
    () => {
      const facts = structuredClone(inspectMathJaxRustFacts(repositoryRoot));
      facts.inputSha256[MATHJAX_GENERATED_OUTPUT_PATH] = "0".repeat(64);
      expect(() => validateMathJaxRustFacts(repositoryRoot, facts)).toThrow(
        `MathJax Rust facts input hash drift: ${MATHJAX_GENERATED_OUTPUT_PATH}`,
      );
    },
    MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS,
  );

  describe("isolated real MathJax fixture", () => {
    let root: string | undefined;
    let inspector: MathJaxModuleInspector | undefined;
    let candidate: MathJaxModuleInspectionInput | undefined;
    beforeAll(
      async () => {
        const fixtureRoot = await isolatedMathJaxRoot();
        inspector = await createMathJaxModuleInspector(fixtureRoot);
        candidate = structuredClone(
          await new RuntimeRollupBundler(fixtureRoot).inspect(
            MathJaxRuntimeBundleDefinition.create(),
          ),
        ) as MathJaxModuleInspectionInput;
        root = fixtureRoot;
      },
      { timeout: EXTERNAL_FACTS_SETUP_TIMEOUT_MS },
    );

    test("rejects source and generation-input drift", () => {
      if (!root || !inspector || !candidate)
        throw new Error("isolated MathJax fixture was not prepared");
      const preparedRoot = root;
      const preparedInspector = inspector;
      const preparedCandidate = candidate;
      const drift = (sourcePath: string, change: (source: Buffer) => Buffer, message: string) => {
        const target = path.join(preparedRoot, sourcePath);
        const original = fs.readFileSync(target);
        try {
          fs.writeFileSync(target, change(original));
          expect(() => preparedInspector.inspectCanonical(), message).toThrow();
          expect(() => preparedInspector.inspect(preparedCandidate), message).toThrow();
        } finally {
          fs.writeFileSync(target, original);
        }
      };
      drift(
        MATHJAX_SOURCE_PATH,
        (source) => Buffer.concat([source, Buffer.from("\n")]),
        "mapped render source drift",
      );
      drift(
        "package.json",
        (source) => Buffer.concat([source, Buffer.from("\n")]),
        "generation input drift",
      );
    });
  });
}
