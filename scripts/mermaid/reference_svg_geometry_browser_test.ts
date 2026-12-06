import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { type Browser, chromium, type Page } from "playwright";
import { test as base, expect } from "playwright/test";
import { DiagramTheme } from "./diagram_theme";
import { parsePaintProjectedReferenceEvidence } from "./managed-full-compare-results";
import { fileSha256 } from "./mermaid-pair-manifest";
import {
  NATIVE_FRAME_TARGETS,
  type NativeFrameScoreInput,
  scoreNativeFramePaintProjection,
} from "./native-frame-evidence";
import { scoreNativeProductRows } from "./native-product-score";
import {
  type NeutralRasterInput,
  type PaintProjectedReferenceInput,
  rasterizeNeutralSvgBatch,
  rasterizePaintProjectedReferenceBatch,
} from "./neutral-svg-browser-rasterizer";
import { PlaywrightLoader } from "./official-renderer";
import type { FontReadyDocument, PageHandle } from "./official-renderer-types";
import {
  assertLoadedSvgObservation,
  assignStrictSvg,
  prepareStrictSvgCapture,
  resizeSvgCapture,
} from "./raster-capture-observation";
import { rasterCaptureHtml } from "./rasterize-svg-dir";
import { MagickOps } from "./reference_image_ops";
import type { ReferencePair } from "./reference_pair_repository";
import { scorePaintProjectedReferenceTargets } from "./reference_svg_geometry_scoring";
import { waitForStrictSvgExternalImages } from "./strict-svg-external-images";
import { captureMarkerFixture } from "./svg-marker-browser-capture";
import { rawHtmlSvgViewBoxSize } from "./svg-viewbox-size";

type LowContrastC4 = {
  root: string;
  pair: ReferencePair;
  projection: Awaited<ReturnType<typeof scorePaintProjectedReferenceTargets>>;
};

const test = base.extend<{ lowContrastC4: LowContrastC4 }>({
  lowContrastC4: [
    async ({ browser }, use) => {
      const root = fs.realpathSync(
        fs.mkdtempSync(path.join(os.tmpdir(), "krr-c4-low-contrast-control-")),
      );
      try {
        await use(await prepareLowContrastC4(root, browser));
      } finally {
        fs.rmSync(root, { recursive: true, force: true });
      }
    },
    // 実画像の取得とImageMagickの採点が終わるまで、一時ディレクトリを保持する。
    { timeout: 10_000 },
  ],
});

const naturalViewBoxSizingCases = [
  {
    relativePath: "tests/fixtures/mermaid/en/official-dark/08-01-c4-context-simple.svg",
    viewBox: [0, -70, 1148, 441],
  },
  {
    relativePath: "tests/fixtures/mermaid/en/official-dark/22-01-tree-view-simple.svg",
    viewBox: [-0.5, 0, 124.828125, 232],
  },
] as const;

test("marker DOM capture loads original image and font resources", async ({ browser }) => {
  const root = path.resolve("tests/fixtures/svg-engine/upstream/resvg/tests");
  const page = await browser.newPage({
    viewport: { width: 300, height: 300 },
    deviceScaleFactor: 1,
  });
  try {
    for (const name of ["with-an-image-child", "with-a-text-child"]) {
      const input = `tests/painting/marker/${name}.svg`;
      const inputSha256 = createHash("sha256")
        .update(fs.readFileSync(path.join(root, input)))
        .digest("hex");
      const result = await captureMarkerFixture(page, root, {
        input,
        inputSha256,
        upstreamPngSha256: "0".repeat(64),
      });
      expect(result.png.subarray(0, 8)).toEqual(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]));
      expect(result.fontLoaded).toBe(true);
      if (name === "with-an-image-child")
        expect(result.resources.some((resource) => resource.path === "resources/image.svg")).toBe(
          true,
        );
    }
  } finally {
    await page.close();
  }
});

const markerBoundaryCases = [
  {
    path: "marker/the-marker-property-in-CSS.svg",
    points: [
      [141, 37],
      [216, 277],
      [21, 127],
      [261, 127],
      [66, 277],
      [143, 35],
      [143, 38],
    ],
    control: "scripts/mermaid/marker-direct-triangles.control.svg",
  },
  { path: "context/in-marker.svg", points: [[150, 15]], expected: [0, 0, 255, 255] },
  { path: "context/in-nested-use-and-marker.svg", points: [[150, 15]], expected: [0, 0, 255, 255] },
  {
    path: "context/on-shape-with-zero-size-bbox.svg",
    points: [[150, 277]],
    expected: [0, 64, 0, 128],
  },
] as const;

async function markerPixelSamples(
  page: Page,
  bytes: Buffer,
  points: readonly (readonly [number, number])[],
) {
  return page.evaluate(
    async ({ source, points }) => {
      const bytes = Uint8Array.from(atob(source), (character) => character.charCodeAt(0));
      const url = URL.createObjectURL(new Blob([bytes], { type: "image/svg+xml" }));
      try {
        const image = new Image();
        image.src = url;
        await image.decode();
        const canvas = document.createElement("canvas");
        canvas.width = 300;
        canvas.height = 300;
        const context = canvas.getContext("2d");
        if (context === null) throw new Error("Canvas 2D context unavailable");
        context.drawImage(image, 0, 0, 300, 300);
        return points.map(([x, y]) => {
          const raw = Array.from(context.getImageData(x, y, 1, 1).data);
          const alpha = raw[3];
          if (alpha === undefined) throw new Error("RGBA alpha unavailable");
          const premultiplied = raw.map((channel, index) =>
            index === 3 ? channel : Math.round((channel * alpha) / 255),
          );
          return { x, y, raw, premultiplied };
        });
      } finally {
        URL.revokeObjectURL(url);
      }
    },
    { source: bytes.toString("base64"), points },
  );
}

for (const fixture of markerBoundaryCases) {
  test(`Chrome observes original SVG marker boundary: ${fixture.path}`, async ({
    browser,
  }, testInfo) => {
    const sourcePath = path.resolve(
      "tests/fixtures/svg-engine/upstream/resvg/tests/tests/painting",
      fixture.path,
    );
    const bytes = fs.readFileSync(sourcePath);
    const sourceSha256 = createHash("sha256").update(bytes).digest("hex");
    const page = await browser.newPage({
      viewport: { width: 300, height: 300 },
      deviceScaleFactor: 1,
    });
    try {
      const samples = await markerPixelSamples(page, bytes, fixture.points);
      const controlBytes = "control" in fixture ? fs.readFileSync(fixture.control) : undefined;
      const control = controlBytes && {
        sourceSha256: createHash("sha256").update(controlBytes).digest("hex"),
        samples: await markerPixelSamples(page, controlBytes, fixture.points),
      };
      await testInfo.attach("marker-boundary-observation", {
        body: Buffer.from(
          JSON.stringify(
            {
              sourcePath,
              sourceSha256,
              chromeVersion: browser.version(),
              width: 300,
              height: 300,
              samples,
              control,
            },
            null,
            2,
          ),
        ),
        contentType: "application/json",
      });
      if ("expected" in fixture) {
        for (const sample of samples) {
          expect(sample.premultiplied, `${fixture.path} (${sample.x}, ${sample.y})`).toEqual(
            fixture.expected,
          );
        }
      } else {
        if (!control) throw new Error("Missing direct-triangle control");
        expect(samples.map(({ premultiplied }) => premultiplied)).toEqual(
          control.samples.map(({ premultiplied }) => premultiplied),
        );
        expect(samples.find(({ x, y }) => x === 143 && y === 35)?.premultiplied).toEqual([
          0, 0, 191, 191,
        ]);
        expect(samples.find(({ x, y }) => x === 143 && y === 38)?.premultiplied).toEqual([
          0, 0, 0, 0,
        ]);
      }
    } finally {
      await page.close();
    }
  });
}

test("SVG tspan boundaries preserve within-span kerning with a bundled font", async ({
  browser,
}) => {
  const fontFamily = "KrrBundledNotoKerningRegression";
  const fontBytes = fs.readFileSync(
    path.resolve("crates/katana-render-runtime/assets/fonts/NotoSans-Regular.ttf"),
  );
  const page = await browser.newPage({
    viewport: { width: 600, height: 200 },
    deviceScaleFactor: 1,
  });
  try {
    await page.setContent(`<!doctype html>
      <style>
        @font-face {
          font-family: "${fontFamily}";
          src: url(data:font/ttf;base64,${fontBytes.toString("base64")}) format("truetype");
        }
        svg text { font-family: "${fontFamily}"; font-size: 48px; font-kerning: normal; }
      </style>
      <svg xmlns="http://www.w3.org/2000/svg" width="600" height="200">
        <text id="full" y="55">AV</text>
        <text id="split" y="105"><tspan id="split-left">A</tspan><tspan id="split-right">V</tspan></text>
        <text id="single-a" y="155">A</text>
        <text id="single-v" y="155">V</text>
        <text id="preserved-full" y="55" xml:space="preserve"> AV </text>
        <text id="preserved-split" y="105" xml:space="preserve"><tspan id="preserved-left" xml:space="preserve"> A</tspan><tspan id="preserved-right" xml:space="preserve">V </tspan></text>
        <text id="preserved-a" y="155" xml:space="preserve"> A</text>
        <text id="preserved-v" y="155" xml:space="preserve">V </text>
      </svg>`);

    const measurements = await page.evaluate(async (family) => {
      const loadedFaces = await document.fonts.load(`48px "${family}"`, "AV");
      await document.fonts.ready;
      const measure = (id: string) => {
        const element = document.getElementById(id);
        if (!(element instanceof SVGTextContentElement)) {
          throw new Error(`Missing SVG text measurement element: ${id}`);
        }
        return element.getComputedTextLength();
      };
      return {
        fontLoaded: loadedFaces.some((face) => face.family === family && face.status === "loaded"),
        full: measure("full"),
        split: measure("split"),
        splitLeft: measure("split-left"),
        splitRight: measure("split-right"),
        singleA: measure("single-a"),
        singleV: measure("single-v"),
        preservedFull: measure("preserved-full"),
        preservedSplit: measure("preserved-split"),
        preservedLeft: measure("preserved-left"),
        preservedRight: measure("preserved-right"),
        preservedA: measure("preserved-a"),
        preservedV: measure("preserved-v"),
      };
    }, fontFamily);

    expect(measurements.fontLoaded).toBe(true);
    expect(measurements.split).toBeGreaterThan(measurements.full);
    expect(measurements.full).toBeLessThan(measurements.singleA + measurements.singleV);
    expect(
      Math.abs(measurements.split - measurements.splitLeft - measurements.splitRight),
    ).toBeLessThanOrEqual(0.02);
    expect(
      Math.abs(
        measurements.preservedSplit - measurements.preservedLeft - measurements.preservedRight,
      ),
    ).toBeLessThanOrEqual(0.02);
    expect(measurements.preservedLeft).toBeGreaterThan(measurements.singleA);
    expect(measurements.preservedRight).toBeGreaterThan(measurements.singleV);
    expect(measurements.preservedFull).toBeGreaterThan(measurements.full);
  } finally {
    await page.close();
  }
});

test.describe("low-contrast C4 color changes pass the paint-aligned actual PNG gate", () => {
  test("keeps RGB below 99 while actual PNG shape passes", ({ lowContrastC4 }) => {
    const { root, pair, projection } = lowContrastC4;
    expectLowContrastC4ProductScore(root, pair, projection);
  });
});

async function prepareLowContrastC4(root: string, browser: Browser): Promise<LowContrastC4> {
  const page = await browser.newPage({
    viewport: { width: 1520, height: 845 },
    deviceScaleFactor: 1,
  });
  let pair: ReferencePair;
  try {
    pair = await captureLowContrastC4Control(root, page);
  } finally {
    await page.close();
  }
  const output = path.join(root, "projection");
  fs.mkdirSync(output);
  const magick = new MagickOps(path.join(root, "projection-metrics"), null, "dark");
  magick.prepare();
  const projection = await scorePaintProjectedReferenceTargets([pair], output, "dark", magick);
  return { root, pair, projection };
}

async function captureLowContrastC4Control(root: string, page: PageHandle): Promise<ReferencePair> {
  const sourcePath = path.resolve("tests/fixtures/mermaid/en/official-dark/08-04-c4-component.svg");
  const storedSource = fs.readFileSync(sourcePath, "utf8");
  const source = storedSource.replaceAll("#e0e0e0", "#444444");
  const colored = source.replaceAll("#444444", "#e0e0e0");
  expect(colored).not.toBe(source);
  const pair = {
    slug: "08-04-c4-component",
    officialSvgPath: path.join(root, "official.svg"),
    officialPath: path.join(root, "official.png"),
    katanaSvgPath: path.join(root, "candidate.svg"),
    katanaPath: path.join(root, "actual.png"),
  };
  fs.writeFileSync(pair.officialSvgPath, source, { flag: "wx" });
  fs.writeFileSync(pair.katanaSvgPath, colored, { flag: "wx" });
  await renderAaColorControl(page, source, pair.officialPath);
  const originalGeometry = await readColorControlGeometry(page);
  await renderAaColorControl(page, colored, pair.katanaPath);
  expect(await readColorControlGeometry(page)).toEqual(originalGeometry);
  expect(fs.readFileSync(sourcePath, "utf8")).toBe(storedSource);
  return pair;
}

function readColorControlGeometry(page: PageHandle) {
  return page.evaluate(() =>
    Array.from(document.querySelectorAll("#diagram svg text"), (node) => {
      const text = node as SVGTextElement;
      const box = text.getBBox();
      const matrix = text.getScreenCTM();
      if (matrix === null) throw new Error("C4 control text has no screen transform");
      const style = getComputedStyle(text);
      return {
        text: text.textContent,
        box: [box.x, box.y, box.width, box.height],
        matrix: [matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f],
        font: [style.fontFamily, style.fontSize, style.fontWeight, style.fontStyle],
      };
    }),
  );
}

function expectLowContrastC4ProductScore(
  root: string,
  pair: ReferencePair,
  projected: Awaited<ReturnType<typeof scorePaintProjectedReferenceTargets>>,
) {
  const evidence = parsePaintProjectedReferenceEvidence(
    JSON.parse(fs.readFileSync(projected.evidencePath, "utf8")),
  );
  const expected = evidence.pairs[0];
  if (expected === undefined) throw new Error("C4 control produced no paint projection");
  const frame = {
    slug: pair.slug,
    png: { path: pair.katanaPath, sha256: fileSha256(pair.katanaPath) },
  };
  const bindings = new Map([
    [
      pair.slug,
      {
        projectedPng: {
          path: expected.projectedReference.pngPath,
          sha256: expected.projectedReference.pngSha256,
        },
        officialPngSha256: fileSha256(pair.officialPath),
        actualPngSha256: frame.png.sha256,
        evidenceSha256: projected.evidenceSha256,
      },
    ],
  ]);
  const directory = path.join(root, "native-score");
  const row = scoreNativeProductRows(
    [pair],
    [frame],
    projected.scores,
    bindings,
    new MagickOps(directory, null, "dark"),
    directory,
  ).scores[0];
  expect(row?.rgbScore).toBeLessThan(99);
  expect(row?.actualPngShape?.score).toBeGreaterThanOrEqual(99);
  expect(row?.passed).toBe(true);
}

test("strict raster sizing preserves SVG markup and resolves percentage width from the viewBox", async () => {
  const playwright = await new PlaywrightLoader().load(),
    browser = await playwright.chromium.launch({ headless: true }),
    page = await browser.newPage({
      viewport: { width: 1520, height: 845 },
      deviceScaleFactor: 1,
    });
  try {
    for (const fixture of naturalViewBoxSizingCases) {
      for (const mode of ["strictViewBox", "officialFallback"] as const) {
        await expectNaturalViewBoxSizing(page, fixture, mode);
      }
    }
    await expectOfficialFallbackWithoutViewBox(page);
  } finally {
    await page.close();
    await browser.close();
  }
});

test("SVG circle and ellipse bounds use browser float32 geometry", async ({ browser }) => {
  const page = await browser.newPage();
  try {
    await page.setContent('<svg xmlns="http://www.w3.org/2000/svg"></svg>');
    await page.addScriptTag({
      content: fs.readFileSync(
        "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/dom_layout.js",
        "utf8",
      ),
    });
    const observations = await page.evaluate(() => {
      const host = window as unknown as {
        katanaRoundShapeBox: (element: SVGElement) => {
          x: number;
          y: number;
          width: number;
          height: number;
        };
      };
      const svg = document.querySelector("svg");
      if (svg === null) throw new Error("SVG root missing");
      const cases: Array<{ tag: string; attrs: Record<string, string> }> = [
        { tag: "circle", attrs: { cx: "0", cy: "-37.326281054687506", r: "49.68" } },
        { tag: "circle", attrs: { cx: "3.2", cy: "-1.7", r: "12.25" } },
        { tag: "ellipse", attrs: { cx: "-4.3", cy: "7.4", rx: "9.35", ry: "5.15" } },
        { tag: "circle", attrs: { cx: "0", cy: "0", r: "0" } },
        { tag: "ellipse", attrs: { cx: "0", cy: "0", rx: "0", ry: "0" } },
      ];
      return cases.map(({ tag, attrs }) => {
        const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
        for (const [name, value] of Object.entries(attrs)) element.setAttribute(name, value);
        svg.appendChild(element);
        const browserBox = (element as SVGGraphicsElement).getBBox();
        const runtimeBox = host.katanaRoundShapeBox(element);
        return {
          browser: [browserBox.x, browserBox.y, browserBox.width, browserBox.height],
          runtime: [runtimeBox.x, runtimeBox.y, runtimeBox.width, runtimeBox.height],
        };
      });
    });
    for (const observation of observations)
      expect(observation.runtime).toEqual(observation.browser);
  } finally {
    await page.close();
  }
});

test("official strict sizing keeps comma-separated raw viewBox dimensions after assignment", async ({
  browser,
}) => {
  const page = await browser.newPage({
    viewport: { width: 600, height: 300 },
    deviceScaleFactor: 1,
  });
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" width="700" height="600" viewBox="0, 0, 100.5, 50.25"><rect width="100" height="50"/></svg>';
  try {
    await page.setContent(rasterCaptureHtml(DiagramTheme.parse("dark")), { waitUntil: "load" });
    const viewport = await prepareStrictSvgCapture(page, svg);
    expect(viewport).toEqual({ width: 125, height: 75 });
    const loaded = await assignStrictSvg(page, svg);
    await resizeSvgCapture(page, true, "officialFallback");
    const actual = await page.evaluate(() => {
      const capture = document.getElementById("capture") as HTMLElement;
      const diagram = document.getElementById("diagram") as HTMLElement;
      const root = document.querySelector("#diagram svg") as SVGSVGElement;
      return {
        width: capture.style.width,
        height: capture.style.height,
        diagramWidth: diagram.style.width,
        diagramHeight: diagram.style.height,
        svg: root.outerHTML,
      };
    });
    expect(page.viewportSize()).toEqual(viewport);
    expect(actual).toEqual({
      width: "125px",
      height: "75px",
      diagramWidth: "100.5px",
      diagramHeight: "50.25px",
      svg: loaded.expectedSvgSerialization,
    });
  } finally {
    await page.close();
  }
});

test("strict capture prepares raw dimensions before layout across initial viewports", async ({
  browser,
}) => {
  const svg = fs.readFileSync(
    "tests/fixtures/mermaid/en/official-dark/08-02-c4-context-full.svg",
    "utf8",
  );
  const results = [];
  for (const viewport of [
    { width: 600, height: 300 },
    { width: 3200, height: 3200 },
  ]) {
    const page = await browser.newPage({ viewport, deviceScaleFactor: 1 });
    try {
      await page.setContent(rasterCaptureHtml(DiagramTheme.parse("dark")), { waitUntil: "load" });
      const preparedViewport = await prepareStrictSvgCapture(page, svg);
      expect(preparedViewport).toEqual({ width: 1724, height: 1863 });
      expect(page.viewportSize()).toEqual(preparedViewport);
      const initial = await page.evaluate(() => {
        const capture = document.getElementById("capture") as HTMLElement;
        const diagram = document.getElementById("diagram") as HTMLElement;
        return [
          capture.style.width,
          capture.style.height,
          diagram.style.width,
          diagram.style.height,
        ];
      });
      expect(initial).toEqual(["1724px", "1863px", "1700px", "1839px"]);
      await assignStrictSvg(page, svg);
      const initialText = await page.evaluate(async () => {
        await document.fonts.ready;
        const leaf = document.querySelector<SVGGraphicsElement>(
          "#diagram svg .c4-name text tspan.text-inner-tspan",
        );
        if (leaf === null) throw new Error("C4 text leaf is missing");
        leaf.getBBox();
        return leaf.textContent?.trim() ?? "";
      });
      expect(initialText.length).toBeGreaterThan(0);
      const cdp = await page.context().newCDPSession(page);
      await cdp.send("DOM.enable");
      await cdp.send("CSS.enable");
      const domDocument = await cdp.send("DOM.getDocument");
      const node = await cdp.send("DOM.querySelector", {
        nodeId: domDocument.root.nodeId,
        selector: "#diagram svg .c4-name text tspan.text-inner-tspan",
      });
      expect(node.nodeId).not.toBe(0);
      const first = await cdp.send("CSS.getPlatformFontsForNode", { nodeId: node.nodeId });
      await resizeSvgCapture(page, true, "strictViewBox");
      await page.evaluate(() => document.fonts.ready);
      const final = await cdp.send("CSS.getPlatformFontsForNode", { nodeId: node.nodeId });
      expect(final.fonts).toEqual(first.fonts);
      expect(final.fonts.length).toBeGreaterThan(0);
      const png = await page.locator("#capture").screenshot();
      results.push({ fonts: final.fonts, sha256: createHash("sha256").update(png).digest("hex") });
      await cdp.detach();
    } finally {
      await page.close();
    }
  }
  expect(results[0]).toEqual(results[1]);
});

test("strict capture rejects invalid viewBox before changing the capture", async ({ browser }) => {
  const page = await browser.newPage({
    viewport: { width: 600, height: 300 },
    deviceScaleFactor: 1,
  });
  try {
    await page.setContent(rasterCaptureHtml(DiagramTheme.parse("dark")), { waitUntil: "load" });
    const before = await page.evaluate(() => document.body.innerHTML);
    await expect(
      prepareStrictSvgCapture(page, '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 0 5"/>'),
    ).rejects.toThrow("SVG viewBox is invalid");
    expect(await page.evaluate(() => document.body.innerHTML)).toBe(before);
  } finally {
    await page.close();
  }
});

test("Chrome innerHTML parses unbound xlink before strict SVG capture sizing", async ({
  browser,
}) => {
  const source = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 93.25 44.5"><defs><rect id="kanban-column" width="40" height="30"/></defs><a xlink:href="#kanban-column"><use xlink:href="#kanban-column"/></a></svg>`;
  const sourceBytes = Buffer.from(source, "utf8");
  const sourceSha = createHash("sha256").update(sourceBytes).digest("hex");
  const page = await browser.newPage({
    viewport: { width: 320, height: 180 },
    deviceScaleFactor: 1,
  });
  try {
    const parserSize = rawHtmlSvgViewBoxSize(source);
    if (parserSize === undefined) throw new Error("Chrome regression SVG has no viewBox size");
    expect(source).not.toContain("xmlns:xlink");
    expect(parserSize).toEqual({ width: 93.25, height: 44.5 });
    await page.setContent(rasterCaptureHtml(DiagramTheme.parse("dark")), { waitUntil: "load" });

    const preparedViewport = await prepareStrictSvgCapture(page, source);
    const expectedViewport = {
      width: Math.ceil(parserSize.width) + 24,
      height: Math.ceil(parserSize.height) + 24,
    };
    expect(preparedViewport).toEqual(expectedViewport);
    expect(page.viewportSize()).toEqual(expectedViewport);

    const loaded = await assignStrictSvg(page, source);
    assertLoadedSvgObservation(sourceBytes, loaded);
    expect(loaded.inputSha256).toBe(sourceSha);
    expect(loaded.expectedSvgSerialization).toBe(loaded.assignedSvgSerialization);
    expect(
      await page.evaluate(() => {
        const anchor = document.querySelector("#diagram svg a");
        return anchor?.getAttributeNS("http://www.w3.org/1999/xlink", "href");
      }),
    ).toBe("#kanban-column");
  } finally {
    await page.close();
  }
});

test("Chrome AA color-only changes preserve edge support while geometry shifts do not", async ({
  browser,
}) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "krr-chrome-aa-color-control-"));
  const page = await browser.newPage({
    viewport: { width: 160, height: 80 },
    deviceScaleFactor: 1,
  });
  try {
    await runAaColorControl(root, page);
  } finally {
    await page.close();
    fs.rmSync(root, { recursive: true, force: true });
  }
});

async function runAaColorControl(root: string, page: PageHandle) {
  const images = await captureAaColorControl(root, page),
    comparisonRoot = path.join(root, "comparison"),
    magick = new MagickOps(comparisonRoot, null, "dark");
  magick.prepare();
  const colorOnly = magick.compareRgbChannelEdgeSupportImages(
      images.official,
      images.recolored,
      comparisonRoot,
      "chrome-aa-color-only",
    ),
    geometryShift = magick.compareRgbChannelEdgeSupportImages(
      images.official,
      images.shifted,
      comparisonRoot,
      "chrome-aa-geometry-shift",
    );
  expect(colorOnly.score).toBeGreaterThanOrEqual(99);
  expect(
    magick.comparePaintProjectedImages(
      images.official,
      images.recolored,
      comparisonRoot,
      "chrome-aa-color-rgb",
    ).score,
  ).toBeLessThan(99);
  expect(geometryShift.score).toBeLessThan(99);
}

async function captureAaColorControl(root: string, page: PageHandle) {
  const images = {
    official: path.join(root, "official.png"),
    recolored: path.join(root, "recolored.png"),
    shifted: path.join(root, "shifted.png"),
  };
  await renderAaColorControl(page, aaColorControlSvg("#29415f", "#f2f4f8", 0), images.official);
  await renderAaColorControl(page, aaColorControlSvg("#8d3b5a", "#ffe29a", 0), images.recolored);
  await renderAaColorControl(page, aaColorControlSvg("#8d3b5a", "#ffe29a", 1), images.shifted);
  return images;
}

async function renderAaColorControl(page: PageHandle, svg: string, output: string) {
  await page.setContent(rasterCaptureHtml(DiagramTheme.parse("dark")), { waitUntil: "load" });
  await assignStrictSvg(page, svg);
  await resizeSvgCapture(page, true, "strictViewBox");
  await page.evaluate(() => (document as FontReadyDocument).fonts.ready);
  await page.locator("#capture").screenshot({ path: output, omitBackground: false });
}

function aaColorControlSvg(panel: string, text: string, shift: number): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="160" height="80" viewBox="0 0 160 80"><defs><filter id="shadow" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="2" dy="2" stdDeviation="1.5" flood-color="${text}" flood-opacity="0.45"/></filter></defs><rect width="160" height="80" fill="#111827"/><g transform="translate(${shift},0)" filter="url(#shadow)"><rect x="12" y="12" width="112" height="42" rx="6" fill="${panel}" stroke="${text}" stroke-width="2"/><line x1="18" y1="62" x2="118" y2="62" stroke="${text}" stroke-width="3"/><text x="20" y="38" fill="${text}" font-family="Arial, sans-serif" font-size="16">日本語 AA</text></g></svg>`;
}

async function expectNaturalViewBoxSizing(
  page: PageHandle,
  fixture: (typeof naturalViewBoxSizingCases)[number],
  mode: "strictViewBox" | "officialFallback",
) {
  const svg = fs.readFileSync(path.join(process.cwd(), fixture.relativePath), "utf8");
  await page.setContent(rasterCaptureHtml(DiagramTheme.parse("dark")), { waitUntil: "load" });
  const loaded = await assignStrictSvg(page, svg),
    before = await page.evaluate(() => {
      const element = document.querySelector("#diagram svg") as SVGSVGElement;
      return {
        outerHTML: element.outerHTML,
        width: element.getAttribute("width"),
        height: element.getAttribute("height"),
        viewBox: element.getAttribute("viewBox"),
      };
    });
  expect(loaded.assignedSvgSerialization).toBe(before.outerHTML);
  expect(before.width).toBe("100%");
  expect(before.height).toBeNull();
  expect(before.viewBox?.trim().split(/[ ,]+/).map(Number)).toEqual(Array.from(fixture.viewBox));

  await resizeSvgCapture(page, true, mode);
  await page.evaluate(() => (document as FontReadyDocument).fonts.ready);
  const geometry = await page.evaluate(() => {
    const capture = document.getElementById("capture") as HTMLElement,
      diagram = document.getElementById("diagram") as HTMLElement,
      svgElement = document.querySelector("#diagram svg") as SVGSVGElement,
      captureBox = capture.getBoundingClientRect(),
      diagramBox = diagram.getBoundingClientRect(),
      svgBox = svgElement.getBoundingClientRect();
    return {
      capture: { width: captureBox.width, height: captureBox.height },
      diagram: {
        x: diagramBox.x,
        y: diagramBox.y,
        width: diagramBox.width,
        height: diagramBox.height,
      },
      svg: { width: svgBox.width, height: svgBox.height },
      rootFontSize: getComputedStyle(svgElement).fontSize,
      width: svgElement.getAttribute("width"),
      height: svgElement.getAttribute("height"),
      viewBox: (svgElement.getAttribute("viewBox") ?? "").trim().split(/[ ,]+/).map(Number),
      outerHTML: svgElement.outerHTML,
    };
  });
  expect(geometry.capture).toEqual({
    width: Math.ceil(fixture.viewBox[2]) + 24,
    height: Math.ceil(fixture.viewBox[3]) + 24,
  });
  expect(geometry.diagram.width).toBe(fixture.viewBox[2]);
  expect(geometry.diagram.height).toBe(fixture.viewBox[3]);
  expect(geometry.svg).toEqual({ width: fixture.viewBox[2], height: fixture.viewBox[3] });
  expect(geometry.rootFontSize).toBe("16px");
  expect(geometry.width).toBe(before.width);
  expect(geometry.height).toBe(before.height);
  expect(geometry.viewBox).toEqual(Array.from(fixture.viewBox));
  expect(geometry.outerHTML).toBe(before.outerHTML);
}

async function expectOfficialFallbackWithoutViewBox(page: PageHandle) {
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="80"><rect width="160" height="80"/></svg>';
  await page.setContent(rasterCaptureHtml(DiagramTheme.parse("dark")), { waitUntil: "load" });
  const loaded = await assignStrictSvg(page, svg);
  await resizeSvgCapture(page, true, "officialFallback");
  const result = await page.evaluate(() => {
    const element = document.querySelector("#diagram svg") as SVGSVGElement,
      diagram = document.getElementById("diagram") as HTMLElement;
    return {
      outerHTML: element.outerHTML,
      width: element.getAttribute("width"),
      height: element.getAttribute("height"),
      diagramStyleWidth: diagram.style.width,
      diagramStyleHeight: diagram.style.height,
    };
  });
  expect(loaded.assignedSvgSerialization).toBe(result.outerHTML);
  expect(result.width).toBe("160");
  expect(result.height).toBe("80");
  expect(result.diagramStyleWidth).toBe("");
  expect(result.diagramStyleHeight).toBe("");
}

interface PaintProjectionScoreCase {
  title: string;
  label: string;
  pngPath: (fixture: PaintProjectionFixture) => string;
  passes: boolean;
}

const paintProjectionScoreCases: readonly PaintProjectionScoreCase[] = [
  {
    title: "keeps the color-only candidate exact while changing RGB and preserving SVG bytes",
    label: "color-only",
    pngPath: (fixture) => fixture.input.candidatePngPath,
    passes: true,
  },
  {
    title: "rejects a candidate with a missing label",
    label: "missing-label",
    pngPath: (fixture) => fixture.missingLabelPngPath,
    passes: false,
  },
  {
    title: "rejects a candidate with a missing edge",
    label: "missing-edge",
    pngPath: (fixture) => fixture.missingEdgePngPath,
    passes: false,
  },
];

test.describe("paint projection evaluates actual candidate pixels", () => {
  let root: string | undefined;
  let observation: PaintProjectionObservation | undefined;
  let fixturePage: PageHandle | undefined;
  let pendingScore: ReturnType<typeof scoreNativeFramePaintProjection> | undefined;
  let pendingProjection: ReturnType<typeof rasterizePaintProjectedReferenceBatch> | undefined;

  test.beforeAll(async ({ browser }) => {
    const fixtureRoot = fs.realpathSync(
      fs.mkdtempSync(path.join(os.tmpdir(), "krr-paint-projection-")),
    );
    root = fixtureRoot;
    fixturePage = await browser.newPage({
      viewport: { width: 1520, height: 845 },
      deviceScaleFactor: 1,
    });
    const fixture = await createPaintProjectionFixture(fixtureRoot, fixturePage),
      [projectedResult, neutralResult] = await Promise.allSettled([
        rasterizePaintProjectedReferenceBatch(
          [fixture.input],
          path.join(fixtureRoot, "projected"),
          "dark",
        ),
        rasterizeNeutralSvgBatch(
          [fixture.neutralOfficial, fixture.neutralCandidate],
          path.join(fixtureRoot, "neutral"),
          "dark",
        ),
      ] as const);
    if (projectedResult.status === "rejected" && neutralResult.status === "rejected") {
      throw new AggregateError(
        [projectedResult.reason, neutralResult.reason],
        "Paint projection raster batches failed",
      );
    }
    if (projectedResult.status === "rejected") throw projectedResult.reason;
    if (neutralResult.status === "rejected") throw neutralResult.reason;
    const projected = projectedResult.value,
      neutral = neutralResult.value,
      magick = new MagickOps(path.join(fixtureRoot, "magick"), null, "dark"),
      projectedRecord = projected.records[0],
      neutralOfficial = neutral.records.find((record) => record.role === "official"),
      neutralCandidate = neutral.records.find((record) => record.role === "candidate");
    if (
      projectedRecord === undefined ||
      neutralOfficial === undefined ||
      neutralCandidate === undefined
    ) {
      throw new Error("Paint projection fixture did not produce every expected raster");
    }
    observation = {
      fixture,
      projectedBrowser: {
        path: projected.browserExecutablePath,
        sha256: projected.browserExecutableSha256,
      },
      neutralBrowser: {
        path: neutral.browserExecutablePath,
        sha256: neutral.browserExecutableSha256,
      },
      projectedReferencePngPath: projectedRecord.projectedReferencePngPath,
      neutralOfficialPngPath: neutralOfficial.neutralPngPath,
      neutralCandidatePngPath: neutralCandidate.neutralPngPath,
      magick,
      projectedDirectory: path.join(fixtureRoot, "projected"),
      neutralDirectory: path.join(fixtureRoot, "neutral"),
    };
  });

  test("raster batches use the launched Chromium executable", async () => {
    const { projectedBrowser, neutralBrowser } = requirePaintProjectionObservation(observation);
    const identityServer = await chromium.launchServer({ headless: true });
    try {
      const spawnedExecutable = identityServer.process().spawnfile;
      if (spawnedExecutable === undefined || !path.isAbsolute(spawnedExecutable)) {
        throw new Error("Launched Chromium process executable path is unavailable");
      }
      const actualExecutable = fs.realpathSync(spawnedExecutable);
      const actualSha256 = fileSha256(actualExecutable);
      expect(projectedBrowser.path).toBe(actualExecutable);
      expect(neutralBrowser.path).toBe(actualExecutable);
      expect(projectedBrowser.sha256).toBe(actualSha256);
      expect(neutralBrowser.sha256).toBe(actualSha256);
    } finally {
      await identityServer.close();
    }
  });

  test.afterAll(async () => {
    try {
      await pendingScore;
      await Promise.allSettled(pendingProjection === undefined ? [] : [pendingProjection]);
      if (observation !== undefined) {
        expect(observation.fixture.input.candidateSvgSha256).toBe(
          fileSha256(observation.fixture.input.candidateSvgPath),
        );
      }
    } finally {
      try {
        await fixturePage?.close();
      } finally {
        if (root !== undefined) fs.rmSync(root, { recursive: true, force: true });
      }
    }
  });

  for (const item of paintProjectionScoreCases) {
    test(item.title, () => {
      const result = requirePaintProjectionObservation(observation);
      const score = result.magick.comparePaintProjectedImages(
        result.projectedReferencePngPath,
        item.pngPath(result.fixture),
        result.projectedDirectory,
        item.label,
      ).score;
      if (item.passes) {
        expect(score).toBe(100);
        expect(
          result.magick.compareNormalizedError(
            "RMSE",
            result.fixture.input.officialPngPath,
            result.fixture.input.candidatePngPath,
          ),
        ).toBeGreaterThan(0);
      } else {
        expect(score).toBeLessThan(99);
      }
    });
  }

  test("keeps the neutral geometry raster exact", () => {
    const result = requirePaintProjectionObservation(observation);
    expect(
      result.magick.compareGeometryImages(
        result.neutralOfficialPngPath,
        result.neutralCandidatePngPath,
        result.neutralDirectory,
        result.fixture.input.slug,
      ).fullCanvasScore,
    ).toBe(100);
  });

  test("parallel paint projection preserves input order and singleton PNG bytes", async () => {
    const current = requirePaintProjectionObservation(observation);
    const output = path.join(path.dirname(current.projectedDirectory), "parallel-order");
    const inputs = ["parallel-first", "parallel-second"].map((slug) =>
      projectionOutput(current.fixture.input, output, slug),
    );
    pendingProjection = rasterizePaintProjectedReferenceBatch(inputs, output, "dark");
    const result = await pendingProjection;
    expect(result.records.map((record) => record.slug)).toEqual(inputs.map((input) => input.slug));
    const singleton = fs.readFileSync(current.projectedReferencePngPath);
    for (const record of result.records) {
      expect(fs.readFileSync(record.projectedReferencePngPath)).toEqual(singleton);
    }
  });

  test("parallel paint projection drains the successful input before rejecting", async () => {
    const current = requirePaintProjectionObservation(observation);
    const root = path.dirname(current.projectedDirectory);
    const output = path.join(root, "parallel-drain");
    const invalid = invalidProjectionInput(root, output, "invalid-drain");
    const valid = projectionOutput(current.fixture.input, output, "valid-drain");
    pendingProjection = rasterizePaintProjectedReferenceBatch([invalid, valid], output, "dark");
    await expect(pendingProjection).rejects.toThrow(
      "Paint projection cannot map an SVG reference ID",
    );
    expect(fs.readFileSync(valid.outputPngPath)).toEqual(
      fs.readFileSync(current.projectedReferencePngPath),
    );
  });

  test("parallel paint projection preserves both input failures", async () => {
    const current = requirePaintProjectionObservation(observation);
    const root = path.dirname(current.projectedDirectory);
    const output = path.join(root, "parallel-errors");
    const inputs = ["invalid-first", "invalid-second"].map((slug) =>
      invalidProjectionInput(root, output, slug),
    );
    pendingProjection = rasterizePaintProjectedReferenceBatch(inputs, output, "dark");
    const error: unknown = await pendingProjection.catch((reason: unknown) => reason);
    expect(error).toBeInstanceOf(AggregateError);
    if (!(error instanceof AggregateError)) throw new Error("Expected both projection errors");
    expect(error.errors).toHaveLength(inputs.length);
    for (const reason of error.errors) {
      expect(String(reason)).toContain("Paint projection cannot map an SVG reference ID");
    }
  });
  test("component scorer forwards frame PNG and preserves paint shape controls", async () => {
    const currentObservation = requirePaintProjectionObservation(observation);
    const fixtureRoot = path.dirname(currentObservation.projectedDirectory);
    const bridgeRoot = path.join(fixtureRoot, "native-shape-bridge");
    fs.mkdirSync(bridgeRoot, { recursive: true, mode: 0o700 });
    const bridge = createNativeShapeBridgeFixture(currentObservation.fixture);
    pendingScore = scoreNativeFramePaintProjection(
      bridge.pairs,
      bridge.evidence,
      bridgeRoot,
      "dark",
      new MagickOps(path.join(fixtureRoot, "bridge-magick"), null, "dark"),
    );
    const result = await pendingScore;
    expect([...result.scores.keys()]).toEqual([...NATIVE_FRAME_TARGETS]);
    for (const [slug, score] of result.scores) {
      if (bridge.alteredPngs.has(slug)) expect(score.score, slug).toBeLessThan(99);
      else expect(score.score, slug).toBe(100);
    }
  });
});

function createNativeShapeBridgeFixture(fixture: PaintProjectionFixture): {
  evidence: NativeFrameScoreInput;
  pairs: ReferencePair[];
  alteredPngs: ReadonlyMap<string, string>;
} {
  const svgPath = fixture.input.candidateSvgPath;
  const sourcePngPath = fixture.input.candidatePngPath;
  const alteredPngs = new Map<string, string>([
    [NATIVE_FRAME_TARGETS[1], fixture.missingLabelPngPath],
    [NATIVE_FRAME_TARGETS[2], fixture.missingEdgePngPath],
  ]);
  const rows = NATIVE_FRAME_TARGETS.map((slug) => {
    const png = alteredPngs.get(slug) ?? sourcePngPath;
    return {
      slug,
      inputSvg: { path: svgPath, sha256: fixture.input.candidateSvgSha256 },
      sourcePng: { path: sourcePngPath, sha256: fixture.input.candidatePngSha256 },
      png: { path: png, sha256: fileSha256(png) },
    };
  });
  return {
    alteredPngs,
    evidence: {
      language: "en",
      rows,
    },
    pairs: NATIVE_FRAME_TARGETS.map((slug) => ({
      slug,
      officialPath: fixture.input.officialPngPath,
      katanaPath: fixture.input.candidatePngPath,
      officialSvgPath: fixture.input.officialSvgPath,
      katanaSvgPath: svgPath,
    })),
  };
}

interface PaintProjectionObservation {
  fixture: PaintProjectionFixture;
  projectedBrowser: { path: string; sha256: string };
  neutralBrowser: { path: string; sha256: string };
  projectedReferencePngPath: string;
  neutralOfficialPngPath: string;
  neutralCandidatePngPath: string;
  magick: MagickOps;
  projectedDirectory: string;
  neutralDirectory: string;
}

function requirePaintProjectionObservation(
  observation: PaintProjectionObservation | undefined,
): PaintProjectionObservation {
  if (observation === undefined) throw new Error("Paint projection fixture was not initialized");
  return observation;
}

function projectionOutput(
  input: PaintProjectedReferenceInput,
  output: string,
  slug: string,
): PaintProjectedReferenceInput {
  return {
    ...input,
    slug,
    outputSvgPath: path.join(output, `${slug}-reference.svg`),
    outputPngPath: path.join(output, `${slug}-reference.png`),
  };
}

function invalidProjectionInput(root: string, output: string, slug: string) {
  const source = path.join(root, `${slug}-source`);
  fs.mkdirSync(source, { mode: 0o700 });
  const input = createPaintProjectionInput(
    source,
    paintProjectionSvgWithIds(["official-root", "target-a", "target-b"], "#444444"),
    paintProjectionSvgWithIds(["candidate-root", "shared", "shared"], "#4682d8"),
  );
  return projectionOutput(input, output, slug);
}

const paintProjectionIdMapCases = [
  {
    name: "same mapping",
    candidateIds: ["candidate-root", "shared", "shared"] as const,
    officialIds: ["official-root", "target-shared", "target-shared"] as const,
    rejected: false,
  },
  {
    name: "source maps to different targets",
    candidateIds: ["candidate-root", "shared", "shared"] as const,
    officialIds: ["official-root", "target-a", "target-b"] as const,
    rejected: true,
  },
  {
    name: "targets map from different sources",
    candidateIds: ["candidate-root", "source-a", "source-b"] as const,
    officialIds: ["official-root", "target-shared", "target-shared"] as const,
    rejected: true,
  },
];

for (const item of paintProjectionIdMapCases) {
  test(`paint projection allows repeated IDs only for one-to-one repeated mappings: ${item.name}`, async () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "krr-paint-id-map-"));
    try {
      const input = createPaintProjectionInput(
        root,
        paintProjectionSvgWithIds(item.officialIds, "#444444"),
        paintProjectionSvgWithIds(item.candidateIds, "#4682d8"),
      );
      const run = rasterizePaintProjectedReferenceBatch(
        [input],
        path.join(root, "projected"),
        "dark",
      );
      if (item.rejected) {
        await expect(run).rejects.toThrow("Paint projection cannot map an SVG reference ID");
      } else {
        await expect(run).resolves.toMatchObject({ records: [{ slug: input.slug }] });
      }
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });
}

interface PaintProjectionFixture {
  input: PaintProjectedReferenceInput;
  neutralOfficial: NeutralRasterInput;
  neutralCandidate: NeutralRasterInput;
  missingLabelPngPath: string;
  missingEdgePngPath: string;
}

async function createPaintProjectionFixture(
  root: string,
  page: PageHandle,
): Promise<PaintProjectionFixture> {
  const officialSvg = paintProjectionSvg("#444444", "#222222"),
    candidateSvg = paintProjectionSvg("#4682d8", "#e8edf4"),
    paths = paintProjectionPaths(root),
    screenshots = await renderPaintProjectionFixture(
      officialSvg,
      candidateSvg,
      paths.officialPngPath,
      paths.candidatePngPath,
      paths.missingLabelPngPath,
      paths.missingEdgePngPath,
      page,
    );
  fs.writeFileSync(paths.officialSvgPath, officialSvg, { flag: "wx" });
  fs.writeFileSync(paths.candidateSvgPath, candidateSvg, { flag: "wx" });
  return projectionFixture(paths, officialSvg, candidateSvg, screenshots);
}

function createPaintProjectionInput(
  root: string,
  officialSvg: string,
  candidateSvg: string,
): PaintProjectedReferenceInput {
  const paths = paintProjectionPaths(root),
    png = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
      "base64",
    );
  for (const outputPath of [
    paths.officialPngPath,
    paths.candidatePngPath,
    paths.missingLabelPngPath,
    paths.missingEdgePngPath,
  ])
    fs.writeFileSync(outputPath, png, { flag: "wx" });
  fs.writeFileSync(paths.officialSvgPath, officialSvg, { flag: "wx" });
  fs.writeFileSync(paths.candidateSvgPath, candidateSvg, { flag: "wx" });
  return projectionFixture(paths, officialSvg, candidateSvg, {
    officialPngSha256: fileSha256(paths.officialPngPath),
    candidatePngSha256: fileSha256(paths.candidatePngPath),
  }).input;
}

function paintProjectionSvg(fill: string, text: string): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="160" height="80" viewBox="0 0 160 80"><rect x="4" y="4" width="152" height="72" rx="4" fill="${fill}" stroke="${fill}"/><line x1="20" y1="20" x2="140" y2="60" stroke="${text}" stroke-width="3"/><text x="10" y="45" fill="${text}" font-family="Arial, sans-serif" font-size="18">DELETE LABEL TEXT</text></svg>`;
}

function paintProjectionSvgWithIds(ids: readonly [string, string, string], fill: string): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" id="${ids[0]}" width="160" height="80" viewBox="0 0 160 80"><g id="${ids[1]}" fill="${fill}"><rect id="${ids[2]}" x="4" y="4" width="152" height="72" fill="${fill}"/><text x="10" y="45" fill="#222" font-family="Arial, sans-serif" font-size="18">ID MAP</text></g></svg>`;
}

function paintProjectionPaths(root: string) {
  const slug = "08-04-c4-component";
  return {
    slug,
    officialSvgPath: path.join(root, "official.svg"),
    candidateSvgPath: path.join(root, "candidate.svg"),
    officialPngPath: path.join(root, "official.png"),
    candidatePngPath: path.join(root, "candidate.png"),
    missingLabelPngPath: path.join(root, "candidate-missing-label.png"),
    missingEdgePngPath: path.join(root, "candidate-missing-edge.png"),
  };
}

async function renderPaintProjectionFixture(
  officialSvg: string,
  candidateSvg: string,
  officialPngPath: string,
  candidatePngPath: string,
  missingLabelPngPath: string,
  missingEdgePngPath: string,
  page: PageHandle,
) {
  const variants = [
    { svg: officialSvg, outputPath: officialPngPath, removeElement: null },
    { svg: candidateSvg, outputPath: candidatePngPath, removeElement: null },
    { svg: candidateSvg, outputPath: missingLabelPngPath, removeElement: "text" },
    { svg: candidateSvg, outputPath: missingEdgePngPath, removeElement: "line" },
  ] as const;
  for (const variant of variants) {
    await renderProjectionPng(page, variant.svg, variant.outputPath, variant.removeElement);
  }
  return {
    officialPngSha256: fileSha256(officialPngPath),
    candidatePngSha256: fileSha256(candidatePngPath),
  };
}

async function renderProjectionPng(
  page: PageHandle,
  svg: string,
  outputPath: string,
  removeElement: "text" | "line" | null,
) {
  await page.setContent(rasterCaptureHtml(DiagramTheme.parse("dark")), { waitUntil: "load" });
  await assignStrictSvg(page, svg);
  await resizeSvgCapture(page, true, "strictViewBox");
  await waitForStrictSvgExternalImages(page);
  await page.evaluate(() => (document as FontReadyDocument).fonts.ready);
  if (removeElement !== null) {
    await page.evaluate((selector: "text" | "line") => {
      const element = document.querySelector(`#diagram svg ${selector}`);
      if (element === null) throw new Error(`Fixture SVG ${selector} is missing`);
      element.remove();
    }, removeElement);
  }
  await page.locator("#capture").screenshot({ path: outputPath, omitBackground: false });
}

function projectionFixture(
  paths: ReturnType<typeof paintProjectionPaths>,
  officialSvg: string,
  candidateSvg: string,
  screenshots: { officialPngSha256: string; candidatePngSha256: string },
): PaintProjectionFixture {
  const officialSvgSha256 = hashText(officialSvg),
    candidateSvgSha256 = hashText(candidateSvg),
    input: PaintProjectedReferenceInput = {
      slug: paths.slug,
      officialSvgPath: paths.officialSvgPath,
      officialSvg,
      officialSvgSha256,
      officialPngPath: paths.officialPngPath,
      officialPngSha256: screenshots.officialPngSha256,
      candidateSvgPath: paths.candidateSvgPath,
      candidateSvg,
      candidateSvgSha256,
      candidatePngPath: paths.candidatePngPath,
      candidatePngSha256: screenshots.candidatePngSha256,
      outputSvgPath: path.join(
        path.dirname(paths.officialSvgPath),
        "projected",
        `${paths.slug}-reference.svg`,
      ),
      outputPngPath: path.join(
        path.dirname(paths.officialSvgPath),
        "projected",
        `${paths.slug}-reference.png`,
      ),
    };
  return {
    input,
    neutralOfficial: neutralFixture(input, "official", paths.officialSvgPath, officialSvg),
    neutralCandidate: neutralFixture(input, "candidate", paths.candidateSvgPath, candidateSvg),
    missingLabelPngPath: paths.missingLabelPngPath,
    missingEdgePngPath: paths.missingEdgePngPath,
  };
}

function neutralFixture(
  input: PaintProjectedReferenceInput,
  role: "official" | "candidate",
  svgPath: string,
  svg: string,
) {
  const sourcePngPath = role === "official" ? input.officialPngPath : input.candidatePngPath,
    sourcePngSha256 = role === "official" ? input.officialPngSha256 : input.candidatePngSha256;
  return {
    slug: input.slug,
    role,
    svgPath,
    svg,
    svgSha256: role === "official" ? input.officialSvgSha256 : input.candidateSvgSha256,
    sourcePngPath,
    sourcePngSha256,
    outputSvgPath: path.join(
      path.dirname(input.officialSvgPath),
      "neutral",
      `${role}-${input.slug}.svg`,
    ),
    outputPngPath: path.join(
      path.dirname(input.officialSvgPath),
      "neutral",
      `${role}-${input.slug}.png`,
    ),
  };
}

function hashText(value: string): string {
  return createHash("sha256").update(value).digest("hex");
}

test("paint projection isolates candidate font context from official rasterization", async ({
  browser,
}) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "krr-paint-font-isolation-")),
    candidatePage = await browser.newPage({
      viewport: { width: 1520, height: 845 },
      deviceScaleFactor: 1,
    });
  try {
    const input = await createFontIsolationInput(root, candidatePage, browser),
      projected = await rasterizePaintProjectedReferenceBatch(
        [input],
        input.outputDirectory,
        "dark",
      ),
      record = projected.records[0];
    if (record === undefined) throw new Error("Font isolation raster was not produced");
    const projectedSvg = fs.readFileSync(record.projectedReferenceSvgPath, "utf8");
    expect(input.candidateSvg).toContain('font-family="Courier New, monospace"');
    expect(projectedSvg).toContain('font-family="Arial, sans-serif"');
    expect(projectedSvg).not.toContain("Courier New, monospace");
    expect(record.officialCaptureViewport).toEqual({
      width: record.width,
      height: record.height,
      deviceScaleFactor: 1,
    });
    expect(record.candidateCaptureViewport.deviceScaleFactor).toBe(1);
    expect(record.officialPaintVisibilitySha256).toBe(record.paintVisibilitySha256);
    expect(record.projectedReferencePngSha256).toBe(input.officialPngSha256);
    expect(fs.readFileSync(record.projectedReferencePngPath)).toEqual(
      fs.readFileSync(input.officialPngPath),
    );
  } finally {
    await candidatePage.close();
    fs.rmSync(root, { recursive: true, force: true });
  }
});

interface FontIsolationInput extends PaintProjectedReferenceInput {
  outputDirectory: string;
}

async function createFontIsolationInput(
  root: string,
  candidatePage: PageHandle,
  browser: import("playwright").Browser,
): Promise<FontIsolationInput> {
  const slug = "paint-font-isolation",
    officialSvg = paintProjectionSvg("#444444", "#222222").replace(
      "DELETE LABEL TEXT",
      "OFFICIAL FONT TEXT",
    ),
    candidateSvg = paintProjectionSvg("#444444", "#222222")
      .replace("Arial, sans-serif", "Courier New, monospace")
      .replace("DELETE LABEL TEXT", "CANDIDATE FONT TEXT"),
    officialSvgPath = path.join(root, "official.svg"),
    candidateSvgPath = path.join(root, "candidate.svg"),
    officialPngPath = path.join(root, "official.png"),
    candidatePngPath = path.join(root, "candidate.png"),
    outputDirectory = path.join(root, "projected");
  fs.writeFileSync(officialSvgPath, officialSvg, { flag: "wx" });
  fs.writeFileSync(candidateSvgPath, candidateSvg, { flag: "wx" });
  await renderProjectionPng(candidatePage, candidateSvg, candidatePngPath, null);
  await renderFreshOfficialPng(browser, officialSvg, officialPngPath);
  return {
    slug,
    officialSvgPath,
    officialSvg,
    officialSvgSha256: fileSha256(officialSvgPath),
    officialPngPath,
    officialPngSha256: fileSha256(officialPngPath),
    candidateSvgPath,
    candidateSvg,
    candidateSvgSha256: fileSha256(candidateSvgPath),
    candidatePngPath,
    candidatePngSha256: fileSha256(candidatePngPath),
    outputSvgPath: path.join(outputDirectory, `${slug}-reference.svg`),
    outputPngPath: path.join(outputDirectory, `${slug}-reference.png`),
    outputDirectory,
  };
}

async function renderFreshOfficialPng(
  browser: import("playwright").Browser,
  officialSvg: string,
  outputPath: string,
) {
  const page = await browser.newPage({
    viewport: { width: 1520, height: 845 },
    deviceScaleFactor: 1,
  });
  try {
    await page.setContent(rasterCaptureHtml(DiagramTheme.parse("dark")), { waitUntil: "load" });
    await prepareStrictSvgCapture(page, officialSvg);
    await assignStrictSvg(page, officialSvg);
    await resizeSvgCapture(page, true, "strictViewBox");
    await waitForStrictSvgExternalImages(page);
    await page.evaluate(() => (document as FontReadyDocument).fonts.ready);
    await page.locator("#capture").screenshot({ path: outputPath, omitBackground: false });
  } finally {
    await page.close();
  }
}
