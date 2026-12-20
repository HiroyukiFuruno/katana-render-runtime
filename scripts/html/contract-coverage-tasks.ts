import { z } from "zod";
import { currentMoonConfig } from "./contract-moon-config";
import { editedMoonSource, type TestMoonTask } from "./contract-moon-fixtures";
import type { HarnessSnapshot } from "./harness-contract";
import { RUNTIME_QUALITY_LEAVES } from "./harness-contract-graph";

export function coverageMoonSource(snapshot: HarnessSnapshot): string {
  const actualTasks = z.record(z.string(), z.unknown()).parse(currentMoonConfig().tasks);
  const currentRuntimeTaskNames = [
    "automation-contract-test",
    "automation-hooks-test",
    "automation-performance-bootstrap-test",
    "automation-quality-test",
    "automation-mermaid-test",
    "automation-validation-timing-test",
    "unit-test",
    "runtime-asset-script-test",
    "runtime-classic-generation-evidence",
    "runtime-asset-script-preflight",
    "runtime-asset-script-other",
    "runtime-unused-script-regression",
    "runtime-unused-fragment-loader-producer",
    "runtime-unused-bundle-definitions-producer",
    "runtime-unused-check-producer",
    "runtime-unused-tool-fingerprint-producer",
    "runtime-unused-mathjax-producer",
    "runtime-unused-native-width-producer",
    "runtime-unused-rust-classic-producer",
    ...RUNTIME_QUALITY_LEAVES.map(([id]) => `${id}-producer`),
    "performance-coverage",
    "coverage",
  ];
  const moonSource = editedMoonSource(snapshot, (tasks) => {
    const format = actualTasks["fmt-check"];
    if (!format || typeof format !== "object") throw new Error("current Moon fmt-check missing");
    const qualityInputs = z.object({ inputs: z.array(z.string()) }).parse(format).inputs;
    tasks["fmt-check"] = JSON.parse(JSON.stringify(format)) as TestMoonTask;
    tasks["heavy-native"] = {
      command: "noop",
      deps: ["runtime-asset-script-test"],
      inputs: [...qualityInputs],
    };
    tasks["html-test"] = {
      command: ["just", "html-test"],
      deps: ["static"],
      inputs: [...qualityInputs],
    };
    tasks.check = {
      command: "noop",
      deps: ["heavy-native", "html-test"],
      inputs: [...qualityInputs],
    };
    tasks["source-static-foundation"] = {
      command: "noop",
      deps: [
        "lint",
        "python-lint",
        "python-typecheck",
        "biome",
        "typecheck",
        "duplication-check",
        "owned-validation-contract-check",
      ],
      inputs: [...qualityInputs],
    };
    tasks["capacity-admission"] = {
      command: ["just", "capacity-admission"],
      deps: ["source-static-foundation"],
      inputs: [...qualityInputs],
    };
    tasks["rust-facts-host-prebuild"] = {
      command: ["just", "rust-facts-host-prebuild"],
      deps: ["capacity-admission"],
      inputs: [...qualityInputs],
    };
    tasks["mathjax-owned-evidence"] = {
      command: ["just", "mathjax-owned-evidence"],
      deps: ["static", "rust-facts-host-prebuild"],
      inputs: [...qualityInputs],
    };
    for (const name of currentRuntimeTaskNames) {
      const task = actualTasks[name];
      if (!task || typeof task !== "object") throw new Error(`current Moon task missing: ${name}`);
      tasks[name] = JSON.parse(JSON.stringify(task)) as TestMoonTask;
    }
  });
  return moonSource;
}
