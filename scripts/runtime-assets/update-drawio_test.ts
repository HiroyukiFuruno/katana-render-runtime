import { expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { DrawioWarExtractor } from "./drawio-war-extractor";
import { RuntimeAssetChecksum } from "./runtime-asset-common";
import { downloadOfficialDrawioLicense, drawioLicenseUrl } from "./update";

test("Draw.io WAR から 1MiB を超える viewer.min.js を展開できる", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "katana-drawio-war-"));
  try {
    const jsDir = path.join(root, "js");
    fs.mkdirSync(jsDir, { recursive: true });
    const sourceFile = path.join(jsDir, "viewer.min.js");
    fs.writeFileSync(sourceFile, `const app = "${"x".repeat(1_200_000)}";\n`, "utf8");

    const archive = path.join(root, "draw.war");
    const zipped = spawnSync("zip", ["-q", archive, "js/viewer.min.js"], {
      cwd: root,
      encoding: "utf8",
    });
    if (zipped.status !== 0) {
      throw new Error(`zip failed: ${zipped.stderr}`);
    }

    const target = path.join(root, "drawio.min.js");
    new DrawioWarExtractor().extract(archive, target);

    expect(fs.statSync(target).size).toBeGreaterThan(1024 * 1024);
    expect(RuntimeAssetChecksum.digestFile(target)).toBe(
      RuntimeAssetChecksum.digestFile(sourceFile),
    );
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("Draw.io LICENSE は公式tagから取得し、取得失敗を隠さない", async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "katana-drawio-license-"));
  try {
    const target = path.join(root, "vendor", "drawio", "LICENSE");
    fs.mkdirSync(path.dirname(target), { recursive: true });
    const requests: string[] = [];
    const fetcher = async (url: string): Promise<Response> => {
      requests.push(url);
      return new Response("official license bytes\n", { status: 200 });
    };

    await downloadOfficialDrawioLicense("32.5.5", target, fetcher);
    expect(requests).toEqual([drawioLicenseUrl("32.5.5")]);
    expect(fs.readFileSync(target, "utf8")).toBe("official license bytes\n");

    const failureTarget = path.join(root, "vendor", "drawio", "missing-license");
    const failingFetcher = async (): Promise<Response> => new Response("missing", { status: 404 });
    await expect(
      downloadOfficialDrawioLicense("32.5.5", failureTarget, failingFetcher),
    ).rejects.toThrow("Failed to fetch");
    expect(fs.existsSync(failureTarget)).toBe(false);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});
