use super::{SourceProof, source_proof_fields};

#[test]
fn source_proof_distinguishes_unavailable_data_from_mismatched_data() {
    assert_eq!(source_proof_fields(None), (None, None));
    for bytes_equal in [false, true] {
        for index_equal in [false, true] {
            let proof = SourceProof {
                bytes_equal,
                index_equal,
            };
            assert_eq!(
                source_proof_fields(Some(proof)),
                (Some(bytes_equal), Some(index_equal))
            );
        }
    }
}
