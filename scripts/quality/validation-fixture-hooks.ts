import { afterAll, afterEach, beforeAll, expect } from "bun:test";
import fs from "node:fs";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { fixtures } from "./validation-fixture-state";
import { buildFixture } from "./validation-repository-template";

export let fixtureTemplate: string | undefined;

export let fixtureVerifiedAssets = 0;

export function cleanupFixtures(): void {
  for (const root of fixtures.splice(0)) fs.rmSync(root, { recursive: true, force: true });
}
export function validationFixtureHooks(): void {
  afterEach(cleanupFixtures);

  beforeAll(() => {
    try {
      fixtureTemplate = buildFixture();
      const report = inspectOwnedValidationContract(fixtureTemplate);
      expect(report.issues).toEqual([]);
      fixtureVerifiedAssets = report.verifiedAssets;
      const templateIndex = fixtures.indexOf(fixtureTemplate);
      if (templateIndex < 0) throw new Error("fixture template was not registered");
      fixtures.splice(templateIndex, 1);
    } catch (error) {
      cleanupFixtures();
      throw error;
    }
  });

  afterAll(() => {
    cleanupFixtures();
    if (fixtureTemplate !== undefined) fs.rmSync(fixtureTemplate, { recursive: true, force: true });
  });
}
