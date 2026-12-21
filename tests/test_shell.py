import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("script", [
    "music-guard/music-guard.sh", "keepopen/keepopen.sh", "install.sh", "uninstall.sh",
])
def test_syntax(script):
    subprocess.run(["sh", "-n", script], cwd=ROOT, check=True)


@pytest.mark.skipif(sys.platform != "darwin", reason="仅在 macOS 上演练")
@pytest.mark.parametrize("args", [
    ["./install.sh", "--dry-run"],
    ["./uninstall.sh", "--dry-run", "--yes"],
    ["./install.sh", "rotate-covers", "--dry-run"],
])
def test_dry_run(tmp_path, args):
    agents = tmp_path / "Library" / "LaunchAgents"
    agents.mkdir(parents=True)
    marker = agents / "io.github.agent-infuse.music-guard.plist"
    marker.write_bytes(b"")
    before = sorted(agents.iterdir())
    # 隔离用户目录，并让任何意外调用 launchctl 的行为留下记录。
    stub = tmp_path / "launchctl"
    stub.write_text('#!/bin/sh\ntouch "$HOME/调用记录"\nexit 1\n', encoding="utf-8")
    stub.chmod(0o755)
    env = dict(os.environ, HOME=str(tmp_path), PATH=f"{tmp_path}:{os.environ['PATH']}")
    result = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert sorted(agents.iterdir()) == before
    assert marker.read_bytes() == b""
    assert not (tmp_path / "调用记录").exists()
    assert not (tmp_path / ".local").exists()
    assert not (tmp_path / "Library" / "Logs").exists()
