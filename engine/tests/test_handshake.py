"""Spawn the real engine process the way the desktop shell does."""

import json
import os
import subprocess
import sys

import httpx

from engine.main import READY_PREFIX


def test_engine_prints_ready_line_and_exits_when_stdin_closes(tmp_path: object) -> None:
    env = {**os.environ, "DQ_ENGINE_TOKEN": "handshake-token", "DQ_ENGINE_DATA_DIR": str(tmp_path)}
    proc = subprocess.Popen(
        [sys.executable, "-m", "engine", "--watch-stdin"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        text=True,
    )
    try:
        assert proc.stdout is not None
        line = proc.stdout.readline().strip()
        assert line.startswith(READY_PREFIX), line
        port = json.loads(line.removeprefix(READY_PREFIX))["port"]

        info = httpx.get(
            f"http://127.0.0.1:{port}/api/system/info",
            headers={"Authorization": "Bearer handshake-token"},
            timeout=30,
        )
        assert info.status_code == 200

        assert proc.stdin is not None
        proc.stdin.close()  # simulate the desktop shell going away
        assert proc.wait(timeout=10) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
