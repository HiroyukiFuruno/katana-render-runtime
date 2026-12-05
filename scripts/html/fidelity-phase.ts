export type FidelityPhase = "final" | "interim" | "release95";

export function fidelityThresholdForPhase(
  phase: FidelityPhase,
  requestedThreshold: number,
): 90 | 95 | 99 {
  if (phase !== "final" && phase !== "interim" && phase !== "release95") {
    throw new Error(`unsupported HTML fidelity phase: ${String(phase)}`);
  }
  const requiredThreshold = phase === "interim" ? 90 : phase === "release95" ? 95 : 99;
  if (requestedThreshold !== requiredThreshold) {
    throw new Error(`HTML ${phase} fidelity requires the immutable ${requiredThreshold} threshold`);
  }
  return requiredThreshold;
}
