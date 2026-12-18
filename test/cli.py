#!/usr/bin/env python3
""" tests for the cli options """
import os
import sys
import time

import pytest

from build_system_parser import main
from build_system_parser.common import Builder

from .flags import SOURCE


def cli(monkeypatch, *args):
    """ runs the cli, returns its exit code """
    monkeypatch.setattr(sys, "argv", ["build_system_parser", *map(str, args)])
    monkeypatch.setattr(Builder, "TIMEOUT", None)  # main() sets it
    try:
        main()
    except SystemExit as e:
        return e.code
    return 0


@pytest.fixture
def project(tmp_path):
    (tmp_path / "m.c").write_text(SOURCE)
    (tmp_path / "Makefile").write_text("m: m.c\n\t$(CC) $(CFLAGS) -o m m.c\n"
                                       "slow:\n\tsleep 61.4\n")
    return tmp_path


def test_cli_flags(monkeypatch, project):
    base = ["-b", "make", "-t", "m", "-p", project]
    assert cli(monkeypatch, *base) == 1  # needs -DMARK
    assert cli(monkeypatch, *base, "--add-flags=-DMARK") == 0
    assert cli(monkeypatch, *base, "--flags=-DMARK -Werror -Wall") == 1


def test_cli_no_rebuild(monkeypatch, project):
    base = ["-b", "make", "-t", "m", "-p", project, "--add-flags=-DMARK", "-j", "0"]
    assert cli(monkeypatch, *base) == 0
    first = os.stat(project / "m").st_mtime_ns
    assert cli(monkeypatch, *base, "--no-rebuild") == 0
    assert os.stat(project / "m").st_mtime_ns == first
    assert cli(monkeypatch, *base) == 0
    assert os.stat(project / "m").st_mtime_ns > first


def test_cli_timeout(monkeypatch, project):
    t = time.monotonic()
    assert cli(monkeypatch, "-b", "make", "-t", "slow", "-p", project, "--timeout", "1") == 1
    assert time.monotonic() - t < 10
