import { describe, setDefaultTimeout } from "bun:test";
import { contractAggregateCache } from "./contract-aggregate-cache";
import { contractArtifactRegistry } from "./contract-artifact-registry";
import { contractAssetCommands } from "./contract-asset-commands";
import { contractBiomeContext } from "./contract-biome-context";
import { contractClassicCommands } from "./contract-classic-commands";
import { contractClassicReaders } from "./contract-classic-readers";
import { contractCollectorEdges } from "./contract-collector-edges";
import { contractCompilerCallers } from "./contract-compiler-callers";
import { contractCompilerQuery } from "./contract-compiler-query";
import { contractCompilerResolver } from "./contract-compiler-resolver";
import { contractCompressor } from "./contract-compressor";
import { contractCoverageCache } from "./contract-coverage-cache";
import { contractCoverageCombined } from "./contract-coverage-combined";
import { contractCoverageLeaves } from "./contract-coverage-leaves";
import { contractCoverageOrder } from "./contract-coverage-order";
import { contractFactsCallMutations } from "./contract-facts-call-mutations";
import { contractFactsPositions } from "./contract-facts-positions";
import { contractFontProbe } from "./contract-font-probe";
import { contractImportEquals } from "./contract-import-equals";
import { contractJavascriptScope } from "./contract-javascript-scope";
import { contractJustImports } from "./contract-just-imports";
import { contractMacosBrowser } from "./contract-macos-browser";
import { contractMathjaxPin } from "./contract-mathjax-pin";
import { contractMermaidCommands } from "./contract-mermaid-commands";
import { contractMetadataReaders } from "./contract-metadata-readers";
import { contractModuleResolution } from "./contract-module-resolution";
import { contractMoonCache } from "./contract-moon-cache";
import { contractMoonCli } from "./contract-moon-cli";
import { contractMoonIdentity } from "./contract-moon-identity";
import { contractMoonInputs } from "./contract-moon-inputs";
import { contractMoonPrerequisites } from "./contract-moon-prerequisites";
import { contractMoonQuality } from "./contract-moon-quality";
import { contractNativeEntry } from "./contract-native-entry";
import { contractNativeFixtures } from "./contract-native-fixtures";
import { contractNativeMutations } from "./contract-native-mutations";
import { contractNativeReceipt } from "./contract-native-receipt";
import { contractNodeEval } from "./contract-node-eval";
import { contractOwnedScope } from "./contract-owned-scope";
import { contractOwnedSources } from "./contract-owned-sources";
import { contractPlaywright } from "./contract-playwright";
import { contractPolicy } from "./contract-policy";
import { contractProcessApi } from "./contract-process-api";
import { contractRoutes } from "./contract-routes";
import { contractRtkCommands } from "./contract-rtk-commands";
import { contractRustRegistration } from "./contract-rust-registration";
import { contractScratchImports } from "./contract-scratch-imports";
import { contractShellFixtures } from "./contract-shell-fixtures";
import { contractShellRules } from "./contract-shell-rules";
import { contractShellScope } from "./contract-shell-scope";
import { contractSpawnSpy } from "./contract-spawn-spy";
import { contractStandardEntry } from "./contract-standard-entry";
import { contractStandardProcess } from "./contract-standard-process";
import { contractStreamInputs } from "./contract-stream-inputs";
import { contractStreamUnits } from "./contract-stream-units";
import { contractTerminalReport } from "./contract-terminal-report";
// WHY: 実リポジトリの依存グラフを読むケースには、実測した処理量に応じた上限を設ける。
import { REPOSITORY_GRAPH_TEST_TIMEOUT_MS } from "./contract-timeout";
import { contractUnresolved } from "./contract-unresolved";
import { contractVerifiedCallers } from "./contract-verified-callers";
import { contractWorkerCalls } from "./contract-worker-calls";

setDefaultTimeout(REPOSITORY_GRAPH_TEST_TIMEOUT_MS);
contractRoutes();
contractMathjaxPin();
contractShellRules();
describe("finite Rust host and MathJax evidence registration", () => {
  contractRustRegistration();
});
describe("fixed native artifact and Python collector bindings", () => {
  contractArtifactRegistry();
  contractClassicCommands();
  contractAssetCommands();
  contractClassicReaders();
  contractMetadataReaders();
  contractFactsPositions();
  contractFactsCallMutations();
  contractVerifiedCallers();
  contractWorkerCalls();
  contractCollectorEdges();
});
describe("HTML validation code ownership contract", () => {
  contractOwnedSources();
  contractOwnedScope();
});
describe("managed module resolution and process signatures", () => {
  contractModuleResolution();
});
describe("static Node eval child dependencies", () => {
  contractNodeEval();
});
contractUnresolved();
describe("Moon cheap static prerequisite for Cargo analysis", () => {
  contractMoonPrerequisites();
});
describe("fixed moon quality graph and managed language scopes", () => {
  contractMoonQuality();
  contractMoonIdentity();
  contractMoonInputs();
  contractShellFixtures();
  contractShellScope();
});
describe("closed process API references", () => {
  contractProcessApi();
});
describe("import-equals dependencies and Bun namespace boundaries", () => {
  contractImportEquals();
});
describe("reviewed native stream unit executable registry", () => {
  contractStreamUnits();
  contractStreamInputs();
});
describe("reviewed Mermaid CLI source route and runtime compressor unit", () => {
  contractMermaidCommands();
  contractCompressor();
});
describe("reviewed Chrome font identity probe process route", () => {
  contractFontProbe();
});
describe("auxiliary JavaScript type scope", () => {
  contractJavascriptScope();
});
contractCoverageCombined();
contractCoverageLeaves();
contractCoverageOrder();
contractCoverageCache();
contractTerminalReport();
contractAggregateCache();
contractNativeReceipt();
contractMoonCache();
contractMoonCli();
contractPlaywright();
contractJustImports();
contractMacosBrowser();
contractCompilerResolver();
contractCompilerCallers();
contractBiomeContext();
contractCompilerQuery();
contractRtkCommands();
contractStandardEntry();
contractNativeFixtures();
contractNativeMutations();
contractNativeEntry();
contractSpawnSpy();
contractPolicy();
describe("finite standard gate process and scratch import bindings", () => {
  contractScratchImports();
  contractStandardProcess();
});
