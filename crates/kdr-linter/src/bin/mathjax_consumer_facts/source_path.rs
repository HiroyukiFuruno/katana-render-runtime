use super::super::canonical_path::CanonicalPath;
use std::fs;
use std::path::{Component, Path};

pub(super) struct SourcePath;

impl SourcePath {
    pub(super) fn opaque_bytes(root: &Path, relative: &str) -> Result<Vec<u8>, String> {
        /* WHY: Windows の拡張パスに結合すると親参照が消えるので、入力のまま検査する。 */
        if Path::new(relative)
            .components()
            .any(|c| c == Component::ParentDir)
        {
            return Err(format!("unsafe-source-path:{relative}"));
        }
        let candidate = root.join(relative);
        let path = candidate
            .canonicalize()
            .map_err(|error| format!("missing-source:{relative}:{error}"))?;
        let canonical_root = root
            .canonicalize()
            .map_err(|error| format!("missing-source-root:{error}"))?;
        if !path.starts_with(&canonical_root)
            || CanonicalPath::for_comparison(&path) != CanonicalPath::for_comparison(&candidate)
        {
            return Err(format!("unsafe-source-path:{relative}"));
        }
        fs::read(&path).map_err(|error| format!("read-source:{relative}:{error}"))
    }
}

#[cfg(test)]
mod tests {
    use super::SourcePath;

    #[test]
    fn parent_reference_is_rejected_before_filesystem_resolution() -> std::io::Result<()> {
        let temporary = tempfile::tempdir()?;
        let root = temporary.path().canonicalize()?;
        std::fs::write(root.join("source.rs"), b"fn example() {}")?;
        let input = "missing/../source.rs";
        assert_eq!(
            SourcePath::opaque_bytes(&root, input),
            Err(format!("unsafe-source-path:{input}"))
        );
        Ok(())
    }

    #[test]
    fn existing_absolute_input_cannot_use_a_missing_source_root() -> std::io::Result<()> {
        let temporary = tempfile::tempdir()?;
        let input = temporary.path().join("source.rs");
        std::fs::write(&input, b"fn example() {}")?;
        let missing_root = temporary.path().join("missing");
        assert!(
            SourcePath::opaque_bytes(&missing_root, input.to_string_lossy().as_ref())
                .is_err_and(|error| error.starts_with("missing-source-root:"))
        );
        Ok(())
    }
}
