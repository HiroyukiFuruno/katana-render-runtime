"""Mac と Linux の両方で、実行する dot の選択と起動スクリプトを確定する。"""
from __future__ import annotations

import shlex
from pathlib import Path

from macos_bottle_paths import installation_path
from macos_tool_model import HostToolProof, ProvenanceError, _canonical, _sha


def launch_script(base: Path, proof: HostToolProof) -> bytes:
    binary = installation_path(base, proof.dot_path)
    config = binary.parent.parent / "lib/graphviz"
    if not base.is_absolute() or base.name != "trusted-graphviz" or ".." in base.parts:
        raise ProvenanceError("Graphviz command is outside the isolated installation")
    # 証跡は公式ファイル全体の識別子に結び、Mac固有の配置後の実体は実行の前後で別に照合する。
    inventory = _sha(_canonical(proof.graphviz_files))
    return (
        "#!/bin/sh\n"
        f"# official-inventory-sha256 {inventory}\n"
        f"export GVBINDIR={shlex.quote(str(config))}\n"
        f'exec {shlex.quote(str(binary))} "$@"\n'
    ).encode()


def expected_command(proof: HostToolProof, just: Path) -> tuple[str, str]:
    if proof.relocatable:
        base = just.parent.parent / "trusted-graphviz"
        return str(base / "dot"), _sha(launch_script(base, proof))
    return proof.dot_path, proof.graphviz_files[proof.dot_path].value
