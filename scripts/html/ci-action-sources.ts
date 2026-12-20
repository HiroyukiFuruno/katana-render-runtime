type Reader = (name: string) => string | undefined;
type Step = Record<string, unknown>;

export interface CompositeActionClosure {
  paths: string[];
  commands: string[];
  errors: string[];
}

function record(value: unknown): Step | undefined {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Step)
    : undefined;
}

function actionSteps(base: string, read: Reader, report: CompositeActionClosure): unknown[] {
  const name = `${base}/action.yml`;
  const source = read(name);
  if (source === undefined) {
    report.errors.push(`local composite action missing: ${base}`);
    return [];
  }
  if (!report.paths.includes(name)) report.paths.push(name);
  let runs: Step | undefined;
  try {
    runs = record(record(Bun.YAML.parse(source))?.runs);
  } catch {
    report.errors.push(`local composite action YAML invalid: ${name}`);
    return [];
  }
  if (runs?.using !== "composite" || !Array.isArray(runs.steps) || !runs.steps.length) {
    report.errors.push(`invalid composite action: ${name}`);
    return [];
  }
  return runs.steps;
}

function expand(step: Step, read: Reader, report: CompositeActionClosure, stack: string[]): Step[] {
  const call = step.uses;
  if (typeof call !== "string" || !call.startsWith("./")) {
    if (typeof step.run === "string" && stack.length) report.commands.push(step.run);
    return [step];
  }
  if (!/^\.\/\.github\/actions\/[a-z0-9-]+$/.test(call) || stack.includes(call)) {
    report.errors.push(`invalid local action reference: ${call}`);
    return [];
  }
  return actionSteps(call.slice(2), read, report).flatMap((value) => {
    const child = record(value);
    if (!child) {
      report.errors.push(`invalid composite step: ${call}`);
      return [];
    }
    // 親の条件と失敗時の扱いを引き継ぎ、静的検査の迂回を子ステップでも検出する。
    const bound = { ...child };
    if (step.if !== undefined)
      bound.if = child.if === undefined ? step.if : `(${step.if}) && (${child.if})`;
    if (step["continue-on-error"]) bound["continue-on-error"] = true;
    return expand(bound, read, report, [...stack, call]);
  });
}

export function compositeJob(
  job: Step | undefined,
  read: Reader,
  report: CompositeActionClosure,
): Step | undefined {
  if (!job || !Array.isArray(job.steps)) return job;
  const steps = job.steps.flatMap((step) => expand(record(step) ?? {}, read, report, []));
  return { ...job, steps };
}

export function compositeActionClosure(workflow: unknown, read: Reader): CompositeActionClosure {
  const result: CompositeActionClosure = { paths: [], commands: [], errors: [] };
  const jobs = record(record(workflow)?.jobs);
  for (const job of Object.values(jobs ?? {})) compositeJob(record(job), read, result);
  return result;
}

export function compositeActionPaths(workflow: unknown, read: Reader): string[] {
  const result = compositeActionClosure(workflow, read);
  if (result.errors.length) throw new Error(result.errors.join("\n"));
  return result.paths;
}
