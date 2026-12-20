export const STRICT_CLI_CONSTRUCTOR = `class MermaidDiagramUpdate {
  constructor(options: CliParsedOptions) {
    this.options = options;
    this.markdownAssets = new MarkdownReferenceAssets(options.outputDir, options.markdownOutputDir);
    this.skippedReport = new SkippedFixtureReport(options.outputDir);
  }
}`;

export const STRICT_CLI_RUN = `class MermaidDiagramUpdate {
  async run() {
    this.validate();
    this.prepareOutputDirs();
    const fixtures = new FixtureRepository(this.options.fixturesDir).list();
    if (this.options.referenceMode === "strictVendorOriginal" && this.options.rasterSession === undefined) {
      if (!this.options.rasterSessionConfigPath || !this.options.rasterSessionConfigSha256)
        throw new Error("Strict official raster producer requires external session config path and SHA");
      this.options.rasterSession = RasterProductionSession.fromPinnedConfig(
        this.options.rasterSessionConfigPath, this.options.rasterSessionConfigSha256,
      );
    }
    const renderer = new OfficialMermaidRenderer(this.options);
    const writer = new MarkdownReferenceWriter(this.options.markdownOutputDir);
    await this.renderAll(renderer, writer, fixtures);
    this.skippedReport.write();
    this.assertRendered(fixtures);
  }
}`;

export const STRICT_CONTEXT_SELECTION_PREFIX = `
for (const binding of officialStrictConsumerRoute) {
  const source = readUnusedPhysicalSource(root, binding.sourcePath),
    previous = raw.get(binding.sourcePath);
  if (previous && previous.sha256 !== source.sha256)
    throw new Error("changed official strict owned input");
  raw.set(binding.sourcePath, source);
}
const programs = inspectOfficialStrictPrograms(raw);
`;

export const STRICT_CLI_ENTRY = `if (import.meta.main)
  new MermaidDiagramUpdate(CliOptions.parse(process.argv.slice(2))).run().catch((error: Error) => {
    console.error(error.message);
    process.exit(1);
  });`;

export const STRICT_CLI_RESULT_PREDECESSORS = `
const fixturesDir = path.resolve(CliOptions.get(argv, "--fixtures", "tests/fixtures/mermaid/en"));
const outputDir = path.resolve(CliOptions.get(argv, "--output", path.join(fixturesDir, "official")));
const mode = referenceMode(CliOptions.get(argv, "--reference-mode", "strictVendorOriginal"));
const referenceScope = CliOptions.get(argv, "--reference-scope", "formal");
if (referenceScope !== "formal" && referenceScope !== "diagnostic") {
  throw new Error(\`Unsupported reference scope: \${referenceScope}\`);
}
assertReferenceScope(mode, referenceScope);
`;

export const STRICT_CLI_RESULT_KEYS = [
  "fixturesDir",
  "outputDir",
  "markdownOutputDir",
  "...assetInputs",
  "writeMarkdown",
  "skipErrors",
  "referenceMode",
  "referenceScope",
  "theme",
  "rasterSessionConfigPath",
  "rasterSessionConfigSha256",
];
