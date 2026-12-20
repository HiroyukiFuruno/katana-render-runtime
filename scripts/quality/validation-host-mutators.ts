import type { RecipeMutation } from "./validation-classic-registration";
import { frozenNativeUnitCommand } from "./validation-native-commands";

export const hostEvidenceRecipeMutations = [
  [
    "missing host test",
    " ./scripts/runtime-bundles/runtime-rust-facts-host_test.ts",
    "",
    "runtime-asset-script-test",
  ],
  [
    "duplicate evidence test",
    " ./scripts/runtime-bundles/runtime-mathjax-audit-evidence_test.ts",
    " ./scripts/runtime-bundles/runtime-mathjax-audit-evidence_test.ts ./scripts/runtime-bundles/runtime-mathjax-audit-evidence_test.ts",
    "runtime-asset-script-test",
  ],
  [
    "missing reviewed source preflight",
    "python3 -B scripts/release/runtime_script_tool_fingerprint_inputs.py",
    "",
    "runtime-asset-script-preflight-run",
  ],
  [
    "missing host precondition",
    "bun scripts/runtime-bundles/runtime-rust-facts-host.ts verify",
    "bun scripts/runtime-bundles/runtime-rust-facts-host.ts prepare",
    "runtime-asset-script-preflight-run",
  ],
  [
    "missing classic capture regression",
    "bun test --path-ignore-patterns 'tmp/**' ./scripts/mermaid/native_classic_capture_test.ts",
    "",
    "runtime-asset-script-test",
  ],
  ...[
    "runtime-unused-classic-capture_test.ts",
    "runtime-unused-classic-binding_test.ts",
    "runtime-classic-generation_test.ts",
    "runtime-unused-semantic-adapter_test.ts",
  ].map(
    (name): RecipeMutation => [
      `missing ${name} regression`,
      ` ./scripts/runtime-bundles/${name}`,
      "",
      "runtime-asset-script-test",
    ],
  ),
  [
    "missing managed native build regression",
    "bun test --path-ignore-patterns 'tmp/**' ./scripts/mermaid/native_cli_managed_build_test.ts",
    "",
    "runtime-asset-script-test",
  ],
  [
    "missing managed native full reader regression",
    "bun test --path-ignore-patterns 'tmp/**' ./scripts/mermaid/native_cli_managed_build_reader_test.ts",
    "",
    "runtime-asset-script-test",
  ],
  [
    "missing MathJax test environment",
    "NODE_ENV=test bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts verify",
    "bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts verify",
    "runtime-asset-script-preflight-run",
  ],
  [
    "different MathJax test environment",
    "NODE_ENV=test bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts verify",
    "NODE_ENV=production bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts verify",
    "runtime-asset-script-preflight-run",
  ],
  [
    "acquisition inside consumer",
    "bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts verify",
    "bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts",
    "runtime-asset-script-preflight-run",
  ],
  [
    "missing frozen native preflight test",
    frozenNativeUnitCommand,
    "",
    "runtime-asset-script-preflight-run",
  ],
  [
    "duplicate frozen native preflight test",
    frozenNativeUnitCommand,
    `${frozenNativeUnitCommand}\n${frozenNativeUnitCommand}`,
    "runtime-asset-script-preflight-run",
  ],
  [
    "unsafe frozen native preflight arguments",
    frozenNativeUnitCommand,
    `${frozenNativeUnitCommand} ./unknown_test.ts`,
    "runtime-asset-script-preflight-run",
  ],
  [
    "frozen native preflight test is not last",
    frozenNativeUnitCommand,
    `${frozenNativeUnitCommand}\nbun test ./unknown_test.ts`,
    "runtime-asset-script-preflight-run",
  ],
  [
    "frozen native preflight test duplicated in the other lane",
    "bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-assets/svg-engine-provenance_test.ts",
    `bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-assets/svg-engine-provenance_test.ts\n${frozenNativeUnitCommand}`,
    "runtime-asset-script-other-run",
  ],
] satisfies readonly RecipeMutation[];
