from __future__ import annotations

import shutil
import sys
import unittest

import debug_object_cases_macho as macho
import debug_object_cases_archive_selection as archive_selection
import debug_object_cases_archive_proof as archive_proof
import debug_object_cases_capture as capture
import debug_object_cases_progress as progress
import debug_object_cases_index as index
import debug_object_cases_unlink as unlink
import debug_object_cases_snapshots as snapshots
import debug_object_cases_factory as factory
import debug_object_cases_missing as missing
import debug_object_cases_llvm_archives as llvm_archives
import debug_object_cases_llvm_incremental as llvm_incremental
import debug_object_cases_llvm_goal as llvm_goal
import debug_object_cases_llvm_missing as llvm_missing
from debug_object_cases_fixture import _macho as _macho, _symtab as _symtab


class DebugObjectOwnershipTests(
    macho.MachOParsing,
    archive_selection.ArchiveSelection,
    archive_proof.ArchiveEvidence,
    capture.ObjectCapture,
    progress.ProgressLogging,
    index.AliasIndex,
    unlink.OwnedUnlink,
    snapshots.SnapshotVerification,
    factory.ReaderSelection,
    missing.MissingReferences,
):
    pass


@unittest.skipUnless(
    sys.platform == "darwin" and shutil.which("cargo-sweep") and shutil.which("xcrun"),
    "actual LLVM finite transaction requires macOS developer tools",
)
class ActualLLVMFiniteTransactionTests(
    llvm_archives.LLVMArchiveConsumers,
    llvm_incremental.LLVMIncrementalAliases,
    llvm_goal.LLVMInsufficientGoal,
    llvm_missing.LLVMMissingArchive,
):
    pass


if __name__ == "__main__":
    unittest.main()
