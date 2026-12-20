from __future__ import annotations

import hashlib
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from performance_gate_fixture import gate


class CommittedRecordsCacheTestBlobFactCacheEvictsCases(unittest.TestCase):
    def test_blob_fact_cache_evicts_least_recently_used_at_capacity(self) -> None:
        capacity = 32768
        oids = tuple(f"{index:040x}" for index in range(1, capacity + 2))
        batches: list[tuple[str, ...]] = []
        def query(root: Path, args: Sequence[str], input_bytes: bytes | None, text: bool) -> bytes:
            if args[0] == "ls-tree":
                if args[-1] == "full":
                    selected = oids[:capacity]
                elif args[-1] == "over":
                    selected = oids
                elif args[-1] == "new":
                    selected = (oids[-1],)
                elif args[-1] == "second":
                    selected = (oids[1],)
                else:
                    selected = (oids[0],)
                return b"".join(f"100644 blob {oid}\tfile-{index}\0".encode()
                                for index, oid in enumerate(selected))
            if input_bytes is None:
                raise AssertionError("missing Git batch input")
            requested = tuple(input_bytes.decode("ascii").splitlines())
            batches.append(requested)
            return b"".join(f"{oid} blob 1\nx\n".encode() for oid in requested)
        root = Path("/bounded-facts-fixture")
        gate.committed_records(root, "full", git_query=query)
        gate.committed_records(root, "old", git_query=query)
        gate.committed_records(root, "new", git_query=query)
        gate.committed_records(root, "old", git_query=query)
        gate.committed_records(root, "second", git_query=query)
        self.assertEqual([len(batch) for batch in batches], [capacity, 1, 1])
        self.assertEqual(batches[-1], (oids[1],))

        def fresh_query(root: Path, args: Sequence[str], input_bytes: bytes | None, text: bool) -> bytes:
            return query(root, args, input_bytes, text)

        oversized = gate.committed_records(root, "over", git_query=fresh_query)
        self.assertEqual(len(oversized), capacity + 1)
        self.assertEqual(list(oversized), [f"file-{index}" for index in range(capacity + 1)])
        self.assertTrue(all(value == (hashlib.sha256(b"x").hexdigest(), 1)
                            for value in oversized.values()))
        self.assertEqual(len(batches[-1]), capacity + 1)

    def test_file_sha256_matches_empty_and_multiple_chunks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "payload"
            for content in (b"", b"content" * 200000):
                path.write_bytes(content)
                self.assertEqual(gate.sha256(path), hashlib.sha256(content).hexdigest())
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                gate.sha256(path)

    def test_parsed_batches_are_lru_scoped_and_return_fresh_dicts(self) -> None:
        calls: list[tuple[str, str]] = []
        trees: dict[str, bytes] = {}
        for index, name in enumerate("abcde"):
            oid = str(index + 1) * 40
            trees[name] = f"100644 blob {oid}\tfile\0".encode()

        def query(root: Path, args: Sequence[str], payload: bytes | None, text: bool) -> bytes:
            self.assertFalse(text)
            calls.append((str(root), args[0]))
            if args[0] == "ls-tree":
                return trees[args[-1]]
            if payload is None:
                raise AssertionError("missing batch")
            oid = payload.decode().strip()
            return f"{oid} blob 1\nx\n".encode()

        root = Path("/first")
        first = gate.committed_records(root, "a", git_query=query)
        first["file"] = ("modified", 0)
        for ref in ("b", "a", "c", "d", "a", "e", "b"):
            actual = gate.committed_records(root, ref, git_query=query)
            self.assertEqual(actual["file"], (hashlib.sha256(b"x").hexdigest(), 1))
        self.assertEqual(sum(kind == "cat-file" for _, kind in calls), 5)
        self.assertEqual(sum(kind == "ls-tree" for _, kind in calls), 8)
        gate.committed_records(Path("/second"), "a", git_query=query)
        self.assertEqual(sum(kind == "cat-file" for _, kind in calls), 6)
        def other(root: Path, args: Sequence[str], payload: bytes | None, text: bool) -> bytes:
            return query(root, args, payload, text)
        gate.committed_records(root, "a", git_query=other)
        self.assertEqual(sum(kind == "cat-file" for _, kind in calls), 7)
        trees["a"] = trees["a"].replace(b"\tfile\0", b"\trenamed\0")
        self.assertIn("renamed", gate.committed_records(root, "a", git_query=query))
        trees["a"] = trees["a"].replace(b"100644", b"100755")
        self.assertIn("renamed", gate.committed_records(root, "a", git_query=query))
        trees["a"] = trees["a"].replace(b"100755", b"120000")
        with self.assertRaisesRegex(ValueError, "unsupported committed source type"):
            gate.committed_records(root, "a", git_query=query)
