import { afterAll, beforeAll, expect, test } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { PlaywrightLoader } from "../mermaid/official-renderer";
import type { BrowserHandle, PageHandle } from "../mermaid/official-renderer-types";
import { captureDrawioSvg, drawioCaptureHtml } from "./svg-capture";

let browser: BrowserHandle | undefined;

beforeAll(async () => {
  const { chromium } = await new PlaywrightLoader().load();
  browser = await chromium.launch({ headless: true });
});

afterAll(async () => {
  await browser?.close();
});

function pngWidth(filePath: string): number {
  const png = fs.readFileSync(filePath);
  expect(png.toString("ascii", 1, 4)).toBe("PNG");
  return png.readUInt32BE(16);
}

async function captureWidth(page: PageHandle, outputDir: string, width: number): Promise<number> {
  await page.setContent(drawioCaptureHtml(), { waitUntil: "load" });
  const svg = Buffer.from(
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="100" viewBox="0 0 200 200"><rect width="200" height="200" fill="#fff"/></svg>`,
    "utf8",
  );
  await captureDrawioSvg(page, {
    slug: `declared-${width}`,
    svg,
    sourceFonts: "<mxGraphModel/>",
    outputDir,
  });
  return pngWidth(path.join(outputDir, `declared-${width}.png`));
}

async function withCapturePage(run: (page: PageHandle, outputDir: string) => Promise<void>) {
  if (!browser) throw new Error("Draw.io capture browser is not initialized");
  const outputDir = fs.mkdtempSync(path.join(os.tmpdir(), "drawio-svg-capture-"));
  try {
    const page = await browser.newPage({
      viewport: { width: 1520, height: 845 },
      deviceScaleFactor: 1,
    });
    try {
      await run(page, outputDir);
    } finally {
      await page.close();
    }
  } finally {
    fs.rmSync(outputDir, { recursive: true, force: true });
  }
}

test("Chrome preserves SVG geometry attributes and uses declared width without viewBox correction", async () => {
  await withCapturePage(async (page, outputDir) => {
    expect(await captureWidth(page, outputDir, 100)).toBe(124);
    expect(await captureWidth(page, outputDir, 200)).toBe(224);
  });
});

test.each([
  '<image width="30" height="30" href="data:image/png;base64,AAAA"/>',
  '<foreignObject width="30" height="30"><div xmlns="http://www.w3.org/1999/xhtml"><img src="data:image/png;base64,AAAA"/></div></foreignObject>',
])("an unloadable official image cannot produce an accepted reference PNG: %s", async (image) => {
  await withCapturePage(async (page, outputDir) => {
    await page.setContent(drawioCaptureHtml(), { waitUntil: "load" });
    const svg = Buffer.from(
      `<svg xmlns="http://www.w3.org/2000/svg" width="30" height="30">${image}</svg>`,
    );
    await expect(
      captureDrawioSvg(page, {
        slug: "broken-image",
        svg,
        sourceFonts: "<mxGraphModel/>",
        outputDir,
      }),
    ).rejects.toThrow("Official Draw.io image 1 failed to load");
    expect(fs.existsSync(path.join(outputDir, "broken-image.png"))).toBe(false);
  });
});
