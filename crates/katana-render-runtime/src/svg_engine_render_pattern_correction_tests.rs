use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::path::{Path, PathBuf};
use tiny_skia::Pixmap;

#[path = "svg_engine_render_pattern_correction_contract_tests.rs"]
mod contract_tests;

const MANIFEST: &str = "tests/fixtures/svg-engine/browser-corrections/pattern/manifest.json";
const MANIFEST_SHA: &str = "fcf2525111a1183588846ac2e9ff6c028084de8edb4614ae8b8c36837bc4303d";
const CAPTURE_SIZE: u32 = 300;
const RGBA_CHANNELS: usize = 4;
const ALPHA_INDEX: usize = 3;
const ALPHA_MAX: u32 = 255;
const ALPHA_ROUNDING: u32 = 127;
const UPSTREAM: &str = "tests/fixtures/svg-engine/upstream/resvg/tests/tests/";
const MEMBERS: [&str; 9] = [
    "paint-servers/pattern/pattern-on-child.svg",
    "paint-servers/pattern/recursive-on-child.svg",
    "painting/context/with-pattern-and-transform-in-use.svg",
    "paint-servers/pattern/invalid-patternUnits-and-patternContentUnits.svg",
    "paint-servers/pattern/out-of-order-referencing.svg",
    "painting/context/with-pattern-objectBoundingBox-in-use.svg",
    "paint-servers/pattern/self-recursive-on-child.svg",
    "paint-servers/pattern/self-recursive.svg",
    "paint-servers/pattern/text-child.svg",
];

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Manifest {
    version: u32,
    browser_executable: String,
    browser_version: String,
    browser_sha256: String,
    width: u32,
    height: u32,
    device_scale_factor: u32,
    background: String,
    font: String,
    font_sha256: String,
    font_loading: String,
    capture: String,
    cases: Vec<Case>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Case {
    source: String,
    source_sha256: String,
    upstream: String,
    upstream_sha256: String,
    browser: String,
    browser_sha256: String,
}

fn root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn hash(bytes: &[u8]) -> String {
    Sha256::digest(bytes)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect()
}

pub(super) fn is_member(input: &Path) -> bool {
    MEMBERS
        .iter()
        .any(|member| input.ends_with(Path::new(&format!("{UPSTREAM}{member}"))))
}

fn read_pinned(root: &Path, path: &str, expected: &str) -> Result<Vec<u8>, String> {
    let bytes = std::fs::read(root.join(path)).map_err(|error| format!("read {path}: {error}"))?;
    if hash(&bytes) != expected {
        return Err(format!("checksum mismatch: {path}"));
    }
    Ok(bytes)
}

fn manifest(root: &Path) -> Result<Manifest, String> {
    let bytes = read_pinned(root, MANIFEST, MANIFEST_SHA)?;
    let manifest: Manifest = serde_json::from_slice(&bytes).map_err(|error| error.to_string())?;
    validate_manifest(root, &manifest)?;
    Ok(manifest)
}

fn validate_manifest(root: &Path, manifest: &Manifest) -> Result<(), String> {
    validate_metadata(manifest)?;
    read_pinned(root, &manifest.font, &manifest.font_sha256)?;
    if manifest.cases.len() != MEMBERS.len() {
        return Err("incorrect pattern fixture count".into());
    }
    for member in MEMBERS {
        validate_case(root, manifest, member)?;
    }
    Ok(())
}

fn validate_metadata(manifest: &Manifest) -> Result<(), String> {
    if manifest.version != 1
        || manifest.browser_executable
            != "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        || manifest.browser_version != "158.0.8127.108"
        || manifest.browser_sha256
            != "ba5c0957218608175ae9a97f6641b9ba6228cda4c32145e79b07a4a511ba3065"
        || (
            manifest.width,
            manifest.height,
            manifest.device_scale_factor,
        ) != (CAPTURE_SIZE, CAPTURE_SIZE, 1)
        || manifest.background != "transparent"
        || manifest.font_loading != "base64 embedded; document.fonts.ready awaited"
        || manifest.capture != "SVG element dimensions verified"
        || manifest.font
            != "tests/fixtures/svg-engine/upstream/resvg/tests/fonts/NotoSans-Regular.ttf"
    {
        return Err("invalid browser capture metadata".into());
    }
    Ok(())
}

fn validate_case(root: &Path, manifest: &Manifest, member: &str) -> Result<(), String> {
    let source = format!("{UPSTREAM}{member}");
    let cases: Vec<_> = manifest
        .cases
        .iter()
        .filter(|case| case.source == source)
        .collect();
    if cases.len() != 1 {
        return Err(format!("missing or duplicate fixture: {source}"));
    }
    let case = cases[0];
    let stem = Path::new(member)
        .file_stem()
        .and_then(|s| s.to_str())
        .ok_or("invalid stem")?;
    if case.upstream != source.replace(".svg", ".png")
        || case.browser
            != format!("tests/fixtures/svg-engine/browser-corrections/pattern/{stem}.png")
    {
        return Err(format!("invalid fixture paths: {source}"));
    }
    for (path, sha) in [
        (&case.source, &case.source_sha256),
        (&case.upstream, &case.upstream_sha256),
        (&case.browser, &case.browser_sha256),
    ] {
        read_pinned(root, path, sha)?;
    }
    Ok(())
}

fn premultiplied(png: &[u8]) -> Result<Vec<u8>, String> {
    let image = image::load_from_memory(png)
        .map_err(|error| error.to_string())?
        .to_rgba8();
    if image.dimensions() != (CAPTURE_SIZE, CAPTURE_SIZE) {
        return Err("pattern PNG dimensions must be 300x300".into());
    }
    let mut pixels = image.into_raw();
    for pixel in pixels.as_chunks_mut::<RGBA_CHANNELS>().0 {
        premultiply_pixel(pixel)?;
    }
    Ok(pixels)
}

fn premultiply_pixel(pixel: &mut [u8; RGBA_CHANNELS]) -> Result<(), String> {
    let alpha = u32::from(pixel[ALPHA_INDEX]);
    for channel in &mut pixel[..ALPHA_INDEX] {
        *channel = u8::try_from((u32::from(*channel) * alpha + ALPHA_ROUNDING) / ALPHA_MAX)
            .map_err(|error| error.to_string())?;
    }
    Ok(())
}

fn error_sum(left: &[u8], right: &[u8], tolerance: u8) -> Result<u64, String> {
    if left.len() != right.len() || left.is_empty() {
        return Err("pattern dimensions differ".into());
    }
    Ok(left
        .iter()
        .zip(right)
        .map(|(a, b)| u64::from(a.abs_diff(*b).saturating_sub(tolerance)))
        .sum())
}

fn passes(raw_error: u64, channels: u64, candidate_error: u64, upstream_error: u64) -> bool {
    channels > 0
        && raw_error * 100 <= channels * u64::from(ALPHA_MAX)
        && candidate_error <= upstream_error
}

pub(super) fn assert_corrected(input: &Path, pixmap: &Pixmap) -> Result<(), String> {
    let root = root();
    let manifest = manifest(&root)?;
    let case = manifest
        .cases
        .iter()
        .find(|case| input.ends_with(Path::new(&case.source)))
        .ok_or("unknown pattern fixture")?;
    if (pixmap.width(), pixmap.height()) != (manifest.width, manifest.height) {
        return Err("native pattern dimensions differ".into());
    }
    let browser = premultiplied(&read_pinned(&root, &case.browser, &case.browser_sha256)?)?;
    let upstream = premultiplied(&read_pinned(&root, &case.upstream, &case.upstream_sha256)?)?;
    let actual = pixmap.data();
    let raw_error = error_sum(actual, &browser, 0)?;
    let candidate_error = error_sum(actual, &browser, 1)?;
    let upstream_error = error_sum(&upstream, &browser, 1)?;
    if !passes(
        raw_error,
        u64::try_from(actual.len()).map_err(|error| error.to_string())?,
        candidate_error,
        upstream_error,
    ) {
        return Err(format!(
            "{}: raw error {raw_error}, tolerated candidate {candidate_error}, upstream {upstream_error}",
            input.display()
        ));
    }
    Ok(())
}
