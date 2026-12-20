export const STRICT_CLI_THIS_MEMBERS = new Set([
  "options",
  "markdownAssets",
  "skippedReport",
  "renderedCount",
  "validate",
  "prepareOutputDirs",
  "renderAll",
  "assertRendered",
  "renderFixtures",
  "renderFixture",
  "renderOptionalFixture",
  "renderRequiredFixture",
  "syncMarkdownAssets",
  "writeMarkdownReference",
]);
export const STRICT_CLI_OPTION_FIELDS = new Set([
  "fixturesDir",
  "outputDir",
  "markdownOutputDir",
  "mermaidJs",
  "mermaidZenumlJs",
  "writeMarkdown",
  "skipErrors",
  "referenceMode",
  "referenceScope",
  "theme",
  "rasterSessionConfigPath",
  "rasterSessionConfigSha256",
  "rasterSession",
]);
// 描画前に実行する2methodは、未知のreceiverへの流出と未検証の副作用を許可しない。
export const STRICT_CLI_PRE_RENDER_MEMBERS = [
  [
    "prepareOutputDirs",
    `class MermaidDiagramUpdate {
  private prepareOutputDirs() {
    if (
      this.options.referenceMode === "strictVendorOriginal" &&
      fs.existsSync(this.options.outputDir) &&
      fs.readdirSync(this.options.outputDir).length > 0
    ) {
      throw new Error("Strict official raster production requires a fresh output directory");
    }
    fs.mkdirSync(this.options.outputDir, { recursive: true });
    if (this.options.writeMarkdown) {
      this.markdownAssets.prepare();
    }
  }
}`,
  ],
  [
    "validate",
    `class MermaidDiagramUpdate {
  private validate() {
    assertReferenceScope(this.options.referenceMode, this.options.referenceScope);
    if (
      this.options.referenceMode === "strictVendorOriginal" &&
      this.options.referenceScope === "formal" &&
      this.options.skipErrors
    ) {
      throw new Error("strictVendorOriginal formal reference generation cannot use --skip-errors");
    }
    if (!fs.existsSync(this.options.mermaidJs)) {
      throw new Error(\`mermaid.min.js not found: \${this.options.mermaidJs}\`);
    }
    if (!fs.existsSync(this.options.mermaidZenumlJs)) {
      throw new Error(\`mermaid-zenuml.min.js not found: \${this.options.mermaidZenumlJs}\`);
    }
  }
}`,
  ],
] as const;
