import type { ContractContext } from "./owned-context";

type Step = Record<string, unknown>;
type Action = {
  outputs: Record<string, { value: string }>;
  runs: { using: string; steps: Step[] };
};
type Job = {
  outputs: Record<string, string>;
  "runs-on": string;
  steps: Step[];
};

export function expression(value: string): string {
  return `\${{ ${value} }}`;
}

const needsProof =
  "steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true'";
export const toolFallback = `(inputs.platform != 'mac-arm64' || ${needsProof})`;
export const chromeFallback = `inputs.platform == 'mac-arm64' && (${needsProof})`;
export const browserFallback =
  "inputs.platform == 'mac-arm64' && (inputs.outcome != 'success' || inputs.reuse != 'true')";

function unique(steps: Step[], id: string): Step | undefined {
  const matches = steps.filter((step) => step.id === id);
  return matches.length === 1 ? matches[0] : undefined;
}

function verifiedOnLinux(context: ContractContext, job: Job): boolean {
  const action = Bun.YAML.parse(
    context.read(".github/actions/validation-scope/action.yml"),
  ) as Action;
  const classify = unique(job.steps, "classify");
  const verify = unique(action.runs.steps, "mac_verify");
  const command = [
    "python3 scripts/release/local_macos_evidence.py --verify --before-allocation",
    `--repo "${expression("github.repository")}"`,
    `--pr "${expression("github.event.pull_request.number")}"`,
    `--base "${expression("github.event.pull_request.base.sha")}"`,
    `--head "${expression("github.event.pull_request.head.sha")}"`,
  ].join(" ");
  return (
    job["runs-on"] === "ubuntu-latest" &&
    classify?.uses === "./.github/actions/validation-scope" &&
    classify.if === undefined &&
    job.outputs.mac_reuse === expression("steps.classify.outputs.mac_reuse") &&
    action.runs.using === "composite" &&
    action.outputs.mac_reuse?.value ===
      expression(
        "steps.mac_verify.outcome == 'success' && steps.mac_verify.outputs.reuse == 'true'",
      ) &&
    verify?.["continue-on-error"] === true &&
    verify.if ===
      "steps.classify.outputs.scope == 'full' && github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name == github.repository" &&
    verify.shell === "bash" &&
    (verify.env as Step)?.GH_TOKEN === expression("github.token") &&
    (verify.run as string)?.trim() === command
  );
}

function registeredMacEvidence(
  context: ContractContext,
  jobs: { validation_scope: Job; test: Job },
  tools: Action,
): boolean {
  const allocation = "needs.validation_scope.outputs.mac_reuse";
  const binding = unique(tools.runs.steps, "mac_proof");
  const toolStep = unique(jobs.test.steps, "tools");
  // Ubuntuで実行できるのは、事前の照合結果と実際のOSが一致するときだけ。
  return (
    verifiedOnLinux(context, jobs.validation_scope) &&
    jobs.test["runs-on"] ===
      expression(
        `matrix.platform == 'mac-arm64' && ${allocation} == 'true' && 'ubuntu-latest' || matrix.os`,
      ) &&
    (toolStep?.with as Step)?.mac_reuse === expression(allocation) &&
    tools.outputs.outcome?.value === expression("steps.mac_proof.outcome") &&
    tools.outputs.reuse?.value === expression("steps.mac_proof.outputs.reuse") &&
    binding?.if === "inputs.platform == 'mac-arm64' && github.event_name == 'pull_request'" &&
    binding.shell === "bash" &&
    binding["continue-on-error"] === undefined &&
    (binding.env as Step)?.VERIFIED === expression("inputs.mac_reuse") &&
    (binding.env as Step)?.HOST === expression("runner.os") &&
    (binding.run as string)?.trim() ===
      [
        'if [[ "$VERIFIED" == true ]]; then',
        '  test "$HOST" = Linux',
        '  echo "reuse=true" >> "$GITHUB_OUTPUT"',
        "else",
        '  test "$HOST" = macOS',
        "fi",
      ].join("\n")
  );
}

export function macWorkflow(context: ContractContext) {
  const { jobs } = Bun.YAML.parse(context.read(".github/workflows/test-and-build.yml")) as {
    jobs: { validation_scope: Job; test: Job };
  };
  const tools = Bun.YAML.parse(context.read(".github/actions/native-tools/action.yml")) as Action;
  return { jobs, tools, verified: registeredMacEvidence(context, jobs, tools) };
}
