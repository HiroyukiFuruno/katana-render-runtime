import { beforeAll, describe, expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectMathJaxUnusedAuditRoute } from "./owned-validation-contract";
import { strictSelectionScopeMutations } from "./validation-asset-selection";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import {
  strictUnusedAuditInputPaths,
  strictUnusedRegistrationFixture,
} from "./validation-strict-fixture";

export function validationStrictAssetCheck(): void {
  describe("official strict asset selection scope", () => {
    let canonicalBinding: { inputPaths: string[]; inputDigest: string } | undefined;

    beforeAll(() => {
      const root = strictUnusedRegistrationFixture();
      const report = inspectMathJaxUnusedAuditRoute(root);
      expect(report.binding.inputPaths).toEqual(strictUnusedAuditInputPaths);
      expect(report.binding).toMatchObject({
        inputSelectionVerified: true,
        commandVerified: false,
        localCheckRegistered: false,
        ciCheckRegistered: false,
        standardCommandVerified: true,
        standardLocalCheckRegistered: true,
        standardCiCheckRegistered: true,
      });
      canonicalBinding = {
        inputPaths: [...report.binding.inputPaths],
        inputDigest: report.binding.inputDigest,
      };
    });

    test.each(strictSelectionScopeMutations)(
      "official strict asset selection scope refuses %s with otherwise canonical fields",
      (_kind, name, before, after) => {
        const baseline = canonicalBinding;
        if (!baseline) throw new Error("strict asset selection baseline was not initialized");

        const root = strictUnusedRegistrationFixture();
        expect(strictUnusedAuditInputPaths).toEqual(baseline.inputPaths);
        const source = fs.readFileSync(path.join(root, name), "utf8");
        expect(source).toContain(before);
        write(root, name, source.replace(before, after));
        track(root);
        const report = inspectMathJaxUnusedAuditRoute(root);
        expect(report.binding).toMatchObject({
          inputSelectionVerified: false,
          commandVerified: false,
          localCheckRegistered: false,
          ciCheckRegistered: false,
          standardCommandVerified: false,
          standardLocalCheckRegistered: false,
          standardCiCheckRegistered: false,
        });
        expect(report.binding.inputDigest).not.toBe(baseline.inputDigest);
        expect(report.issues.map((issue) => issue.code)).toContain(
          "mathjax-unused-input-selection-unverified",
        );
      },
    );
  });
}
