import { movedRuntimeAssetCommandIndexes, uniqueCommandIndex } from "./owned-asset-normalization";
import {
  CLASSIC_GENERATION_EVIDENCE_CONSUMER,
  HOST_EVIDENCE_PRECONDITIONS,
  HOST_EVIDENCE_TEST_COMMAND,
  OWNED_VALIDATION_COMMAND,
  RUNTIME_ASSET_TEST_MARKER,
} from "./owned-asset-paths";
import { MOON_CACHE_OWNER_COMMAND } from "./owned-input-paths";
import { unitCommand } from "./owned-unit-commands";

export function unconditionalRecipeCommands(body: string): string[] {
  const rawLines = body.split("\n").map((line) => line.trim());
  if (rawLines.some((line) => line.startsWith("#!"))) return [];
  const lines = rawLines.filter((line) => line.length > 0 && !line.startsWith("#"));
  if (
    lines.length === 0 ||
    lines.some(
      (line) =>
        /[;|&`$<>\\]/.test(line) ||
        /(?:^|\s)(?:if|then|elif|else|fi|for|while|case|esac)\b/.test(line) ||
        !["bun", "python3", "just", "uvx"].includes(
          line === HOST_EVIDENCE_PRECONDITIONS[1] || line === CLASSIC_GENERATION_EVIDENCE_CONSUMER
            ? "bun"
            : (unitCommand(line)[0] ?? ""),
        ),
    )
  )
    return [];
  return lines;
}

export function normalizeMovedRuntimeAssetCommands(lines: string[]): string[] | undefined {
  const leadingAssetsIndex = uniqueCommandIndex(lines, RUNTIME_ASSET_TEST_MARKER);
  const ownedMarkerIndex = uniqueCommandIndex(
    lines,
    "./scripts/quality/owned-source-inventory_test.ts",
  );
  if (leadingAssetsIndex !== 0 && ownedMarkerIndex !== lines.length - 1) return lines;
  const indexes = movedRuntimeAssetCommandIndexes(lines);
  if (!indexes) return undefined;
  const [assetIndex, hostIndex, ownedIndex, moonIndex] = indexes;
  if (hostIndex === 0 && ownedIndex === 1 && moonIndex === 2 && assetIndex === 3) return lines;
  if (assetIndex !== 0 || hostIndex !== 1 || moonIndex !== 2 || ownedIndex !== lines.length - 1)
    return undefined;
  return [
    HOST_EVIDENCE_TEST_COMMAND,
    OWNED_VALIDATION_COMMAND,
    MOON_CACHE_OWNER_COMMAND,
    ...lines.slice(assetIndex, assetIndex + 1),
    ...lines.slice(3, -1),
  ];
}
