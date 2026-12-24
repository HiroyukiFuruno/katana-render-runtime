# 同一sourceの時間と保持メモリを再検証し、現行ポリシーで全84条件を要求する。
html-performance-nonregression-check:
    {{HTML_PERFORMANCE_SCIPY_ENV}} python3 scripts/release/run_html_performance.py --bootstrap {{HTML_PERFORMANCE_REPLAY_ARGS}}verify --require-current-memory-policy

html-performance-publication-check:
    @set -euo pipefail; source="$(bash scripts/release/html-publication-source.sh {{quote(VERSION)}})"; \
      mode=""; \
      if [[ "$source" == legacy-performance ]]; then \
        mode="$(bash scripts/release/html-performance-publication-mode.sh {{quote(VERSION)}})"; \
      fi; \
      if [[ "$source" == legacy-performance && "$mode" == deferred-to-issue-106 ]]; then \
        echo 'HTML性能の公開判定は承認済みの固定版に限り#106へ持ち越し。正式性能合格ではない。'; \
      elif [[ "$source" == html-package-owner ]]; then \
        python3 -B scripts/release/module_packages.py html; \
        python3 -B scripts/release/html_owner_proof.py; \
      elif [[ "$source" == legacy-performance ]]; then \
        just html-performance-nonregression-check; \
      else echo "unsupported HTML publication source: $source" >&2; exit 2; fi

# Git管理されたHTML性能履歴から現行基準または指定recordを表示する。
html-performance-history record_id='':
    bun run scripts/html/performance-history-cli.ts --root {{quote(REPO_ROOT)}} {{if record_id == "" { "" } else { "--record-id " + quote(record_id) }}}

# 同一SHAの完了した実測CIからimmutableな生計測証跡を取得する。
html-performance-evidence-acquire:
    {{HTML_PERFORMANCE_SCIPY_ENV}} python3 scripts/release/run_html_performance.py --bootstrap verify --acquire

# 元測定と現HEADのbuild proofを検証し、再利用要求を排他的に作る。
html-performance-evidence-reuse measured_dir measured_manifest_sha256 current_build_dir current_build_manifest_sha256 current_build_artifact_path current_build_artifact_sha256 request_output:
    {{HTML_PERFORMANCE_SCIPY_ENV}} python3 scripts/release/run_html_performance.py --bootstrap reuse --repo {{quote(REPO_ROOT)}} --measured-dir {{quote(measured_dir)}} --measured-manifest-sha256 {{quote(measured_manifest_sha256)}} --current-build-dir {{quote(current_build_dir)}} --current-build-manifest-sha256 {{quote(current_build_manifest_sha256)}} --current-build-artifact-path {{quote(current_build_artifact_path)}} --current-build-artifact-sha256 {{quote(current_build_artifact_sha256)}} --request-output {{quote(request_output)}} --require-current-memory-policy

html-performance-evidence-promote evidence_dir promotion_evidence_dir run_id reuse_request='':
    {{HTML_PERFORMANCE_SCIPY_ENV}} python3 scripts/release/run_html_performance.py --bootstrap promote --repo {{quote(REPO_ROOT)}} --evidence-dir {{quote(evidence_dir)}} --promotion-evidence-dir {{quote(promotion_evidence_dir)}} --run-id {{quote(run_id)}}{{if reuse_request == "" { "" } else { " --reuse-request " + quote(reuse_request) }}}

# 既存catalog CLIで84条件のstage90 raw capture manifestを作る。
html-performance-catalog-captures output_root prior_observation='' prior_finalized='' chrome_executable='' chrome_sha256='' font_observer='false' diagnostic_conditions='':
    @set -euo pipefail; root={{quote(output_root)}}; retention=(); if [[ -n {{quote(prior_observation)}} || -n {{quote(diagnostic_conditions)}} ]]; then retention+=(--keep-previous); fi; python3 scripts/hooks/managed_validation_output.py --family html-stage90 --output "$root" "${retention[@]}" -- just html-performance-catalog-captures-owned "$root" {{quote(prior_observation)}} {{quote(prior_finalized)}} {{quote(chrome_executable)}} {{quote(chrome_sha256)}} {{quote(font_observer)}} {{quote(diagnostic_conditions)}}

[private]
html-performance-catalog-captures-owned output_root prior_observation='' prior_finalized='' chrome_executable='' chrome_sha256='' font_observer='false' diagnostic_conditions='':
    @set -euo pipefail; \
      output_relative={{quote(output_root)}}; \
      prior_observation={{quote(prior_observation)}}; \
      prior_finalized={{quote(prior_finalized)}}; \
      chrome_executable={{quote(chrome_executable)}}; \
      chrome_sha256={{quote(chrome_sha256)}}; \
      font_observer={{quote(font_observer)}}; \
      diagnostic_conditions={{quote(diagnostic_conditions)}}; \
      if [[ "$font_observer" != true && "$font_observer" != false ]]; then echo "font observer must be true or false" >&2; exit 2; fi; \
      if [[ -n "$chrome_executable" || -n "$chrome_sha256" ]]; then \
        if [[ "$chrome_executable" != /* || ! -f "$chrome_executable" || ! "$chrome_sha256" =~ ^[a-f0-9]{64}$ ]]; then echo "Chrome requires an absolute executable path and SHA-256 pin" >&2; exit 2; fi; \
      elif [[ "$font_observer" == true ]]; then echo "font observer requires a pinned Chrome executable" >&2; exit 2; fi; \
      if [[ -n "$prior_observation" || -n "$prior_finalized" ]]; then \
        if [[ -z "$prior_observation" || -z "$prior_finalized" || ! -f "$prior_observation" || ! -f "$prior_finalized" || -L "$prior_observation" || -L "$prior_finalized" ]]; then echo "resume requires both regular prior observation and finalized manifests" >&2; exit 2; fi; \
      fi; \
      if [[ -n "$diagnostic_conditions" && ( "$font_observer" != true || -n "$prior_observation" ) ]]; then echo "selected condition diagnostics require a pinned observer and a fresh capture" >&2; exit 2; fi; \
      if [[ ! "$output_relative" =~ ^tmp/html-performance-stage90/[A-Za-z0-9][A-Za-z0-9._-]*$ ]]; then echo "output root must be tmp/html-performance-stage90/<run-id>" >&2; exit 2; fi; \
      run_root={{quote(REPO_ROOT)}}/"$output_relative"; \
      tmp_root={{quote(REPO_ROOT + "/tmp")}}; \
      stage_root={{quote(REPO_ROOT + "/tmp/html-performance-stage90")}}; \
      if [[ -L "$tmp_root" || -L "$stage_root" ]]; then echo "refusing symlinked HTML stage90 output parent" >&2; exit 1; fi; \
      if [[ -e "$tmp_root" && ! -d "$tmp_root" || -e "$stage_root" && ! -d "$stage_root" ]]; then echo "HTML stage90 output parent is not a directory" >&2; exit 1; fi; \
      if [[ -e "$run_root" || -L "$run_root" ]]; then echo "refusing existing HTML stage90 output root: $run_root" >&2; exit 1; fi; \
      if [[ ! -e "$tmp_root" ]]; then mkdir "$tmp_root"; fi; \
      if [[ -L "$tmp_root" || ! -d "$tmp_root" ]]; then echo "HTML stage90 tmp root changed during creation" >&2; exit 1; fi; \
      if [[ ! -e "$stage_root" ]]; then mkdir "$stage_root"; fi; \
      if [[ -L "$stage_root" || ! -d "$stage_root" || -e "$run_root" || -L "$run_root" ]]; then echo "HTML stage90 output path changed during creation" >&2; exit 1; fi; \
      mkdir "$run_root"; \
      bun scripts/html/fidelity-acceptance-cli.ts catalog-stage90-plan "$run_root/plan.json"; \
      just capacity-admission; \
      python3 scripts/build/cargo_capacity_guard.py --root {{quote(REPO_ROOT)}} --target {{quote(REPO_ROOT + "/target")}} --state {{quote(REPO_ROOT + "/tmp/.cargo-capacity-guard-v2.json")}} -- {{HTML84_CARGO}} test --release -p katana-render-runtime --lib --no-run --locked --message-format=json > "$run_root/test-build.jsonl"; \
      if [[ -n "$diagnostic_conditions" ]]; then \
        read -r -a selected <<< "$diagnostic_conditions"; \
        bun scripts/html/fidelity-acceptance-cli.ts catalog-stage90-diagnostic-capture "$run_root/test-build.jsonl" "$run_root/plan.json" "$run_root/captures" --diagnostic-conditions "${selected[@]}" --chrome-executable "$chrome_executable" --chrome-executable-sha256 "$chrome_sha256" --font-observer; \
        test -s "$run_root/captures/catalog-stage90-diagnostic-captures.json"; \
        exit; \
      fi; \
      capture_args=(catalog-stage90-capture "$run_root/test-build.jsonl" "$run_root/plan.json" "$run_root/captures"); \
      if [[ -n "$prior_observation" ]]; then capture_args+=("$prior_observation" "$prior_finalized"); fi; \
      if [[ -n "$chrome_executable" ]]; then capture_args+=(--chrome-executable "$chrome_executable" --chrome-executable-sha256 "$chrome_sha256"); fi; \
      if [[ "$font_observer" == true ]]; then capture_args+=(--font-observer); fi; \
      bun scripts/html/fidelity-acceptance-cli.ts "${capture_args[@]}"; \
      test -s "$run_root/captures/catalog-stage90-captures.json"

# stage90 capture manifestで計測する。件数・条件ID・閉鎖済みbatchは必要に応じて指定する。
html-performance-evidence-produce catalog_manifest max_conditions='' condition_id='' resume_batch='' capture_launch_env='':
    @set -euo pipefail; \
      manifest={{quote(catalog_manifest)}}; \
      if [[ ! -f "$manifest" || -L "$manifest" ]]; then echo "catalog stage90 capture manifest is missing or not a regular file: $manifest" >&2; exit 2; fi; \
      report_path={{quote(HTML_INTERACTION_REPORT)}}; \
      if [[ "${GITHUB_ACTIONS:-}" == true ]]; then \
        binding_path="{{REPO_ROOT}}/tmp/html-performance-capacity/binding.json"; \
        binding_sha256="$(python3 scripts/build/initialize_ci_capacity_state.py --root "{{REPO_ROOT}}" --interaction-report "$report_path")"; \
        capacity_args=(--capacity-binding "$binding_path" --capacity-binding-sha256 "$binding_sha256"); \
      else \
        capacity_args=(--interaction-report "$report_path"); \
      fi; \
      batch_args=(); \
      max_conditions={{quote(max_conditions)}}; \
      condition_id={{quote(condition_id)}}; \
      resume_batch={{quote(resume_batch)}}; \
      capture_launch_env={{quote(capture_launch_env)}}; \
      if [[ -n "$max_conditions" ]]; then batch_args+=(--max-conditions "$max_conditions"); fi; \
      if [[ -n "$condition_id" ]]; then batch_args+=(--condition-id "$condition_id"); fi; \
      if [[ -n "$resume_batch" ]]; then batch_args+=(--resume-batch "$resume_batch"); fi; \
      if [[ -n "$capture_launch_env" ]]; then batch_args+=(--capture-launch-environment "$capture_launch_env"); fi; \
      {{HTML_PERFORMANCE_SCIPY_ENV}} python3 scripts/release/run_html_performance.py --bootstrap {{HTML_PERFORMANCE_REPLAY_ARGS}}produce --repo "{{REPO_ROOT}}" "${capacity_args[@]}" --catalog-plan "$manifest" ${batch_args[@]+"${batch_args[@]}"}

# HTML受入れとは独立にcandidate build proofだけを生成・検証する。
html-performance-candidate-build-proof output capacity_binding capacity_binding_sha256:
    {{HTML_PERFORMANCE_SCIPY_ENV}} python3 scripts/release/run_html_performance.py --bootstrap produce --repo {{quote(REPO_ROOT)}} --output {{quote(output)}} --capacity-binding {{quote(capacity_binding)}} --capacity-binding-sha256 {{quote(capacity_binding_sha256)}} --candidate-build-only
