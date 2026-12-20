# Render krr Draw.io SVG fixtures
drawio-render fixtures output='tmp/krr-drawio-rendered':
    @rm -rf "{{output}}"
    @mkdir -p "{{output}}"
    @for file in "{{fixtures}}"/*.drawio; do \
      slug=$(basename "$file" .drawio); \
      {{CARGO}} run -p katana-render-runtime-cli -- drawio render --input "$file" --output "{{output}}/$slug.svg"; \
    done

# Render krr Draw.io SVG fixtures with the prebuilt krr binary
drawio-render-prebuilt fixtures output='tmp/krr-drawio-rendered':
    @rm -rf "{{output}}"
    @mkdir -p "{{output}}"
    @set -e; for file in "{{fixtures}}"/*.drawio; do \
      slug=$(basename "$file" .drawio); \
      "{{KRR_BIN}}" drawio render --input "$file" --output "{{output}}/$slug.svg"; \
    done

# Update official Draw.io reference SVG / PNG
drawio-reference fixtures:
    bun run scripts/drawio/diagram-update.ts --fixtures "{{fixtures}}" --output "{{fixtures}}/official" --drawio-js "{{DRAWIO_JS}}" --resources "{{DRAWIO_RESOURCE_DIR}}" --resource-manifest "{{DRAWIO_RESOURCE_MANIFEST}}"

# Write official references to a fresh caller-owned directory, never the fixture tree.
drawio-reference-output fixtures output:
    bun run scripts/drawio/candidate-svg-rasterize.ts --assert-output "{{output}}"
    bun run scripts/drawio/diagram-update.ts --fixtures "{{fixtures}}" --output "{{output}}" --drawio-js "{{DRAWIO_JS}}" --resources "{{DRAWIO_RESOURCE_DIR}}" --resource-manifest "{{DRAWIO_RESOURCE_MANIFEST}}"

# Update all committed Draw.io reference SVG / PNG fixtures
drawio-reference-all:
    @set -euo pipefail; \
    mkdir -p "{{RUNTIME_UPDATE_LOG_DIR}}"; \
    root="tests/fixtures/drawio"; \
    printf '%s\n' \
      "$root/basic" \
      "$root/official/diagrams" \
      "$root/official/examples" \
      "$root/official/blog" \
      "$root/official/templates/aws" \
      "$root/official/templates/azure" \
      "$root/official/templates/basic" \
      "$root/official/templates/business" \
      "$root/official/templates/charts" \
      "$root/official/templates/education" \
      "$root/official/templates/engineering" \
      "$root/official/templates/flowcharts" \
      "$root/official/templates/gcp" \
      "$root/official/templates/ibm-cloud" \
      "$root/official/templates/infographic" \
      "$root/official/templates/layout" \
      "$root/official/templates/maps" \
      "$root/official/templates/network" \
      "$root/official/templates/other" \
      "$root/official/templates/plans" \
      "$root/official/templates/software" \
      "$root/official/templates/tables" \
      "$root/official/templates/uml" \
      "$root/official/templates/venn" \
      "$root/official/templates/world" \
      "$root/representative" \
      | xargs -P "{{FIXTURE_JOBS}}" -I {} bash -c 'slug=${1#tests/fixtures/drawio/}; log="{{RUNTIME_UPDATE_LOG_DIR}}/drawio-reference-${slug//\//-}.log"; if just drawio-reference "$1" >"$log" 2>&1; then echo "drawio reference passed: $slug (log: $log)"; else echo "drawio reference failed: $slug (log: $log)" >&2; tail -n 80 "$log" >&2; exit 1; fi' _ {}

# Compare fresh official Draw.io capture with krr rendering through ImageMagick score
drawio-compare fixtures min_score='99' output='tmp/krr-drawio' baseline='':
    bun run scripts/drawio/candidate-svg-rasterize.ts --assert-output "{{output}}"
    just krr-build
    just drawio-compare-prebuilt "{{fixtures}}" "{{min_score}}" "{{output}}" "{{baseline}}"

# Compare a Draw.io domain with fresh official references using the prebuilt krr binary
drawio-compare-prebuilt fixtures min_score='99' output='tmp/krr-drawio' baseline='':
    bun run scripts/drawio/candidate-svg-rasterize.ts --assert-output "{{output}}"
    just drawio-render-prebuilt "{{fixtures}}" "{{output}}/rendered"
    just drawio-reference-output "{{fixtures}}" "{{output}}/official"
    bun run scripts/drawio/candidate-svg-rasterize.ts --binary "{{KRR_BIN}}" --fixtures "{{fixtures}}" --candidate-svg "{{output}}/rendered" --official "{{output}}/official" --output "{{output}}/rendered-native"
    @if [ -n "{{baseline}}" ]; then \
      bun run scripts/drawio/reference-compare.ts --official "{{output}}/official" --katana "{{output}}/rendered-native" --output "{{output}}/comparison" --min-score "{{min_score}}" --baseline "{{baseline}}"; \
    else \
      bun run scripts/drawio/reference-compare.ts --official "{{output}}/official" --katana "{{output}}/rendered-native" --output "{{output}}/comparison" --min-score "{{min_score}}"; \
    fi

# Compare representative Draw.io patterns for CI/CD
drawio-compare-ci min_score='99':
    @set -euo pipefail; run_root="tmp/krr-drawio-ci.$(bun -e 'process.stdout.write(crypto.randomUUID())')"; python3 scripts/hooks/managed_validation_output.py --family drawio-ci --output "$run_root" -- just drawio-compare-ci-owned {{quote(min_score)}} "$run_root"

[private]
drawio-compare-ci-owned min_score run_root:
    just krr-build
    @set -euo pipefail; run_root={{quote(run_root)}}; output="$run_root/representative"; echo "Draw.io comparison output: $output"; just drawio-compare-prebuilt tests/fixtures/drawio/representative "{{min_score}}" "$output" tests/fixtures/drawio/representative/score-baseline.json

# Compare basic Draw.io patterns as a smoke check
drawio-compare-basic min_score='99':
    just krr-build
    just drawio-compare-prebuilt tests/fixtures/drawio/basic "{{min_score}}" tmp/krr-drawio-basic

# Compare full Draw.io fixture sets for local release validation
drawio-compare-full min_score='99':
    @set -euo pipefail; output="tmp/krr-drawio-full.$(bun -e 'process.stdout.write(crypto.randomUUID())')"; python3 scripts/hooks/managed_validation_output.py --family drawio-full --output "$output" -- just drawio-compare-full-owned {{quote(min_score)}} "$output"

[private]
drawio-compare-full-owned min_score output:
    just krr-build
    @set -euo pipefail; \
    output={{quote(output)}}; \
    echo "Draw.io comparison output: $output"; \
    mkdir -p "$output/logs"; \
    root="tests/fixtures/drawio"; \
    printf '%s\n' \
      "$root/basic" \
      "$root/official/diagrams" \
      "$root/official/examples" \
      "$root/official/blog" \
      "$root/official/templates/aws" \
      "$root/official/templates/azure" \
      "$root/official/templates/basic" \
      "$root/official/templates/business" \
      "$root/official/templates/charts" \
      "$root/official/templates/education" \
      "$root/official/templates/engineering" \
      "$root/official/templates/flowcharts" \
      "$root/official/templates/gcp" \
      "$root/official/templates/ibm-cloud" \
      "$root/official/templates/infographic" \
      "$root/official/templates/layout" \
      "$root/official/templates/maps" \
      "$root/official/templates/network" \
      "$root/official/templates/other" \
      "$root/official/templates/plans" \
      "$root/official/templates/software" \
      "$root/official/templates/tables" \
      "$root/official/templates/uml" \
      "$root/official/templates/venn" \
      "$root/official/templates/world" \
      | xargs -P "{{FIXTURE_JOBS}}" -I {} bash -c 'slug=${1#tests/fixtures/drawio/}; output_slug=${slug//\//-}; log="$3/logs/drawio-compare-$output_slug.log"; if just drawio-compare-prebuilt "$1" "$2" "$3/$output_slug" >"$log" 2>&1; then echo "drawio compare passed: $slug (log: $log)"; else echo "drawio compare failed: $slug (log: $log)" >&2; tail -n 80 "$log" >&2; exit 1; fi' _ {} "{{min_score}}" "$output"

# Render Draw.io fixtures for a timing smoke check
drawio-bench fixtures:
    @start=$(date +%s); just drawio-render "{{fixtures}}" tmp/krr-drawio-bench; end=$(date +%s); elapsed=$((end - start)); echo "drawio fixtures rendered in ${elapsed}s"
