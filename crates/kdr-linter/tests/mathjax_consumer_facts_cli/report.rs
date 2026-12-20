use super::FactsMode;
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::fs;
use std::path::Path;

fn assert_fact_provenance(mode: FactsMode, report: &Value) -> Result<&[Value], String> {
    if report["schema"] != mode.schema() {
        return Err(format!("{} schema differs", mode.name()));
    }
    if report["status"] != "verified" {
        return Err(format!("{} status is not verified", mode.name()));
    }

    let facts = report["facts"]
        .as_array()
        .ok_or_else(|| format!("{} report must contain an array of facts", mode.name()))?;
    if facts.is_empty() {
        return Err(format!("{} report must contain facts", mode.name()));
    }
    if facts
        .iter()
        .any(|fact| fact["id"].as_str().is_none() || fact["path"].as_str().is_none())
    {
        return Err(format!(
            "{} facts must retain id/path provenance",
            mode.name()
        ));
    }

    Ok(facts)
}

fn assert_input_hashes(mode: FactsMode, report: &Value, root: &Path) -> Result<(), String> {
    let hashes = report["inputSha256"]
        .as_object()
        .ok_or_else(|| format!("{} report must contain inputSha256", mode.name()))?;
    if hashes.is_empty() {
        return Err(format!("{} report must contain input hashes", mode.name()));
    }
    for (path, hash) in hashes {
        let expected = hash
            .as_str()
            .filter(|value| value.len() == 64 && value.bytes().all(|byte| byte.is_ascii_hexdigit()))
            .ok_or_else(|| format!("{} has an invalid input hash for {path}", mode.name()))?;
        let input = Path::new(path);
        let input = if input.is_absolute() {
            input.to_path_buf()
        } else {
            root.join(input)
        };
        let bytes = fs::read(&input)
            .map_err(|error| format!("{} input {path} is unreadable: {error}", mode.name()))?;
        let actual = sha256(&bytes);
        if actual != expected {
            return Err(format!("{} input hash differs for {path}", mode.name()));
        }
    }
    Ok(())
}

pub(super) fn sha256(bytes: &[u8]) -> String {
    Sha256::digest(bytes)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect()
}

pub(super) fn assert_common_report(
    mode: FactsMode,
    report: &Value,
    root: &Path,
) -> Result<(), String> {
    assert_fact_provenance(mode, report)?;
    assert_input_hashes(mode, report, root)
}

fn assert_native_width_contract(facts: &[Value], report: &Value) -> Result<(), String> {
    let ids = facts
        .iter()
        .filter_map(|fact| fact["id"].as_str())
        .collect::<Vec<_>>();
    for expected in [
        "hash-fields",
        "svg-id-hash-route",
        "render-cache-hash-route",
    ] {
        if !ids.contains(&expected) {
            return Err(format!("native width facts missing {expected}"));
        }
    }
    if report["nativeExecutionVerified"] != false || report["performanceVerified"] != false {
        return Err("Native width report has unexpected verification flags".to_owned());
    }
    Ok(())
}

pub(super) fn assert_mode_contract(mode: FactsMode, report: &Value) -> Result<(), String> {
    let facts = report["facts"]
        .as_array()
        .ok_or_else(|| format!("{} report must contain facts", mode.name()))?;
    match mode {
        FactsMode::Mathjax => {
            if report["generatedGlobalVerified"] != false
                || report["overrideContentVerified"] != false
            {
                return Err("MathJax report has unexpected verification flags".to_owned());
            }
        }
        FactsMode::MermaidClassic => {
            if report["sourceProofVerified"] != true
                || report["nativeExecutionVerified"] != false
                || report["requestBytesVerified"] != false
                || report["acceptedConsumerClosure"] != false
            {
                return Err("Mermaid classic report has unexpected verification flags".to_owned());
            }
        }
        FactsMode::NativeWidthHash => assert_native_width_contract(facts, report)?,
    }
    Ok(())
}
