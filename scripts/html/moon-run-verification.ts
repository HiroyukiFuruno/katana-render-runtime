import fs from "node:fs";
import path from "node:path";
import type { z } from "zod";
import { validateCompletedReport } from "./moon-run-actions";
import { moonRunContract, repositoryIdentity } from "./moon-run-contract";
import {
  bytesSha256,
  type inputSha256,
  moonAuthorityNames,
  preflightContract,
  verificationRequest,
  verificationSuccess,
} from "./moon-run-schema";

function sameInputs(
  left: z.infer<typeof inputSha256>,
  right: z.infer<typeof inputSha256>,
): boolean {
  return moonAuthorityNames.every((name) => left[name] === right[name]);
}

function validateActualMoonReport(root: string, reportText: string, reportMtimeNs: bigint): void {
  const file = path.resolve(root, ".moon/cache/runReport.json");
  if (!file.startsWith(`${root}${path.sep}`) || !fs.existsSync(file))
    throw new Error("cached Moon report is not the current on-disk run report");
  const physical = fs.realpathSync(file);
  if (!physical.startsWith(`${root}${path.sep}`) || !fs.lstatSync(file).isFile())
    throw new Error("cached Moon report is not a repository file");
  if (!fs.readFileSync(file).equals(Buffer.from(reportText, "utf8")))
    throw new Error("cached Moon report bytes differ from the current on-disk run report");
  if (fs.statSync(file, { bigint: true }).mtimeNs !== reportMtimeNs)
    throw new Error("cached Moon report timestamp differs from the current on-disk run report");
}

export function verifyMoonRun(root: string, raw: unknown): z.infer<typeof verificationSuccess> {
  const request = verificationRequest.parse(raw);
  const contract = moonRunContract(root, request.entry);
  const preflight = preflightContract.parse(JSON.parse(request.preflightText));
  if (
    !sameInputs(request.inputSha256Before, request.inputSha256After) ||
    !sameInputs(request.inputSha256Before, contract.inputSha256) ||
    JSON.stringify(preflight.moonRunContract) !== JSON.stringify(contract)
  )
    throw new Error("Moon preflight or authority inputs changed");
  if (bytesSha256(Buffer.from(request.reportText, "utf-8")) !== request.reportSha256)
    throw new Error("Moon report bytes differ from their proof");
  const currentHead = repositoryIdentity(root).head;
  if (request.headBefore !== request.headAfter || request.headBefore !== currentHead)
    throw new Error("Git HEAD changed during Moon execution");
  const startedNs = BigInt(request.startedNs);
  const finishedNs = BigInt(request.finishedNs);
  const mtimeNs = BigInt(request.reportMtimeNs);
  if (finishedNs < startedNs || mtimeNs <= startedNs || mtimeNs > finishedNs)
    throw new Error("Moon report time is outside its invocation");
  // 重複キーはPythonのstrict_json境界で拒否し、ここでは型と意味を検査する。
  const report: unknown = JSON.parse(request.reportText);
  if (
    typeof report === "object" &&
    report !== null &&
    Array.isArray((report as { actions?: unknown }).actions) &&
    (report as { actions: unknown[] }).actions.some(
      (action) =>
        typeof action === "object" &&
        action !== null &&
        (action as { status?: unknown }).status === "cached" &&
        (action as { node?: { params?: { target?: unknown } } }).node?.params?.target ===
          "krr:runtime-bundle-check",
    )
  )
    validateActualMoonReport(
      repositoryIdentity(root).root,
      request.reportText,
      BigInt(request.reportMtimeNs),
    );
  validateCompletedReport(report, contract, repositoryIdentity(root).root, startedNs, finishedNs);
  return verificationSuccess.parse({
    schema: 1,
    status: "verified",
    reportSha256: request.reportSha256,
    inputSha256: contract.inputSha256,
    head: currentHead,
    startedNs: request.startedNs,
    finishedNs: request.finishedNs,
    reportMtimeNs: request.reportMtimeNs,
  });
}
