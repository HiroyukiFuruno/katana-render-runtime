from __future__ import annotations

import gc
import unittest
import weakref
from collections.abc import Sequence
from pathlib import Path
from performance_gate_fixture import gate


class CommittedRecordsCacheTestQueryLifetimeUnknownAndCases(unittest.TestCase):
    def test_query_lifetime_unknown_and_invalid_batches(self) -> None:
        calls: list[str] = []
        oid = "1" * 40

        def query(_root: Path, args: Sequence[str], payload: bytes | None, _text: bool) -> bytes:
            calls.append(args[0])
            if args[0] == "ls-tree":
                return f"100644 blob {oid}\tfile\0".encode()
            return f"{oid} blob 1\nx\n".encode()

        gate.committed_records(Path("/first"), git_query=query)
        reference = weakref.ref(query)
        del query
        gc.collect()
        self.assertIsNone(reference())

        class NonWeakQuery:
            __slots__ = ()

            def __call__(self, _root: Path, args: Sequence[str], _payload: bytes | None,
                         _text: bool) -> bytes:
                calls.append(args[0])
                if args[0] == "ls-tree":
                    return f"100644 blob {oid}\tfile\0".encode()
                return f"{oid} blob 1\nx\n".encode()

        before = calls.count("cat-file")
        for _ in range(2):
            gate.committed_records(Path("/first"), git_query=NonWeakQuery())
        self.assertEqual(calls.count("cat-file") - before, 2)

        def relative_query(_root: Path, args: Sequence[str], _payload: bytes | None,
                           _text: bool) -> bytes:
            calls.append(args[0])
            if args[0] == "ls-tree":
                return f"100644 blob {oid}\tfile\0".encode()
            return f"{oid} blob 1\nx\n".encode()
        for root in (Path("relative-repository"), Path("/first/../first")):
            before = calls.count("cat-file")
            for _ in range(2):
                gate.committed_records(root, git_query=relative_query)
            self.assertEqual(calls.count("cat-file") - before, 2)

        for invalid in ("HEAD", "g" * 40):
            def symbolic(_root: Path, args: Sequence[str], payload: bytes | None, _text: bool,
                         *, selected: str = invalid) -> bytes:
                calls.append(args[0])
                if args[0] == "ls-tree":
                    return f"100644 blob {selected}\tfile\0".encode()
                return f"{selected} blob 1\nx\n".encode()
            before = calls.count("cat-file")
            gate.committed_records(Path("/first"), git_query=symbolic)
            gate.committed_records(Path("/first"), git_query=symbolic)
            self.assertEqual(calls.count("cat-file") - before, 2)

        def corrupt(_root: Path, args: Sequence[str], payload: bytes | None, _text: bool) -> bytes:
            calls.append(args[0])
            if args[0] == "ls-tree":
                return f"100644 blob {oid}\tfile\0".encode()
            return f"{oid} blob 2\nx\n".encode()
        before = calls.count("cat-file")
        for _ in range(2):
            with self.assertRaises(ValueError):
                gate.committed_records(Path("/first"), git_query=corrupt)
        self.assertEqual(calls.count("cat-file") - before, 2)
