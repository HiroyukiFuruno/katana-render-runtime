import { describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { MagickOps } from "../mermaid/reference_image_ops";
import { DrawioReferenceScores } from "./reference-score";

const identical = {
  canvasRmseScore: 100,
  canvasMaeScore: 100,
  contentRmseScore: 100,
  contentMaeScore: 100,
  contentPhashScore: 100,
  rawDimensionScore: 100,
};

describe("Draw.io native image score", () => {
  test("a matching perceptual hash cannot mask changed paint", () => {
    expect(
      DrawioReferenceScores.visualRecognition({
        ...identical,
        canvasMaeScore: 53.1054,
        contentMaeScore: 39.3104,
      }),
    ).toBe(39.3104);
  });

  test("content normalization cannot hide a canvas or dimension mismatch", () => {
    expect(DrawioReferenceScores.visualRecognition({ ...identical, canvasMaeScore: 98 })).toBe(98);
    expect(DrawioReferenceScores.visualRecognition({ ...identical, rawDimensionScore: 98 })).toBe(
      98,
    );
    expect(DrawioReferenceScores.visualRecognition(identical)).toBe(100);
  });

  test("raw comparison preserves exact pixels and symmetric dimensions", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "drawio-raw-score-"));
    try {
      const official = path.join(root, "official.png");
      const same = path.join(root, "same.png");
      const oversized = path.join(root, "oversized.png");
      execFileSync("magick", ["-size", "2x2", "xc:#ffffff", official]);
      fs.copyFileSync(official, same);
      execFileSync("magick", ["-size", "3x2", "xc:#ff0000", oversized]);
      const magick = new MagickOps(root, null, "dark");
      const exact = magick.compareDrawioRawImages(official, same, root, "exact");
      const larger = magick.compareDrawioRawImages(official, oversized, root, "larger");
      expect(exact.canvasMaeScore).toBe(100);
      expect(exact.contentMaeScore).toBe(100);
      expect(exact.dimensionScore).toBe(100);
      expect(larger.dimensionScore).toBeCloseTo(200 / 3, 8);
      expect(larger.canvasMaeScore).toBeLessThan(100);
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });

  test("a missing one-pixel-wide line is not treated as empty foreground", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "drawio-raw-line-"));
    try {
      const official = path.join(root, "official.png");
      const missing = path.join(root, "missing.png");
      execFileSync("magick", [
        "-size",
        "100x100",
        "xc:#1e1e1e",
        "-stroke",
        "#ffffff",
        "-draw",
        "line 50,50 50,60",
        official,
      ]);
      execFileSync("magick", ["-size", "100x100", "xc:#1e1e1e", missing]);
      const score = new MagickOps(root, null, "dark").compareDrawioRawImages(
        official,
        missing,
        root,
        "missing-line",
      );
      expect(score.canvasMaeScore).toBeGreaterThan(99);
      expect(score.contentMaeScore).toBeLessThan(99);
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });
});
