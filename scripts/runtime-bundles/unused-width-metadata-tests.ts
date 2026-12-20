import { expect, test } from "bun:test";
import { z } from "zod";
import { unusedProgramMetadata } from "./runtime-unused-check";
import { BrowserUnusedOrigin } from "./runtime-unused-origin";
import { browserPrograms } from "./unused-browser-fixture";
import { diagnosticAt } from "./unused-source-fixture";
import { nativeTrace, nativeWidthFixture } from "./unused-width-fixture";

export function unusedWidthMetadataTests(): void {
  test.each(["metadata-browser", "metadata-native", "metadata-unknown", "origin-browser"])(
    "native/browser realm swap rejects %s",
    (kind) => {
      const { nativeRaw, nativeOrigin } = nativeWidthFixture();
      expect(() => {
        if (kind === "metadata-browser")
          return unusedProgramMetadata("official-mermaid-browser", nativeOrigin.programs);
        if (kind === "metadata-native")
          return unusedProgramMetadata("rust-native-width-test-result", browserPrograms);
        if (kind === "metadata-unknown")
          return unusedProgramMetadata("unknown", nativeOrigin.programs);
        return new BrowserUnusedOrigin(
          nativeOrigin.assembled,
          nativeOrigin.map,
          nativeOrigin.programs,
          nativeRaw,
        );
      }).toThrow();
    },
  );

  test.each(["source-hash", "map-content", "map-gap"])(
    "native width source-map rejects %s",
    (kind) => {
      const { nativeRaw, nativeOrigin } = nativeWidthFixture();
      const raw = new Map(nativeRaw);
      let map = nativeOrigin.map;
      if (kind === "source-hash") {
        const source = raw.get(nativeTrace);
        if (!source) throw new Error("missing trace source");
        raw.set(nativeTrace, { ...source, sha256: "0".repeat(64) });
      } else {
        const value = z
          .object({ sourcesContent: z.array(z.string()), mappings: z.string() })
          .passthrough()
          .parse(JSON.parse(map));
        if (kind === "map-content") value.sourcesContent[0] = "different raw input";
        else value.mappings = "";
        map = JSON.stringify(value);
      }
      expect(() => {
        const origin = new BrowserUnusedOrigin(
          nativeOrigin.assembled,
          map,
          nativeOrigin.programs,
          raw,
          "rust-native-width",
        );
        return origin.resolve(
          diagnosticAt(
            origin.assembled,
            origin.assembled.lastIndexOf("nativeWidthProbeResult"),
            22,
          ),
          "assembled",
        );
      }).toThrow();
    },
  );
}
