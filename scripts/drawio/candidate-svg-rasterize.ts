import { execFileSync, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import {
  assertFreshDrawioOutput,
  assertMatchingDrawioSlugs,
  DRAWIO_COMPARISON_FRAME,
} from "./svg-capture";

interface Options {
  binary: string;
  fixtures: string;
  candidateSvg: string;
  official: string;
  output: string;
}

const Options = {
  read(argv: string[], flag: string): string {
    const index = argv.indexOf(flag);
    const value = index < 0 ? undefined : argv[index + 1];
    if (value === undefined || value.startsWith("--")) {
      throw new Error(`Missing value for ${flag}`);
    }
    return path.resolve(value);
  },

  parse(argv: string[]): Options {
    return {
      binary: Options.read(argv, "--binary"),
      fixtures: Options.read(argv, "--fixtures"),
      candidateSvg: Options.read(argv, "--candidate-svg"),
      official: Options.read(argv, "--official"),
      output: Options.read(argv, "--output"),
    };
  },
};

class CandidateSvgRasterizer {
  constructor(private readonly options: Options) {}

  run() {
    const fixtureSlugs = this.slugs(this.options.fixtures, ".drawio");
    const officialSvgSlugs = this.slugs(this.options.official, ".svg");
    const officialPngSlugs = this.slugs(this.options.official, ".png");
    assertMatchingDrawioSlugs(
      fixtureSlugs,
      this.slugs(this.options.candidateSvg, ".svg"),
      officialSvgSlugs,
      officialPngSlugs,
    );
    assertFreshDrawioOutput(this.options.output);
    fs.mkdirSync(this.options.output);
    const rawOutput = path.join(this.options.output, ".native-raw");
    for (const slug of fixtureSlugs) {
      const input = path.join(this.options.candidateSvg, `${slug}.svg`);
      // Keep the candidate SVG byte-for-byte intact; only the PNG is produced by KRR.
      fs.copyFileSync(
        input,
        path.join(this.options.output, `${slug}.svg`),
        fs.constants.COPYFILE_EXCL,
      );
    }
    const result = spawnSync(
      this.options.binary,
      ["drawio", "rasterize", "--input", this.options.output, "--output", rawOutput],
      { stdio: "inherit" },
    );
    if (result.error !== undefined) {
      throw new Error(`Failed to execute KRR Draw.io rasterizer: ${result.error.message}`);
    }
    if (result.status !== 0) {
      throw new Error(`KRR Draw.io rasterizer failed (exit ${result.status})`);
    }
    this.assertExactSlugs(fixtureSlugs, this.slugs(rawOutput, ".png"), "native PNG");
    for (const slug of fixtureSlugs) {
      const rawPng = path.join(rawOutput, `${slug}.png`);
      const output = path.join(this.options.output, `${slug}.png`);
      // Official Draw.io capture has a constant 12px dark frame. Add only that
      // frame for scoring; the unmodified KRR PNG remains in .native-raw.
      frameNativePng(rawPng, output);
    }
    assertMatchingDrawioSlugs(
      fixtureSlugs,
      this.slugs(this.options.output, ".svg"),
      officialSvgSlugs,
      this.slugs(this.options.output, ".png"),
    );
  }

  private slugs(directory: string, extension: string): string[] {
    return fs
      .readdirSync(directory, { withFileTypes: true })
      .filter((entry) => entry.isFile() && entry.name.endsWith(extension))
      .map((entry) => entry.name.slice(0, -extension.length))
      .sort();
  }

  private assertExactSlugs(expected: string[], actual: string[], role: string): void {
    if (JSON.stringify(expected) !== JSON.stringify(actual)) {
      throw new Error(`${role} inventory does not match Draw.io fixtures`);
    }
  }
}

export function frameNativePng(rawPng: string, output: string): void {
  const { padding, background } = DRAWIO_COMPARISON_FRAME;
  execFileSync(
    "magick",
    [
      rawPng,
      "-background",
      background,
      "-alpha",
      "remove",
      "-alpha",
      "off",
      "-bordercolor",
      background,
      "-border",
      `${padding}x${padding}`,
      output,
    ],
    { stdio: "inherit" },
  );
}

function main() {
  const argv = process.argv.slice(2);
  const assertOutputIndex = argv.indexOf("--assert-output");
  if (assertOutputIndex >= 0) {
    const output = argv[assertOutputIndex + 1];
    if (
      assertOutputIndex !== 0 ||
      argv.length !== 2 ||
      output === undefined ||
      output.startsWith("--")
    ) {
      throw new Error("Invalid arguments for --assert-output");
    }
    assertFreshDrawioOutput(path.resolve(output));
    return;
  }
  new CandidateSvgRasterizer(Options.parse(argv)).run();
}

if (import.meta.main) main();
