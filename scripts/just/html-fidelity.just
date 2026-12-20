# Compare every input-state boundary operation against Chrome at the immutable 99 threshold.
html-input-state-fidelity-check run_root='':
    @set -euo pipefail; root={{quote(run_root)}}; base="${root:-tmp/html-fidelity}"; output="$base/input-state"; if [[ -n "$root" ]]; then [[ "$root" =~ ^tmp/html-fidelity-runs/[A-Za-z0-9][A-Za-z0-9._-]*$ && ! -L tmp && ! -L tmp/html-fidelity-runs && ! -L "$root" && -d "$root" ]]; mkdir "$output"; else mkdir -p "$output"; fi; \
      html_root="$(python3 -B scripts/release/module_packages.py html-root)"; {{RTK_PROXY_CMD}}cargo test --release -p katana-render-html --lib --no-run --locked --message-format=json --manifest-path "$html_root/Cargo.toml" --target-dir "${CARGO_TARGET_DIR:-target}" > "$output/test-build.jsonl"; \
      args=(input-state-final "$output/test-build.jsonl"); if [[ -n "$root" ]]; then args+=(--run-root "$root"); fi; bun scripts/html/fidelity-acceptance-cli.ts "${args[@]}"

# Interim input-state release gate; final fidelity remains fixed at 99.
html-input-state-fidelity-interim-check run_root='':
    @set -euo pipefail; root={{quote(run_root)}}; base="${root:-tmp/html-fidelity}"; output="$base/input-state-interim"; if [[ -n "$root" ]]; then [[ "$root" =~ ^tmp/html-fidelity-runs/[A-Za-z0-9][A-Za-z0-9._-]*$ && ! -L tmp && ! -L tmp/html-fidelity-runs && ! -L "$root" && -d "$root" ]]; mkdir "$output"; else mkdir -p "$output"; fi; \
      html_root="$(python3 -B scripts/release/module_packages.py html-root)"; {{RTK_PROXY_CMD}}cargo test --release -p katana-render-html --lib --no-run --locked --message-format=json --manifest-path "$html_root/Cargo.toml" --target-dir "${CARGO_TARGET_DIR:-target}" > "$output/test-build.jsonl"; \
      args=(input-state-interim "$output/test-build.jsonl"); if [[ -n "$root" ]]; then args+=(--run-root "$root"); fi; bun scripts/html/fidelity-acceptance-cli.ts "${args[@]}"

# Issue #134 release gate; historical interim90 and final99 stay distinct.
html-input-state-fidelity-release95-check run_root='':
    @set -euo pipefail; root={{quote(run_root)}}; base="${root:-tmp/html-fidelity}"; output="$base/input-state-release95"; if [[ -n "$root" ]]; then [[ "$root" =~ ^tmp/html-fidelity-runs/[A-Za-z0-9][A-Za-z0-9._-]*$ && ! -L tmp && ! -L tmp/html-fidelity-runs && ! -L "$root" && -d "$root" ]]; mkdir "$output"; else mkdir -p "$output"; fi; \
      html_root="$(python3 -B scripts/release/module_packages.py html-root)"; {{RTK_PROXY_CMD}}cargo test --release -p katana-render-html --lib --no-run --locked --message-format=json --manifest-path "$html_root/Cargo.toml" --target-dir "${CARGO_TARGET_DIR:-target}" > "$output/test-build.jsonl"; \
      args=(input-state-release95 "$output/test-build.jsonl"); if [[ -n "$root" ]]; then args+=(--run-root "$root"); fi; bun scripts/html/fidelity-acceptance-cli.ts "${args[@]}"

# Compare every script-state case against Chrome at the immutable 99 threshold.
html-dynamic-fidelity-check run_root='':
    @set -euo pipefail; root={{quote(run_root)}}; base="${root:-tmp/html-fidelity}"; output="$base/dynamic"; if [[ -n "$root" ]]; then [[ "$root" =~ ^tmp/html-fidelity-runs/[A-Za-z0-9][A-Za-z0-9._-]*$ && ! -L tmp && ! -L tmp/html-fidelity-runs && ! -L "$root" && -d "$root" ]]; mkdir "$output"; else mkdir -p "$output"; fi; \
      html_root="$(python3 -B scripts/release/module_packages.py html-root)"; {{RTK_PROXY_CMD}}cargo test --release -p katana-render-html --lib --no-run --locked --message-format=json --manifest-path "$html_root/Cargo.toml" --target-dir "${CARGO_TARGET_DIR:-target}" > "$output/test-build.jsonl"; \
      args=(dynamic-final "$output/test-build.jsonl"); if [[ -n "$root" ]]; then args+=(--run-root "$root"); fi; bun scripts/html/fidelity-acceptance-cli.ts "${args[@]}"

# Interim dynamic-state release gate; final script-feature results remain fixed at 99.
html-dynamic-fidelity-interim-check run_root='':
    @set -euo pipefail; root={{quote(run_root)}}; base="${root:-tmp/html-fidelity}"; output="$base/dynamic-interim"; if [[ -n "$root" ]]; then [[ "$root" =~ ^tmp/html-fidelity-runs/[A-Za-z0-9][A-Za-z0-9._-]*$ && ! -L tmp && ! -L tmp/html-fidelity-runs && ! -L "$root" && -d "$root" ]]; mkdir "$output"; else mkdir -p "$output"; fi; \
      html_root="$(python3 -B scripts/release/module_packages.py html-root)"; {{RTK_PROXY_CMD}}cargo test --release -p katana-render-html --lib --no-run --locked --message-format=json --manifest-path "$html_root/Cargo.toml" --target-dir "${CARGO_TARGET_DIR:-target}" > "$output/test-build.jsonl"; \
      args=(dynamic-interim "$output/test-build.jsonl"); if [[ -n "$root" ]]; then args+=(--run-root "$root"); fi; bun scripts/html/fidelity-acceptance-cli.ts "${args[@]}"

html-dynamic-fidelity-release95-check run_root='':
    @set -euo pipefail; root={{quote(run_root)}}; base="${root:-tmp/html-fidelity}"; output="$base/dynamic-release95"; if [[ -n "$root" ]]; then [[ "$root" =~ ^tmp/html-fidelity-runs/[A-Za-z0-9][A-Za-z0-9._-]*$ && ! -L tmp && ! -L tmp/html-fidelity-runs && ! -L "$root" && -d "$root" ]]; mkdir "$output"; else mkdir -p "$output"; fi; \
      html_root="$(python3 -B scripts/release/module_packages.py html-root)"; {{RTK_PROXY_CMD}}cargo test --release -p katana-render-html --lib --no-run --locked --message-format=json --manifest-path "$html_root/Cargo.toml" --target-dir "${CARGO_TARGET_DIR:-target}" > "$output/test-build.jsonl"; \
      args=(dynamic-release95 "$output/test-build.jsonl"); if [[ -n "$root" ]]; then args+=(--run-root "$root"); fi; bun scripts/html/fidelity-acceptance-cli.ts "${args[@]}"

html-fidelity-probe-build:
    python3 {{quote(REPO_ROOT + "/scripts/build/cargo_capacity_guard.py")}} --retain-build-profile release -- {{CARGO}} build --release --locked -p katana-render-runtime --example html_fidelity_probe

# Compare independent KRR frames with the installed Google Chrome without resizing.
html-diagram-consumer-check phase output:
    @set -euo pipefail; mkdir -p {{quote(output)}}; run_dir="$(mktemp -d {{quote(output)}}/consumer.XXXXXX)"; \
      trap 'rm -rf -- "$run_dir"' EXIT; trap 'exit 130' INT; trap 'exit 143' TERM; \
      for fixture in mermaid-class-diagram drawio-class-diagram; do \
        bun scripts/html/fidelity-suite.ts --binary {{quote(HTML_PROBE_BIN)}} --input "tests/fixtures/html-diagram-consumer/$fixture.html" --output "$run_dir/$fixture" --phase {{quote(phase)}} --min-score {{if phase == "interim" { "90" } else if phase == "release95" { "95" } else { "99" }}} || exit "$?"; \
      done

html-fidelity-fresh-root run_root:
    @set -euo pipefail; root={{quote(run_root)}}; \
      [[ "$root" =~ ^tmp/html-fidelity-runs/[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || exit 2; \
      [[ ! -L tmp && ! -L tmp/html-fidelity-runs ]] || exit 1; \
      mkdir -p tmp/html-fidelity-runs; mkdir "$root"

html-fidelity-check run_root='':
    @root={{quote(run_root)}}; if [[ -n "$root" ]]; then python3 scripts/hooks/managed_validation_output.py --family html-fidelity --output "$root" -- just html-fidelity-check-owned "$root"; else just html-fidelity-check-owned; fi

[private]
html-fidelity-check-owned run_root='':
    @set -euo pipefail; root={{quote(run_root)}}; base="${root:-tmp/html-fidelity}"; \
      if [[ -n "$root" ]]; then just html-fidelity-fresh-root "$root"; else mkdir -p "$base"; fi; \
      just html-fidelity-probe-build; \
      html_root="$(python3 -B scripts/release/module_packages.py html-root)"; {{RTK_PROXY_CMD}}cargo test --release -p katana-render-html --lib --no-run --locked --message-format=json --manifest-path "$html_root/Cargo.toml" --target-dir "${CARGO_TARGET_DIR:-target}" > "$base/toc-test-build.jsonl"; \
      status=0; \
      just browser-contract-test || status=1; \
      bun test --path-ignore-patterns 'tmp/**' ./scripts/html/visual-state-fidelity_test.ts || status=1; \
      suite_args=(--min-score 99); if [[ -n "$root" ]]; then suite_args+=(--output "$base"); fi; \
      bun scripts/html/fidelity-suite.ts --binary {{quote(HTML_PROBE_BIN)}} --toc-build-report "$base/toc-test-build.jsonl" "${suite_args[@]}" || status=1; \
      just html-diagram-consumer-check final "$base/diagram-consumer" || status=1; \
      if [[ "$status" -eq 0 ]]; then just html-dynamic-fidelity-check "$root" || status=1; fi; \
      if [[ "$status" -eq 0 ]]; then just html-input-state-fidelity-check "$root" || status=1; fi; \
      args=(reports-final); if [[ -n "$root" ]]; then args+=(--run-root "$root"); fi; \
      if [[ "$status" -eq 0 ]]; then bun scripts/html/fidelity-acceptance-cli.ts "${args[@]}" || status=1; fi; \
      exit "$status"

# Explicit v0.4.24 interim release; the final recipe above retains its 99 gate.
html-fidelity-interim-check run_root='':
    @root={{quote(run_root)}}; if [[ -n "$root" ]]; then python3 scripts/hooks/managed_validation_output.py --family html-fidelity --output "$root" -- just html-fidelity-interim-check-owned "$root"; else just html-fidelity-interim-check-owned; fi

[private]
html-fidelity-interim-check-owned run_root='':
    @set -euo pipefail; root={{quote(run_root)}}; base="${root:-tmp/html-fidelity}"; \
      if [[ -n "$root" ]]; then just html-fidelity-fresh-root "$root"; fi; \
      mkdir -p "$base/interim"; just html-fidelity-probe-build; \
      html_root="$(python3 -B scripts/release/module_packages.py html-root)"; {{RTK_PROXY_CMD}}cargo test --release -p katana-render-html --lib --no-run --locked --message-format=json --manifest-path "$html_root/Cargo.toml" --target-dir "${CARGO_TARGET_DIR:-target}" > "$base/interim/toc-test-build.jsonl"; \
      status=0; \
      just browser-contract-test || status=1; \
      bun test --path-ignore-patterns 'tmp/**' ./scripts/html/interim-feature-results_test.ts || status=1; \
      bun scripts/html/fidelity-suite.ts --binary {{quote(HTML_PROBE_BIN)}} --toc-build-report "$base/interim/toc-test-build.jsonl" --output "$base/interim" --phase interim --min-score 90 || status=1; \
      just html-diagram-consumer-check interim "$base/interim/diagram-consumer" || status=1; \
      if [[ "$status" -eq 0 ]]; then just html-dynamic-fidelity-interim-check "$root" || status=1; fi; \
      if [[ "$status" -eq 0 ]]; then just html-input-state-fidelity-interim-check "$root" || status=1; fi; \
      args=(reports-interim); if [[ -n "$root" ]]; then args+=(--run-root "$root"); fi; \
      if [[ "$status" -eq 0 ]]; then bun scripts/html/fidelity-acceptance-cli.ts "${args[@]}" || status=1; fi; \
      exit "$status"

# Issue #134 release gate: full catalog, images, scroll/operation and performance-adjacent checks.
html-fidelity-release95-check run_root='':
    @root={{quote(run_root)}}; if [[ -n "$root" ]]; then python3 scripts/hooks/managed_validation_output.py --family html-fidelity --output "$root" -- just html-fidelity-release95-check-owned "$root"; else just html-fidelity-release95-check-owned; fi

[private]
html-fidelity-release95-check-owned run_root='':
    @set -euo pipefail; root={{quote(run_root)}}; base="${root:-tmp/html-fidelity}"; \
      if [[ -n "$root" ]]; then just html-fidelity-fresh-root "$root"; fi; \
      mkdir -p "$base/release95"; just html-fidelity-probe-build; \
      html_root="$(python3 -B scripts/release/module_packages.py html-root)"; {{RTK_PROXY_CMD}}cargo test --release -p katana-render-html --lib --no-run --locked --message-format=json --manifest-path "$html_root/Cargo.toml" --target-dir "${CARGO_TARGET_DIR:-target}" > "$base/release95/toc-test-build.jsonl"; \
      status=0; \
      just browser-contract-test || status=1; \
      bun test --path-ignore-patterns 'tmp/**' ./scripts/html/interim-feature-results_test.ts || status=1; \
      bun scripts/html/fidelity-suite.ts --binary {{quote(HTML_PROBE_BIN)}} --toc-build-report "$base/release95/toc-test-build.jsonl" --output "$base/release95" --phase release95 --min-score 95 || status=1; \
      just html-diagram-consumer-check release95 "$base/release95/diagram-consumer" || status=1; \
      if [[ "$status" -eq 0 ]]; then just html-dynamic-fidelity-release95-check "$root" || status=1; fi; \
      if [[ "$status" -eq 0 ]]; then just html-input-state-fidelity-release95-check "$root" || status=1; fi; \
      args=(reports-release95); if [[ -n "$root" ]]; then args+=(--run-root "$root"); fi; \
      if [[ "$status" -eq 0 ]]; then bun scripts/html/fidelity-acceptance-cli.ts "${args[@]}" || status=1; fi; \
      exit "$status"

# Select from the committed release authorization and package version; no threshold override.
html-release-fidelity-check run_root='':
    @recipe="$(python3 scripts/release/html_fidelity_policy.py --format recipe)" && root={{quote(run_root)}} && if [ -n "$root" ]; then just "$recipe" "$root"; else just "$recipe"; fi

# Run the independent KRR snapshot interaction probe and compare it with real Google Chrome.
# Interaction evidence supplements the final 99-point visual and performance contract.
html-interaction-check:
    @set -euo pipefail; html_root="$(python3 -B scripts/release/module_packages.py html-root)"; report="{{HTML_INTERACTION_REPORT}}"; [[ "$report" = /* ]] || report="{{REPO_ROOT}}/$report"; mkdir -p "$(dirname "$report")" "{{HTML_INTERACTION_OUTPUT}}"; KRR_HTML_INTERACTION_REPORT="$report" {{RTK_PROXY_CMD}}cargo test --release --locked -p katana-render-html --lib --manifest-path "$html_root/Cargo.toml" --target-dir "${CARGO_TARGET_DIR:-target}" interaction_state_is_derived_from_the_runtime_snapshot -- --nocapture
    report="{{HTML_INTERACTION_REPORT}}"; [[ "$report" = /* ]] || report="{{REPO_ROOT}}/$report"; bun scripts/html/interaction-suite.ts --html "{{REPO_ROOT}}/tests/fixtures/html/interaction-fidelity.html" --krr-report "$report" --output "{{HTML_INTERACTION_OUTPUT}}" --max-performance-ms 3000
    @echo "HTML interaction evidence completed; the final 99-point visual and performance gates still apply."
