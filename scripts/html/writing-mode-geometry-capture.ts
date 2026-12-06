import { randomUUID } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { chromium, type Page } from "playwright";
import { assertInputUnchanged, sha256File } from "./reference-capture";
import { verifyWritingModeEvidence, type WritingMode } from "./writing-mode-evidence";

const ROOT_ID = "vertical";
const ITEM_IDS = ["a", "b", "c", "d"] as const;
const VIEWPORT = { width: 240, height: 160, scale: 1 };
const PRODUCER =
  "renderer::backends::html_interactive::tests::feature_diagnostic::writing_mode_geometry::writes_writing_mode_geometry";

function fixture(mode: WritingMode): string {
  // 縦組みの比較では、Linux Chromeの汎用書体で縦方向の文字送りが0になる環境を避ける。
  return `<!doctype html><meta charset="utf-8"><style>
html,body{margin:0}
#vertical{writing-mode:${mode};text-orientation:upright;height:40px;padding:8px;border:1px solid;font:20px/20px IPAGothic,sans-serif}
</style><div id="vertical"><span id="a">日</span><span id="b">本</span><span id="c">語</span><span id="d">文</span></div>`;
}

function captureKrr(binary: string, fixturePath: string, reportPath: string, nonce: string) {
  const result = Bun.spawnSync([binary, "--exact", PRODUCER, "--nocapture"], {
    env: {
      ...process.env,
      KRR_HTML_FEATURE_INPUT: fixturePath,
      KRR_HTML_FEATURE_OUTPUT: reportPath,
      KRR_HTML_FEATURE_NONCE: nonce,
      KRR_HTML_FEATURE_BINARY_SHA256: sha256File(binary),
      KRR_HTML_FEATURE_WIDTH: String(VIEWPORT.width),
      KRR_HTML_FEATURE_HEIGHT: String(VIEWPORT.height),
      KRR_HTML_FEATURE_CASE: "writing-mode",
      KRR_HTML_FEATURE_EXPRESSION: "null",
      KRR_HTML_WRITING_MODE_ROOT_ID: ROOT_ID,
      KRR_HTML_WRITING_MODE_IDS: JSON.stringify(ITEM_IDS),
    },
  });
  if (result.exitCode !== 0 || !result.stdout.toString().includes("test result: ok. 1 passed")) {
    throw new Error(`Writing-mode geometry producer failed with exit ${result.exitCode}`);
  }
  return JSON.parse(fs.readFileSync(reportPath, "utf8")) as unknown;
}

async function captureChrome(page: Page, input: string) {
  await page.goto(pathToFileURL(input).href);
  await page.evaluate(() => document.fonts.ready);
  return page.evaluate(
    ({ rootId, ids }) => {
      function bounds(id: string) {
        const element = document.getElementById(id);
        if (!element) throw new Error(`Writing-mode fixture is missing ${id}`);
        const { x, y, width, height } = element.getBoundingClientRect();
        return { x, y, width, height };
      }
      return {
        root: bounds(rootId),
        elements: Object.fromEntries(ids.map((id) => [id, bounds(id)])),
      };
    },
    { rootId: ROOT_ID, ids: ITEM_IDS },
  );
}

export async function captureWritingModeEvidence(binary: string, output: string): Promise<void> {
  const binarySha256 = sha256File(binary);
  const directory = fs.mkdtempSync(path.join(output, "writing-mode-"));
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({ viewport: VIEWPORT, deviceScaleFactor: VIEWPORT.scale });
    for (const mode of ["vertical-rl", "vertical-lr"] as const) {
      await captureMode(page, binary, binarySha256, directory, mode);
    }
  } finally {
    await browser.close();
  }
}

async function captureMode(
  page: Page,
  binary: string,
  binarySha256: string,
  directory: string,
  mode: WritingMode,
) {
  const input = path.join(directory, `${mode}.html`);
  fs.writeFileSync(input, fixture(mode), { flag: "wx" });
  const inputSha256 = sha256File(input);
  const executionNonce = randomUUID();
  const report = captureKrr(
    binary,
    input,
    path.join(directory, `${mode}-krr.json`),
    executionNonce,
  );
  const chrome = await captureChrome(page, input);
  assertInputUnchanged(inputSha256, sha256File(input));
  fs.writeFileSync(path.join(directory, `${mode}-chrome.json`), JSON.stringify(chrome), {
    flag: "wx",
  });
  verifyWritingModeEvidence(report, chrome, {
    sourceSha256: inputSha256,
    binarySha256,
    currentBinarySha256: sha256File(binary),
    executionNonce,
    viewport: VIEWPORT,
    elementIds: ITEM_IDS,
    writingMode: mode,
    columnDirection: mode === "vertical-rl" ? "rtl" : "ltr",
  });
}
