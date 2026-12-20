import fs from "node:fs";
import path from "node:path";
import { MathJaxRuntimeBundleDefinition } from "../../crates/katana-render-runtime/src/markdown/diagram_runtime/source/mathjax/runtime_definition";
import { RuntimeBundleCommand } from "./runtime-bundle-command";
import { RuntimeRollupBundler, type RuntimeRollupInspection } from "./runtime-rollup-bundler";
import {
  createMathJaxModuleInspector,
  MATHJAX_SOURCE_PATH,
  type MathJaxModuleInspectionInput,
  type MathJaxModuleInspector,
} from "./runtime-unused-mathjax";
import { directory, repositoryRoot } from "./unused-source-fixture";

// 実Rollupで全4 bundleを生成しguarded CLIも動かすintegrationは15.26秒の実測だった。これはテスト用の有限予算で、製品性能の受入値ではない。
export const MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS = 30_000;
let mathJaxInspection: Promise<RuntimeRollupInspection> | undefined;
let mathJaxInspector: Promise<MathJaxModuleInspector> | undefined;
let checkedBundlesPromise: ReturnType<RuntimeBundleCommand["generateCheckedBundles"]> | undefined;
function canonicalMathJaxInspection(): Promise<RuntimeRollupInspection> {
  if (mathJaxInspection === undefined)
    mathJaxInspection = new RuntimeRollupBundler(repositoryRoot).inspect(
      MathJaxRuntimeBundleDefinition.create(),
    );
  return mathJaxInspection;
}

export function checkedBundles(): ReturnType<RuntimeBundleCommand["generateCheckedBundles"]> {
  if (checkedBundlesPromise === undefined)
    checkedBundlesPromise = new RuntimeBundleCommand(
      repositoryRoot,
      "check",
    ).generateCheckedBundles();
  return checkedBundlesPromise;
}

export async function mathJaxInspectionCopy(): Promise<MathJaxModuleInspectionInput> {
  return structuredClone(await canonicalMathJaxInspection()) as MathJaxModuleInspectionInput;
}

export async function isolatedMathJaxRoot(): Promise<string> {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(directory, "mathjax-isolated-")));
  const inspection = await (await canonicalMathJaxInspector()).inspectCanonical();
  const copy = (sourcePath: string) => {
    const target = path.resolve(root, sourcePath);
    if (target !== root && !target.startsWith(`${root}${path.sep}`))
      throw new Error(`MathJax isolated source escapes fixture root: ${sourcePath}`);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.copyFileSync(path.join(repositoryRoot, sourcePath), target);
  };
  for (const { sourcePath } of inspection.physicalSources) copy(sourcePath);
  for (const sourcePath of [
    MATHJAX_SOURCE_PATH,
    "crates/katana-render-runtime/src/markdown/diagram_runtime/source/mathjax/runtime_definition.ts",
    "package.json",
    "bun.lock",
    "node_modules/@mathjax/src/package.json",
  ])
    copy(sourcePath);
  return root;
}

export function canonicalMathJaxInspector(): Promise<MathJaxModuleInspector> {
  if (mathJaxInspector === undefined)
    mathJaxInspector = createMathJaxModuleInspector(repositoryRoot);
  return mathJaxInspector;
}
export function secondMathJaxModule(value: MathJaxModuleInspectionInput) {
  const module = value.modules[1];
  if (!module) throw new Error("fixture second module missing");
  return module;
}
