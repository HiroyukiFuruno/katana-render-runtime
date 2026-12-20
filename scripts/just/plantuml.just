# Install pinned PlantUML LGPL JAR into the PlantUML cache
plantuml-install version=PLANTUML_JAR_VERSION output=PLANTUML_CACHE_JAR:
    @set -euo pipefail; \
    artifact="{{version}}/plantuml-lgpl-{{version}}.jar"; \
    urls=("{{PLANTUML_MAVEN_ROOT}}/$artifact" "{{PLANTUML_MAVEN_FALLBACK_ROOT}}/$artifact" "{{PLANTUML_MAVEN_ROOT}}/$artifact"); \
    target="{{output}}"; \
    expected="{{PLANTUML_JAR_CHECKSUM}}"; \
    if [ -f "$target" ] && [ ! -L "$target" ] && [ "$(bash scripts/plantuml/sha256-file.sh "$target")" = "$expected" ]; then exit 0; fi; \
    max_attempts="${#urls[@]}"; \
    retry_delay="${KRR_PLANTUML_DOWNLOAD_RETRY_DELAY_SECONDS:-1}"; \
    case "$retry_delay" in ''|*[!0-9]*) echo "PlantUML retry delay must be a non-negative integer: $retry_delay" >&2; exit 1;; esac; \
    mkdir -p "$(dirname "$target")"; \
    tmp="$(mktemp "$target.XXXXXXXX")"; \
    trap 'rm -f -- "$tmp"' EXIT; \
    downloaded=false; \
    for attempt in $(seq 1 "$max_attempts"); do \
      if curl --fail --silent --show-error --location "${urls[attempt - 1]}" --output "$tmp"; then downloaded=true; break; fi; \
      if [ "$attempt" -lt "$max_attempts" ]; then echo "PlantUML download failed (attempt $attempt/$max_attempts); retrying" >&2; sleep "$retry_delay"; fi; \
    done; \
    if [ "$downloaded" != true ]; then echo "PlantUML download failed after $max_attempts attempts" >&2; exit 1; fi; \
    actual="$(bash scripts/plantuml/sha256-file.sh "$tmp")"; \
    if [ "$actual" != "$expected" ]; then \
      echo "PlantUML checksum mismatch: expected=$expected actual=$actual" >&2; \
      exit 1; \
    fi; \
    mv "$tmp" "$target"; \
    echo "installed PlantUML {{version}} to $target"

# Render krr PlantUML SVG fixtures
plantuml-render fixtures output='tmp/krr-plantuml-rendered':
    @rm -rf "{{output}}"
    @mkdir -p "{{output}}"
    @for file in "{{fixtures}}"/*.puml "{{fixtures}}"/*.md; do \
      [ -e "$file" ] || continue; \
      [ "$(basename "$file")" = "README.md" ] && continue; \
      slug=$(basename "$file"); \
      slug="${slug%.*}"; \
      {{CARGO}} run -p katana-render-runtime-cli -- plantuml render --input "$file" --output "{{output}}/$slug.svg"; \
    done

# Render krr PlantUML SVG fixtures with the prebuilt krr binary
plantuml-render-prebuilt fixtures output='tmp/krr-plantuml-rendered':
    @rm -rf "{{output}}"
    @mkdir -p "{{output}}"
    @for file in "{{fixtures}}"/*.puml "{{fixtures}}"/*.md; do \
      [ -e "$file" ] || continue; \
      [ "$(basename "$file")" = "README.md" ] && continue; \
      slug=$(basename "$file"); \
      slug="${slug%.*}"; \
      "{{KRR_BIN}}" plantuml render --input "$file" --output "{{output}}/$slug.svg"; \
    done

# Update PlantUML reference SVG fixtures
plantuml-reference fixtures output='tmp/krr-plantuml-reference':
    just plantuml-install
    bun run scripts/plantuml/diagram-update.ts --fixtures "{{fixtures}}" --output "{{output}}/official-svg" --jar "{{PLANTUML_CACHE_JAR}}" --dark-mode
    bun run scripts/mermaid/rasterize-svg-dir.ts --input "{{output}}/official-svg" --output "{{fixtures}}/official-dark" --theme dark

# Compare PlantUML fixtures with official dark-mode reference score
plantuml-compare fixtures min_score='100' output='tmp/krr-plantuml':
    just plantuml-render "{{fixtures}}" "{{output}}/rendered"
    bun run scripts/mermaid/rasterize-svg-dir.ts --input "{{output}}/rendered" --output "{{output}}/rendered-browser" --theme dark
    bun run scripts/plantuml/reference-compare.ts --official "{{fixtures}}/official-dark" --katana "{{output}}/rendered-browser" --output "{{output}}/comparison" --min-score "{{min_score}}"

# Compare PlantUML fixtures using the prebuilt krr binary
plantuml-compare-prebuilt fixtures min_score='100' output='tmp/krr-plantuml':
    just plantuml-render-prebuilt "{{fixtures}}" "{{output}}/rendered"
    bun run scripts/mermaid/rasterize-svg-dir.ts --input "{{output}}/rendered" --output "{{output}}/rendered-browser" --theme dark
    bun run scripts/plantuml/reference-compare.ts --official "{{fixtures}}/official-dark" --katana "{{output}}/rendered-browser" --output "{{output}}/comparison" --min-score "{{min_score}}"

# Compare representative PlantUML patterns for CI/CD
plantuml-compare-ci min_score='100':
    just krr-build
    just plantuml-compare-prebuilt tests/fixtures/plantuml/official "{{min_score}}" tmp/krr-plantuml-ci

# Render PlantUML fixtures for a timing smoke check
plantuml-bench fixtures:
    @start=$(date +%s); just plantuml-render "{{fixtures}}" tmp/krr-plantuml-bench; end=$(date +%s); elapsed=$((end - start)); echo "plantuml fixtures rendered in ${elapsed}s"
