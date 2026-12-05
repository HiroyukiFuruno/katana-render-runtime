use resvg::usvg::fontdb::{Database, Source};
use std::{
    collections::BTreeSet,
    path::{Path, PathBuf},
};

pub(super) const FAMILY: &str = ".hiragino kaku gothic interface";
const SYSTEM_FONTS: &str = "/System/Library/Fonts";
const COLLECTION_PREFIX: &str = "ヒラギノ角ゴシック W";
const COLLECTION_SUFFIX: &str = ".ttc";
const EXPECTED_COLLECTIONS: usize = 10;

pub(super) fn resolve() -> Option<BTreeSet<PathBuf>> {
    let paths = interface_collections(Path::new(SYSTEM_FONTS))?;
    (paths.len() == EXPECTED_COLLECTIONS && paths.iter().all(|path| has_interface_face(path)))
        .then_some(paths)
}

fn interface_collections(directory: &Path) -> Option<BTreeSet<PathBuf>> {
    let mut paths = BTreeSet::new();
    for entry in std::fs::read_dir(directory).ok()? {
        let entry = entry.ok()?;
        let name = entry.file_name();
        let Some(name) = name.to_str() else { continue };
        if !name.starts_with(COLLECTION_PREFIX) || !name.ends_with(COLLECTION_SUFFIX) {
            continue;
        }
        let path = entry.path();
        if !entry.file_type().ok()?.is_file() || path.canonicalize().ok()? != path {
            return None;
        }
        paths.insert(path);
    }
    Some(paths)
}

fn has_interface_face(path: &Path) -> bool {
    let mut db = Database::new();
    db.load_font_source(Source::File(path.to_path_buf()));
    db.faces().any(|face| {
        face.families
            .iter()
            .any(|(family, _)| family.eq_ignore_ascii_case(FAMILY))
    })
}

#[cfg(test)]
mod tests {
    use super::{FAMILY, resolve};

    #[test]
    fn targeted_interface_collections_match_system_scan() -> Result<(), &'static str> {
        let expected = super::super::scan_system_font_paths(&[FAMILY].into_iter().collect());
        let actual = resolve().ok_or("system interface font collections unavailable")?;
        assert_eq!(actual, expected);
        Ok(())
    }

    #[test]
    fn matching_collection_symlink_is_rejected() -> Result<(), Box<dyn std::error::Error>> {
        let directory = tempfile::tempdir()?;
        let target = directory.path().join("target");
        std::fs::write(&target, b"not a font")?;
        let link = directory.path().join(format!(
            "{}3{}",
            super::COLLECTION_PREFIX,
            super::COLLECTION_SUFFIX
        ));
        std::os::unix::fs::symlink(target, link)?;
        assert!(super::interface_collections(directory.path()).is_none());
        Ok(())
    }
}
