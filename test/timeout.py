#!/usr/bin/env python3
""" tests for the timeouts of commands and builders """
import subprocess
import time

from build_system_parser import Make
from build_system_parser.common import TIMEOUT_RC, Builder, run_cmd


def running(marker: str) -> bool:
    """ whether a `sleep <marker>` process is still running """
    return subprocess.run(["pgrep", "-f", f"^sleep {marker}$"], capture_output=True).returncode == 0


def test_run_cmd_timeout():
    t = time.monotonic()
    rc, _ = run_cmd(["sh", "-c", "sleep 61.1"], timeout=1)
    assert rc == TIMEOUT_RC
    assert time.monotonic() - t < 10
    assert not running("61.1")


def test_build_timeout_kills_the_compilers(tmp_path):
    """ make itself and everything it started must be killed """
    (tmp_path / "Makefile").write_text("slow:\n\tsleep 61.2\n")
    m = Make(tmp_path).timeout(1)
    t = time.monotonic()
    assert not m.build(m.target("slow"))
    assert time.monotonic() - t < 10
    assert not running("61.2")


def test_constructor_timeout(tmp_path, monkeypatch):
    """ Builder.TIMEOUT also limits the commands run by the constructor """
    (tmp_path / "Makefile").write_text("X := $(shell sleep 61.3)\nall:\n\ttrue\n")
    monkeypatch.setattr(Builder, "TIMEOUT", 1)
    t = time.monotonic()
    Make(tmp_path)
    assert time.monotonic() - t < 10
    assert not running("61.3")
