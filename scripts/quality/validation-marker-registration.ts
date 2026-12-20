import {
  markerCaptureTestPath,
  markerDiagnosticTestPath,
  markerNativeArtifactTestPath,
} from "./validation-strict-fixture";

export function mutateMarkerRegistration(
  recipe: string,
  target: string,
  previous: string,
  next: string,
  mutation: "missing" | "duplicate" | "moved" | "filtered",
): string {
  const marker = ` ./${target}`;
  if (mutation === "missing") return recipe.replace(marker, "");
  if (mutation === "duplicate") return recipe.replace(marker, `${marker}${marker}`);
  if (mutation === "moved")
    return recipe.replace(`./${previous}${marker} ./${next}`, `./${previous} ./${next}${marker}`);
  return recipe.replace(marker, ` --path-ignore-patterns '${target}'`);
}

export const markerRegistrationNegativeCases = [
  [
    "capture",
    "missing",
    markerCaptureTestPath,
    "scripts/mermaid/rasterize_svg_input_test.ts",
    "scripts/mermaid/svg-marker-browser-diagnostic_test.ts",
  ],
  [
    "capture",
    "duplicate",
    markerCaptureTestPath,
    "scripts/mermaid/rasterize_svg_input_test.ts",
    "scripts/mermaid/svg-marker-browser-diagnostic_test.ts",
  ],
  [
    "capture",
    "moved",
    markerCaptureTestPath,
    "scripts/mermaid/rasterize_svg_input_test.ts",
    "scripts/mermaid/svg-marker-browser-diagnostic_test.ts",
  ],
  [
    "capture",
    "filtered",
    markerCaptureTestPath,
    "scripts/mermaid/rasterize_svg_input_test.ts",
    "scripts/mermaid/svg-marker-browser-diagnostic_test.ts",
  ],
  [
    "diagnostic",
    "missing",
    markerDiagnosticTestPath,
    markerCaptureTestPath,
    "scripts/mermaid/svg-marker-native-artifact_test.ts",
  ],
  [
    "diagnostic",
    "duplicate",
    markerDiagnosticTestPath,
    markerCaptureTestPath,
    "scripts/mermaid/svg-marker-native-artifact_test.ts",
  ],
  [
    "diagnostic",
    "moved",
    markerDiagnosticTestPath,
    markerCaptureTestPath,
    "scripts/mermaid/svg-marker-native-artifact_test.ts",
  ],
  [
    "diagnostic",
    "filtered",
    markerDiagnosticTestPath,
    markerCaptureTestPath,
    "scripts/mermaid/svg-marker-native-artifact_test.ts",
  ],
  [
    "native artifact",
    "missing",
    markerNativeArtifactTestPath,
    markerDiagnosticTestPath,
    "scripts/mermaid/reference_pair_repository_test.ts",
  ],
  [
    "native artifact",
    "duplicate",
    markerNativeArtifactTestPath,
    markerDiagnosticTestPath,
    "scripts/mermaid/reference_pair_repository_test.ts",
  ],
  [
    "native artifact",
    "moved",
    markerNativeArtifactTestPath,
    markerDiagnosticTestPath,
    "scripts/mermaid/reference_pair_repository_test.ts",
  ],
  [
    "native artifact",
    "filtered",
    markerNativeArtifactTestPath,
    markerDiagnosticTestPath,
    "scripts/mermaid/reference_pair_repository_test.ts",
  ],
] as const;
