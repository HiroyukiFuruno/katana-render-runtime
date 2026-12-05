use super::{ACTIVE, Snapshot};

pub(in crate::markdown::svg_rasterize) struct Scope {
    previous: Option<Snapshot>,
}

impl Scope {
    pub(in crate::markdown::svg_rasterize) fn enter() -> Self {
        Self {
            previous: ACTIVE.with(|active| active.replace(Some(Snapshot::default()))),
        }
    }

    pub(in crate::markdown::svg_rasterize) fn snapshot(&self) -> Snapshot {
        ACTIVE.with(|active| match active.borrow().as_ref() {
            Some(snapshot) => snapshot.clone(),
            None => Snapshot::default(),
        })
    }

    pub(in crate::markdown::svg_rasterize) fn enter_for_text(text: &str) -> Self {
        let snapshot = Snapshot {
            target_text: Some(text.to_owned()),
            ..Snapshot::default()
        };
        Self {
            previous: ACTIVE.with(|active| active.replace(Some(snapshot))),
        }
    }

    pub(in crate::markdown::svg_rasterize) fn enter_for_svg_text(text: &str, id: &str) -> Self {
        let snapshot = Snapshot {
            target_text: Some(text.to_owned()),
            target_text_id: Some(id.to_owned()),
            ..Snapshot::default()
        };
        Self {
            previous: ACTIVE.with(|active| active.replace(Some(snapshot))),
        }
    }

    pub(in crate::markdown::svg_rasterize) fn enter_for_svg_font(
        text: &str,
        id: &str,
        family: &str,
    ) -> Self {
        let snapshot = Snapshot {
            target_text: Some(text.to_owned()),
            target_text_id: Some(id.to_owned()),
            target_font_family: Some(family.to_owned()),
            ..Snapshot::default()
        };
        Self {
            previous: ACTIVE.with(|active| active.replace(Some(snapshot))),
        }
    }
}

impl Drop for Scope {
    fn drop(&mut self) {
        ACTIVE.with(|active| {
            *active.borrow_mut() = self.previous.take();
        });
    }
}
