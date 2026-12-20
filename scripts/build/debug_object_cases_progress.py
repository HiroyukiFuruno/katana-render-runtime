from __future__ import annotations

from contextlib import redirect_stderr
import io
import logging

import cargo_capacity_guard_debug_object_ownership as debug_ownership
from debug_object_cases_fixture import DebugObjectFixture, _symtab


class ProgressLogging(DebugObjectFixture):
    def test_progress_logging_is_silent_by_default_even_with_info_root_logger(
        self,
    ) -> None:
        root_logger = logging.getLogger()
        previous_level = root_logger.level
        root_logger.setLevel(logging.INFO)
        self.addCleanup(root_logger.setLevel, previous_level)
        output = io.StringIO()
        with redirect_stderr(output):
            self.capture(self.proof())
        self.assertEqual(output.getvalue(), "")

    def test_progress_logging_reports_bounded_counts_without_paths(self) -> None:
        logger = logging.getLogger(debug_ownership.PROGRESS_LOGGER_NAME)
        previous_level = logger.level
        logger.setLevel(logging.INFO)
        self.addCleanup(logger.setLevel, previous_level)
        output = io.StringIO()
        handler = logging.StreamHandler(output)
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        objects, _, groups = self.closed_alias_group()
        proof = self.proof(lambda _: _symtab(str(self.group_object)))

        self.capture(proof, candidates=objects, groups=groups)

        lines = output.getvalue().splitlines()
        self.assertLessEqual(len(lines), 8)
        self.assertTrue(
            any("phase=classify_headers state=complete" in line for line in lines)
        )
        self.assertTrue(
            any(
                "phase=llvm_queries state=complete processed=1 total=1" in line
                for line in lines
            )
        )
        self.assertTrue(any("direct_n_oso_object_groups=1" in x for x in lines))
        self.assertFalse(any(str(self.root) in line for line in lines))

    def test_progress_logging_counts_n_oso_rejected_archive_groups(self) -> None:
        candidate = self.deps / "candidate.rlib"
        candidate.write_bytes(self.archive.read_bytes())

        def query(argv: list[str]) -> str:
            return (
                "member.o\n" if argv[-2] == "-t" else _symtab(f"{candidate}(member.o)")
            )

        logger = logging.getLogger(debug_ownership.PROGRESS_LOGGER_NAME)
        previous_level = logger.level
        logger.setLevel(logging.INFO)
        self.addCleanup(logger.setLevel, previous_level)
        output = io.StringIO()
        handler = logging.StreamHandler(output)
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        self.archive_proof(query).capture_archives(
            self.census(), (), (frozenset({candidate}),)
        )

        self.assertIn("n_oso_archive_groups=1", output.getvalue())
