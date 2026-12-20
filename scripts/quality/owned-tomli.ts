import fs from "node:fs";
import path from "node:path";
import { add, type ContractContext, json } from "./owned-context";
import { TOMLI_PROVENANCE, TOMLI_ROOT, TOMLI_RUFF_CONFIG } from "./owned-input-paths";
import { TOMLI_FILES, tomliProvenance, tomliRuffConfiguration } from "./owned-policy-schemas";
import { externalRuffConfigs, ruffConfigAncestors } from "./owned-ruff-config";
import { sha } from "./owned-source-safety";
import { safeFile } from "./owned-type-projects";

function checkTomliRuffConfiguration(context: ContractContext): void {
  if (!context.visible.has(TOMLI_RUFF_CONFIG)) return;
  const parsed = tomliRuffConfiguration.safeParse(Bun.TOML.parse(context.read(TOMLI_RUFF_CONFIG)));
  if (!parsed.success) add(context, "tomli-ruff-config-invalid", TOMLI_RUFF_CONFIG);
}
function checkTomliProvenance(context: ContractContext): void {
  if (!context.visible.has(TOMLI_PROVENANCE)) return;
  const parsed = tomliProvenance.safeParse(json(context.root, TOMLI_PROVENANCE));
  if (!parsed.success) {
    add(context, "tomli-provenance-invalid", TOMLI_PROVENANCE);
    return;
  }
  const expectedFiles = Object.fromEntries(
    Object.entries(TOMLI_FILES).filter(([name]) => name !== `${TOMLI_ROOT}/LICENSE`),
  );
  const actualNames = Object.keys(parsed.data.files).sort();
  const expectedNames = Object.keys(expectedFiles).sort();
  if (
    actualNames.length !== expectedNames.length ||
    actualNames.some(
      (name, index) =>
        name !== expectedNames[index] || parsed.data.files[name] !== expectedFiles[name],
    )
  )
    add(context, "tomli-provenance-files-mismatch", TOMLI_PROVENANCE);
}
function checkTomliOfficialFiles(context: ContractContext): void {
  for (const [name, expected] of Object.entries(TOMLI_FILES)) {
    if (!context.visible.has(name)) continue;
    if (sha(fs.readFileSync(safeFile(context.root, name))) !== expected)
      add(context, "tomli-official-file-mismatch", name);
  }
}
function tomliAuthorityFingerprint(
  context: ContractContext,
  names: string[],
  activeRuffConfigs: Set<string>,
): string[] {
  return names.map((name) => {
    if (!context.visible.has(name) && !activeRuffConfigs.has(name)) return `${name}\0missing\n`;
    try {
      return `${name}\0${sha(fs.readFileSync(safeFile(context.root, name)))}\n`;
    } catch {
      const absolute = path.join(context.root, name);
      if (fs.existsSync(absolute) && fs.lstatSync(absolute).isSymbolicLink())
        return `${name}\0symlink:${sha(fs.readlinkSync(absolute))}\n`;
      return `${name}\0unsafe\n`;
    }
  });
}
function checkTomliAuthorities(context: ContractContext, authorityNames: string[]): void {
  for (const name of authorityNames) {
    if (!context.visible.has(name)) add(context, "tomli-authority-missing", name);
    if (!context.tracked.has(name)) add(context, "untracked-authority", name);
  }
  for (const name of [...context.visible].filter((visible) => visible.startsWith(`${TOMLI_ROOT}/`)))
    if (!authorityNames.includes(name)) add(context, "unknown-tomli-vendor-file", name);
  checkTomliRuffConfiguration(context);
  checkTomliProvenance(context);
  checkTomliOfficialFiles(context);
}
export function tomliRuffAuthority(context: ContractContext, pythonFiles: string[]): string[] {
  const activeRuffConfigs = ruffConfigAncestors(context, pythonFiles);
  const externalConfigs = externalRuffConfigs(context);
  const vendorPresent = [...context.visible].some((name) => name.startsWith(`${TOMLI_ROOT}/`));
  for (const name of activeRuffConfigs)
    if (name !== TOMLI_RUFF_CONFIG || !vendorPresent) add(context, "unknown-ruff-config", name);
  for (const name of externalConfigs) add(context, "unknown-ruff-config", name);

  const externalFingerprints = externalConfigs.map((name) => {
    try {
      return `${name}\0${sha(fs.readFileSync(name))}\n`;
    } catch {
      const stat = fs.lstatSync(name);
      return `${name}\0unsafe:${stat.isSymbolicLink() ? sha(fs.readlinkSync(name)) : "non-file"}\n`;
    }
  });
  if (!vendorPresent)
    return [
      ...activeRuffConfigs.map((name) => {
        try {
          return `${name}\0${sha(context.read(name))}\n`;
        } catch {
          return `${name}\0unsafe\n`;
        }
      }),
      ...externalFingerprints,
    ];

  const authorityNames = [
    ...Object.keys(TOMLI_FILES),
    TOMLI_PROVENANCE,
    TOMLI_RUFF_CONFIG,
    ...activeRuffConfigs.filter((name) => name !== TOMLI_RUFF_CONFIG),
  ];
  checkTomliAuthorities(context, authorityNames);
  return [
    ...tomliAuthorityFingerprint(context, authorityNames, new Set(activeRuffConfigs)),
    ...externalFingerprints,
  ];
}
