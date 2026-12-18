#!/usr/bin/env python3
""" tests with Bazel 8 (`bazel8` on the PATH, see shell.nix and the CI) """
import shutil
from pathlib import Path

import pytest

from build_system_parser import Bazel

from .flags import SOURCE, check_flags
from .rebuild import check_rebuild

TEST_DIR = Path(__file__).parent.absolute()
BAZEL8 = shutil.which("bazel8")
pytestmark = pytest.mark.skipif(BAZEL8 is None, reason="bazel8 not installed")


@pytest.fixture(autouse=True)
def bazel_output_root(tmp_path, monkeypatch):
    """ with TEST_TMPDIR set, bazel keeps its output root in there and the
    server exits after 15s idle, instead of running on for hours """
    monkeypatch.setenv("TEST_TMPDIR", str(tmp_path / "bazel-root"))


def workspace(tmp_path):
    shutil.copytree(TEST_DIR / "bazel8", tmp_path / "ws",
                    ignore=shutil.ignore_patterns("bazel-*", "MODULE.bazel.lock"))
    return Bazel(tmp_path / "ws", bazel_binary=BAZEL8)


def test_bazel8_targets(tmp_path):
    b = workspace(tmp_path)
    assert b.available()
    assert b.__version__().startswith("8.")
    assert {t.build_commands()[0] for t in b.targets()} == {"//:hello", "//lib:greet"}


def test_bazel8_build_run(tmp_path):
    b = workspace(tmp_path)
    t = b.target("hello")
    assert b.build(t)
    assert b.run(t)[-1] == "hello bazel 8\n"


def test_bazel8_rebuild(tmp_path):
    b = workspace(tmp_path)
    check_rebuild(b, b.target("hello"), tmp_path / "ws" / "bazel-bin" / "hello")


def test_bazel8_flags(tmp_path):
    ws = tmp_path / "ws"  # not tmp_path itself, it contains TEST_TMPDIR
    ws.mkdir()
    (ws / "MODULE.bazel").write_text('bazel_dep(name = "rules_cc", version = "0.1.1")\n')
    (ws / "BUILD.bazel").write_text('load("@rules_cc//cc:cc_binary.bzl", "cc_binary")\n'
                                    'cc_binary(name = "m", srcs = ["m.c"])\n')
    (ws / "m.c").write_text(SOURCE)
    b = Bazel(ws, bazel_binary=BAZEL8)
    check_flags(b, b.target("m"))
