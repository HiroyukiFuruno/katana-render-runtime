"""Linuxで直接の子の終了値と、出力の最終利用者の終了を別に伝える。"""
from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import threading

from managed_process_origin import adopt_scratch_orphans


def _drain(options: int) -> bool:
    # subreaper には、元の親が終了した世代の子が順に引き渡される。
    try:
        while os.waitpid(-1, options)[0] != 0:
            pass
    except ChildProcessError:
        return True
    return False


def _watch(channel: socket.socket, lease: int, command: list[str]) -> None:
    with adopt_scratch_orphans(True):
        child = subprocess.Popen(command, start_new_session=True, pass_fds=(lease,))
        try:
            channel.sendall(str(child.pid).encode("ascii"))
            status = child.wait()
            complete = _drain(os.WNOHANG)
            channel.sendall(f"{status} {int(complete)}".encode("ascii"))
        except BrokenPipeError:
            # 起動側が消えても出力の使用が終わるまでリースを解放しない。
            child.wait()
        finally:
            channel.close()
            for fd in (0, 1, 2):
                try:
                    os.close(fd)
                except OSError:
                    pass
            _drain(0)
            # 最後の利用者を回収したら、監視役自身の終了処理を待たずに解放する。
            os.close(lease)


class GuardedCargo:
    """シグナルの送信先は検証コマンドのグループに限定する。"""

    def __init__(self, command: list[str], root: Path, env: dict[str, str], lease: int):
        self._status: int | None = None
        self._channel, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with peer:
            argv = [sys.executable, "-B", str(Path(__file__).resolve()), str(peer.fileno()), str(lease)]
            self._watcher = subprocess.Popen(
                [*argv, *command], cwd=root, env=env, start_new_session=True, pass_fds=(peer.fileno(), lease),
            )
        raw = self._channel.recv(32)
        if not raw.isdigit():
            self._channel.close()
            self._watcher.wait()
            raise OSError("Cargo supervisor failed to start the command")
        self.pid = int(raw)
        self.watcher_pid = self._watcher.pid

    def poll(self) -> int | None:
        try:
            return self.wait(timeout=0)
        except subprocess.TimeoutExpired:
            return None

    def wait(self, timeout: float | None = None) -> int:
        if self._status is not None:
            return self._status
        self._channel.settimeout(timeout)
        try:
            raw = self._channel.recv(64)
        except (BlockingIOError, TimeoutError) as error:
            raise subprocess.TimeoutExpired("Cargo", timeout or 0) from error
        self._channel.close()
        if not raw:
            self._watcher.wait()
            raise ValueError("unverified Cargo supervisor exit")
        status, complete = map(int, raw.split())
        if complete:
            self._watcher.wait()
        else:
            # 長時間生存する呼び出し元でも、終了した監視役のゾンビを残さない。
            threading.Thread(target=self._watcher.wait, daemon=True).start()
        self._status = status
        return status

    def terminate(self) -> None:
        import signal

        os.killpg(self.pid, signal.SIGTERM)


if __name__ == "__main__":
    _watch(socket.socket(fileno=int(sys.argv[1])), int(sys.argv[2]), sys.argv[3:])
