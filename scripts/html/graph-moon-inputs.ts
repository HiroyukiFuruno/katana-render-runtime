import { object } from "./graph-foundation";
import { MOON_QUALITY_INPUTS } from "./moon-quality-inputs";

export function validateRuntimeBundleInputs(task: Record<string, unknown>): void {
  const expectedInputs = MOON_QUALITY_INPUTS;
  if (!Array.isArray(task.inputs) || task.inputs.join("\0") !== expectedInputs.join("\0"))
    throw new Error("runtime bundle cache inputs changed");
  if (task.outputs !== undefined && (!Array.isArray(task.outputs) || task.outputs.length !== 0))
    throw new Error("runtime bundle cache outputs must remain empty");
}

export function validateRuntimeBundleFingerprint(task: Record<string, unknown>): void {
  const checks = task.checks;
  if (
    !Array.isArray(checks) ||
    checks.length !== 1 ||
    !object(checks[0]) ||
    Object.keys(object(checks[0]) ?? {})
      .sort()
      .join("\0") !== "check\0hash\0script" ||
    object(checks[0])?.check !== "fingerprint" ||
    object(checks[0])?.script !==
      "bun scripts/runtime-bundles/runtime-bundle-tool-fingerprint.ts" ||
    object(checks[0])?.hash !== "stdout"
  )
    throw new Error("runtime bundle cache fingerprint check changed");
}
