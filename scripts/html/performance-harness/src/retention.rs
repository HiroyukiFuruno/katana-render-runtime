use std::io::{self, BufRead, Write};

use candidate::{HtmlBrowserSource, HtmlRuntime};

use super::{
    hex_digest, measure_one,
    options::{parse_options, OperationPlan},
    HtmlBrowserViewport,
};

const WARMUP_CYCLES: usize = 5;
const MEASUREMENT_CYCLES: usize = 25;
const DIAGNOSTIC_CYCLES: usize = 100;
const SAMPLES_PER_PAIR: usize = 5;

#[derive(Debug, PartialEq, Eq)]
pub(super) enum Mode {
    Standard,
    Diagnostic,
    OpenCloseDiagnostic,
}

pub(super) fn mode(argument: Option<&std::ffi::OsStr>) -> Option<Mode> {
    match argument.and_then(std::ffi::OsStr::to_str) {
        Some("--retention") => Some(Mode::Standard),
        Some("--retention-diagnostic") => Some(Mode::Diagnostic),
        Some("--retention-open-close-diagnostic") => Some(Mode::OpenCloseDiagnostic),
        _ => None,
    }
}

impl Mode {
    fn total_cycles(&self) -> usize {
        WARMUP_CYCLES
            + match self {
                Self::Standard => MEASUREMENT_CYCLES,
                Self::Diagnostic | Self::OpenCloseDiagnostic => DIAGNOSTIC_CYCLES,
            }
    }
}

pub(super) fn run(mode: Mode) -> Result<(), Box<dyn std::error::Error>> {
    let options = parse_options(std::env::args_os().skip(2))?;
    let html = std::fs::read(&options.input)?;
    let source_hash = hex_digest(&html);
    let viewport = HtmlBrowserViewport::new(options.width, options.height, options.scale)?;
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut input = stdin.lock();
    let mut output = stdout.lock();
    for cycle in 0..mode.total_cycles() {
        let sample = measure_cycle(
            &mode,
            &html,
            &source_hash,
            viewport,
            cycle,
            &options.operation_plan,
        )?;
        write!(output, "SAMPLE {cycle} ")?;
        serde_json::to_writer(&mut output, &sample)?;
        writeln!(output)?;
        output.flush()?;
        drop(sample);
        writeln!(output, "READY {cycle}")?;
        output.flush()?;
        require_ack(&mut input, cycle)?;
    }
    Ok(())
}

fn measure_cycle(
    mode: &Mode,
    html: &[u8],
    source_hash: &str,
    viewport: HtmlBrowserViewport,
    cycle: usize,
    operation_plan: &OperationPlan,
) -> Result<serde_json::Value, Box<dyn std::error::Error>> {
    if *mode == Mode::OpenCloseDiagnostic {
        open_and_close(html, source_hash, viewport)?;
        return Ok(serde_json::json!({"sample": cycle}));
    }
    measure_one(
        html,
        source_hash,
        viewport,
        cycle % SAMPLES_PER_PAIR,
        operation_plan,
    )
}

fn open_and_close(
    html: &[u8],
    source_hash: &str,
    viewport: HtmlBrowserViewport,
) -> Result<(), Box<dyn std::error::Error>> {
    let origin = format!("file:///krr-performance/{source_hash}.html");
    let source = HtmlBrowserSource::new(String::from_utf8(html.to_vec())?, origin)?;
    HtmlRuntime.open(source, viewport)?.close()?;
    Ok(())
}

fn require_ack(input: &mut impl BufRead, cycle: usize) -> Result<(), Box<dyn std::error::Error>> {
    let mut line = String::new();
    if input.read_line(&mut line)? == 0 || line != format!("ACK {cycle}\n") {
        return Err("retention probe acknowledgement differs".into());
    }
    Ok(())
}

#[cfg(test)]
#[path = "retention_tests.rs"]
mod tests;
