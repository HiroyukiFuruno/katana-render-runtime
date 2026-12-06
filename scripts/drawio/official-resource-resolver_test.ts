import { describe, expect, test } from "bun:test";
import path from "node:path";
import { OfficialDrawioResourceResolver } from "./official-resource-resolver";

const resourcesDir = path.resolve(
  "crates/katana-render-runtime/src/markdown/drawio_renderer/js_runtime/resources",
);
const manifestPath = path.join(resourcesDir, "drawio-resource-manifest.json");

describe("OfficialDrawioResourceResolver", () => {
  test("maps versioned Arista URLs to original local SVG assets", async () => {
    const resolver = new OfficialDrawioResourceResolver(resourcesDir, manifestPath);
    const svg = await resolver.resolveSvg(
      '<svg><image href="https://icons.diagrams.net/assets/arista/14/DCS-7316.svg"/><a href="https://example.test/page">x</a></svg>',
    );

    expect(svg).toContain('href="data:image/svg+xml;base64,');
    expect(svg).toContain('href="https://example.test/page"');
  });
});
