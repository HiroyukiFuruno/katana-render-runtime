import { MOON_TERMINAL_SOURCES } from "./graph-moon-ci-leaves";

export const terminalSourceMutations: Array<[string, string, (source: string) => string]> = [
  [
    "preflight bypass",
    "bridge",
    (source) => source.replace("if preflight.returncode != 0:", "if False:"),
  ],
  [
    "engine failure ignored",
    "bridge",
    (source) => source.replace("if result.returncode != 0:", "if False:"),
  ],
  [
    "verifier failure ignored",
    "bridge",
    (source) => source.replace("if verification.returncode != 0:", "if False:"),
  ],
  [
    "early success",
    "bridge",
    (source) => source.replace("        lock_path =", "        return 0\n        lock_path ="),
  ],
  [
    "dead verifier",
    "bridge",
    (source) =>
      source.replace(
        "            verification = subprocess.run(",
        "            return 0\n            verification = subprocess.run(",
      ),
  ],
  [
    "wrong stdin",
    "bridge",
    (source) => source.replace("input=verification_request", "input=preflight.stdout"),
  ],
  ["wrong verifier mode", "bridge", (source) => source.replace("--verify-moon-run", "--code-path")],
  [
    "wrong verifier source",
    "bridge",
    (source) =>
      source.replace("scripts/html/harness-contract-cli.ts", "scripts/html/fake-verifier.ts"),
  ],
  [
    "unconsumed proof",
    "bridge",
    (source) =>
      source.replace(
        "            _validate_success_proof(",
        "            return 0\n            _validate_success_proof(",
      ),
  ],
  [
    "proof helper overwritten",
    "bridge",
    (source) =>
      source.replace(
        "def run_checks(jobs: int)",
        "_validate_success_proof = lambda *args: None\n\ndef run_checks(jobs: int)",
      ),
  ],
  [
    "wrong report forwarded",
    "bridge",
    (source) => source.replace("                report_text,", "                preflight.stdout,"),
  ],
  [
    "Moon lock check removed",
    "scripts/html/moon-run-contract.ts",
    (source) => source.replace('  assertMoonLock(text("bun.lock"));', ""),
  ],
  [
    "fake success publisher",
    "scripts/html/harness-contract-cli.ts",
    (source) =>
      source.replace(
        "    console.log(JSON.stringify(verifyMoonRun(root, request)));",
        '    const forged = verificationRequest.parse(request);\n    console.log(JSON.stringify({ schema: 1, status: "verified", reportSha256: forged.reportSha256, inputSha256: forged.inputSha256Before, head: forged.headBefore, startedNs: forged.startedNs, finishedNs: forged.finishedNs, reportMtimeNs: forged.reportMtimeNs }));',
      ),
  ],
];

terminalSourceMutations.push([
  "fake report validator",
  "scripts/html/moon-run-verification.ts",
  (source) =>
    source.replace(
      "  validateCompletedReport(report, contract, repositoryIdentity(root).root, startedNs, finishedNs);",
      "  void contract;",
    ),
]);
const knownOwners = new Set(terminalSourceMutations.map(([, owner]) => owner));
for (const name of Object.keys(MOON_TERMINAL_SOURCES)) {
  if (name === "scripts/hooks/run_parallel_checks.py" || knownOwners.has(name)) continue;
  terminalSourceMutations.push([
    `terminal source altered: ${name}`,
    name,
    (source) => `${source}\n// terminal source mutation\n`,
  ]);
}
