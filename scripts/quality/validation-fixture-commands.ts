import fs from "node:fs";
import path from "node:path";

export const duplication = JSON.parse(
  fs.readFileSync(path.join(import.meta.dir, "duplication-policy.json"), "utf8"),
);

export const sources = {
  "scripts/local.py": '# Lane("assets", "check-standard")\n',
  "scripts/tool.ts": "export const value = 1;\n",
  "scripts/runtime-assets/runtime-asset-common.ts": "export const catalogFixture = true;\n",
  "scripts/runtime-assets/runtime-package-asset-compressor.ts": 'export const mode = "--check";\n',
  "scripts/tool_test.ts": 'import { test } from "bun:test"; test("value", () => {});\n',
  "scripts/helper.js": "export const helper = 1;\n",
  "scripts/tool_test.py":
    "import unittest\nclass TestValue(unittest.TestCase):\n    def test_value(self):\n        self.assertEqual(1, 1)\n",
  "scripts/build/cargo_capacity_guard.py": "# fixture guard source\n",
  "scripts/runtime-bundles/bundle-runtime.ts":
    'export const fixtureProducerMode = "--classic-generation-evidence";\n',
  "crates/demo/src/lib.rs": "mod deep;\n",
  "crates/demo/src/deep/regular.rs": "pub const VALUE: u32 = 1;\n",
};

export const rootLintRecipe = [
  "set -euo pipefail; \\",
  'retained_profile="{{REPO_ROOT}}/target/llvm-cov-target/krr-coverage"; \\',
  'retained_profile_arg=""; \\',
  "retained_args=(); \\",
  'if [[ -d "$retained_profile" && ! -L "$retained_profile" ]]; then \\',
  'retained_args=(--retain-profile "$retained_profile"); \\',
  'retained_profile_arg="$retained_profile"; \\',
  "fi; \\",
  "just capacity-admission; \\",
  `RUSTFLAGS="-D warnings" CARGO_TARGET_DIR="{{REPO_ROOT}}/target" python3 scripts/build/cargo_capacity_guard.py \${retained_args[@]+"\${retained_args[@]}"} --check-domain root -- {{CARGO}} clippy -j {{JOBS}} --workspace --all-targets --all-features -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity; \\`,
  "just capacity-admission; \\",
  'just performance-harness-lint "$retained_profile_arg"',
].join("\n");

export const recipeBodies: Record<string, string> = {
  check: "python3 scripts/local.py",
  "mermaid-compare-full-managed":
    'python3 scripts/hooks/run_locked_command.py --protect-root-producer -- bun run scripts/mermaid/managed-full-compare.ts --request "{{request}}" --request-sha256 "{{request_sha256}}"',
  "check-standard":
    "just biome\njust typecheck\njust python-lint\njust python-typecheck\njust lint\njust unit\njust runtime-package-asset-check\njust runtime-asset-script-test",
  biome: "bun run biome",
  typecheck: "bun run typecheck",
  "python-lint": "uvx --from ruff==0.16.10 ruff check --select F,E4,E7,E9,B,UP scripts",
  "python-typecheck":
    "MYPYPATH={{HTML_PERFORMANCE_TYPING_PATH}} {{HTML_PERFORMANCE_SCIPY_ENV}} uvx --with-requirements {{quote(HTML_PERFORMANCE_PYTHON_REQUIREMENTS)}} --from mypy==2.4.0 mypy --strict scripts",
  "automation-contract-test":
    "{{HTML_PERFORMANCE_SCIPY_ENV}} python3 scripts/release/run_html_performance.py --bootstrap test --reuse-release-tests",
  lint: rootLintRecipe,
  unit: "bun test --path-ignore-patterns 'tmp/**' ./scripts\npython3 -m unittest discover -s scripts -p '*_test.py'",
  "runtime-asset-script-test":
    "python3 scripts/quality/moon_cache_contract_test.py --moon bun run moon",
  "runtime-package-asset-check": [
    'bun run scripts/runtime-assets/svg-engine-provenance.ts "{{REPO_ROOT}}"',
    "bun run scripts/runtime-assets/runtime-package-asset-compressor.ts --check",
    '@package_files="$({{CARGO}} package -p katana-render-runtime --locked --allow-dirty --list)"; \\',
    'for kind_file in "mermaid/{{MERMAID_JS_VERSION}}/mermaid.min.js"; do \\',
    'if ! printf \'%s\\n\' "$package_files" | grep -qx "vendor/$kind_file.br"; then \\',
    'echo "missing compressed runtime package asset: vendor/$kind_file.br" >&2; \\',
    "exit 1; \\",
    "fi; \\",
    'if printf \'%s\\n\' "$package_files" | grep -qx "vendor/$kind_file"; then \\',
    'echo "raw runtime asset must not be included in the crates.io package: vendor/$kind_file" >&2; \\',
    "exit 1; \\",
    "fi; \\",
    "done",
    '@runtime_package_files="$({{CARGO}} package -p katana-render-runtime --locked --allow-dirty --list)"; \\',
    'asset_package_files="$({{CARGO}} package -p katana-render-runtime-assets --locked --allow-dirty --list)"; \\',
    'if ! printf \'%s\\n\' "$runtime_package_files" | grep -qx "vendor/drawio/{{DRAWIO_JS_VERSION}}/LICENSE"; then \\',
    'echo "missing Draw.io license from runtime crate package" >&2; exit 1; \\',
    "fi; \\",
    'if ! printf \'%s\\n\' "$asset_package_files" | grep -qx "assets/drawio.min.js.br"; then \\',
    'echo "missing compressed Draw.io asset package file" >&2; exit 1; \\',
    "fi; \\",
    'if ! printf \'%s\\n\' "$asset_package_files" | grep -qx "assets/licenses/drawio/LICENSE"; then \\',
    'echo "missing Draw.io license from assets crate package" >&2; exit 1; \\',
    "fi; \\",
    "if printf '%s\\n' \"$runtime_package_files\" | grep -Eq '^vendor/drawio/{{DRAWIO_JS_VERSION}}/drawio\\.min\\.js(\\.br)?$'; then \\",
    'echo "Draw.io source and compressed asset belong to the assets package" >&2; exit 1; \\',
    "fi",
  ].join("\n"),
};
