from __future__ import annotations

import sys
import unittest
from unittest.mock import patch

import managed_process_lifetime as lifetime
import managed_process_origin as origin


class ManagedProcessOriginTest(unittest.TestCase):
    def test_only_proven_unrelated_orphans_are_excluded(self) -> None:
        identities = {10: (101, 50), 11: (102, 100), 12: (103, 102), 13: None}
        with patch.object(sys, "platform", "darwin"), patch.object(
            origin, "darwin_identity", side_effect=identities.get
        ):
            candidates = set(identities)
            self.assertEqual(origin.detached_roots(None, candidates), candidates)
            self.assertEqual(origin.detached_roots((100, 42), candidates), {11, 12, 13})

    def test_successors_follow_identity_across_reparenting_and_pid_reuse(self) -> None:
        known = {100}
        identities = {10: (121, 105), 23: (105, 100), 13: (131, 111)}
        with patch.object(origin, "darwin_identity", side_effect=identities.get), patch.object(
            origin, "_inherited_target", return_value=False
        ) as inherited:
            self.assertEqual(origin.darwin_successors(known, set(identities), "/target"), {10, 23})
            inherited.assert_called_once_with(13, "/target")
            identities.update({10: (146, 131), 14: (150, 121)})
            self.assertEqual(origin.darwin_successors(known, {10, 14}, "/target"), {14})
            self.assertEqual(known, {100, 105, 121, 150})
            with self.assertRaises(ValueError):
                origin.darwin_successors(known, {99}, "/target")

    def test_exit_during_identity_lookup_allows_later_recovery(self) -> None:
        disappearing = {10: (1, 10, "short")}
        successor = {20: (1, 20, "child")}
        info: dict[str, object] = {"cargo_descendants": "unverified", "output": "/target"}
        with (
            patch.object(sys, "platform", "darwin"),
            patch.object(lifetime, "_process_table", side_effect=[disappearing, disappearing, successor, {}]),
            patch.object(origin, "darwin_identity", side_effect={20: (110, 100)}.get),
            patch.object(lifetime, "darwin_identity", side_effect={20: (110, 100)}.get),
        ):
            lifetime._store_survivors(info, {}, (100, 42))
            self.assertTrue(lifetime._scratch_processes_active(info))
            self.assertTrue(lifetime._scratch_processes_active(info))
            self.assertFalse(lifetime._scratch_processes_active(info))
