import { expect, test } from "bun:test";
import { classicJustfile } from "./contract-classic-fixtures";
import { justRecipes, normalizeClassicFactsTestCommands } from "./harness-contract-graph";

export const runtimeAssetRecipes = justRecipes(classicJustfile);

export const assetCommands = [
  ...(runtimeAssetRecipes.get("runtime-asset-script-other-run") ?? "").split("\n"),
  ...(runtimeAssetRecipes.get("runtime-unused-script-regression-run") ?? "").split("\n"),
]
  .map((line) => line.trim())
  .filter(Boolean);
export function contractAssetCommands(): void {
  test("normalizes only the actual canonical Classic final test registration", () => {
    const normalized = normalizeClassicFactsTestCommands(assetCommands);
    expect(normalized).toBeDefined();
    expect(normalized?.join("\n")).not.toContain("runtime-unused-rust-classic_test.ts");
    expect(normalized?.join("\n")).toContain("runtime-unused-native-width-hash_test.ts");
  });

  test.each([
    [
      "duplicate",
      "./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts",
      "./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts ./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts",
    ],
    [
      "wrong preceding test",
      "./scripts/runtime-bundles/runtime-unused-native-width-hash_test.ts ./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts",
      "unreviewed_test.ts ./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts",
    ],
    ["wrong command", "bun test --path-ignore-patterns", "bun run --path-ignore-patterns"],
    [
      "extra trailing argv",
      "./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts",
      "./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts extra",
    ],
    [
      "noncanonical bundle command",
      "./scripts/runtime-bundles/runtime-fragment-loader_test.ts",
      "unreviewed-loader_test.ts",
    ],
  ])("Classic test registration rejects %s", (_label, before, after) => {
    expect(assetCommands.join("\n")).toContain(before);
    expect(normalizeClassicFactsTestCommands(assetCommands)).toBeDefined();
    expect(
      normalizeClassicFactsTestCommands(assetCommands.map((line) => line.replace(before, after))),
    ).toBeUndefined();
  });
}
