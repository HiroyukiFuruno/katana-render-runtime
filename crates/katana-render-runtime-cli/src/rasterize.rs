use anyhow::Context;
use katana_render_runtime::markdown::svg_rasterize::{RasterizedSvg, SvgRasterizeOps};
use std::path::{Path, PathBuf};
use tiny_skia::{IntSize, Pixmap};

pub(super) fn rasterize(input: &Path, output: &Path) -> anyhow::Result<()> {
    if input.is_dir() {
        return rasterize_directory(input, output);
    }
    rasterize_file(input, output)
}

fn rasterize_directory(input: &Path, output: &Path) -> anyhow::Result<()> {
    let inputs = svg_files(input)?;
    anyhow::ensure!(
        !inputs.is_empty(),
        "no regular SVG files in {}",
        input.display()
    );
    std::fs::create_dir_all(output)
        .with_context(|| format!("failed to create PNG directory {}", output.display()))?;
    ensure_empty_png_directory(output)?;
    for input_path in inputs {
        let file_name = input_path
            .file_name()
            .context("SVG input has no file name")?;
        let output_path = output.join(file_name).with_extension("png");
        rasterize_file(&input_path, &output_path)?;
    }
    Ok(())
}

fn svg_files(input: &Path) -> anyhow::Result<Vec<PathBuf>> {
    let mut paths = Vec::new();
    for entry in std::fs::read_dir(input)
        .with_context(|| format!("failed to read SVG directory {}", input.display()))?
    {
        let entry = entry?;
        let path = entry.path();
        if entry.file_type()?.is_file() && path.extension().is_some_and(|ext| ext == "svg") {
            paths.push(path);
        }
    }
    paths.sort();
    Ok(paths)
}

fn ensure_empty_png_directory(output: &Path) -> anyhow::Result<()> {
    let existing = std::fs::read_dir(output)?.next().transpose()?;
    anyhow::ensure!(
        existing.is_none(),
        "PNG output directory is not empty: {}",
        output.display()
    );
    Ok(())
}

fn rasterize_file(input: &Path, output: &Path) -> anyhow::Result<()> {
    let svg = std::fs::read_to_string(input)
        .with_context(|| format!("failed to read SVG {}", input.display()))?;
    let raster = SvgRasterizeOps::rasterize_svg(&svg, 1.0)
        .map_err(|error| anyhow::anyhow!("failed to rasterize SVG {}: {error}", input.display()))?;
    let png = encode_raster_png(raster)?;
    let mut file = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(output)
        .with_context(|| format!("failed to create PNG {}", output.display()))?;
    write_png_bytes(&mut file, output, &png)
}

pub(super) fn encode_raster_png(raster: RasterizedSvg) -> anyhow::Result<Vec<u8>> {
    let size =
        IntSize::from_wh(raster.width, raster.height).context("invalid raster dimensions")?;
    /* WHY: KRRの描画結果はpremultiplied RGBA。PNGはstraight alphaを要求する。 */
    let pixmap = Pixmap::from_vec(raster.rgba, size).context("invalid raster pixel buffer")?;
    Ok(pixmap.encode_png()?)
}

pub(super) fn write_png_bytes(
    file: &mut std::fs::File,
    output: &Path,
    png: &[u8],
) -> anyhow::Result<()> {
    std::io::Write::write_all(file, png)
        .with_context(|| format!("failed to write PNG {}", output.display()))
}

#[cfg(test)]
mod tests {
    #[test]
    fn svg_directory_inventory_reports_a_missing_directory()
    -> Result<(), Box<dyn std::error::Error>> {
        let fixture = tempfile::tempdir()?;
        let error = super::svg_files(&fixture.path().join("missing-directory"))
            .err()
            .ok_or("missing directory must fail")?;
        assert!(error.to_string().contains("failed to read SVG directory"));
        Ok(())
    }
}
