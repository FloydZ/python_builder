#!/usr/bin/env python3
""" tests for Target.kind """
import shutil
from pathlib import Path

from build_system_parser import Bazel, CMake, CompileCommands, Make, Meson

TEST_DIR = Path(__file__).parent.absolute()


def test_kinds(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_TMPDIR", str(tmp_path / "bazel-root"))  # see bazel8.py
    assert CMake(TEST_DIR / "cmake", build_path=tmp_path / "c").target("simple").kind \
        == "executable"
    meson = Meson(TEST_DIR / "meson", build_path=tmp_path / "m")
    assert meson.target("helper").kind == "static library"
    assert CompileCommands(TEST_DIR / "compile_commands.json").target("simple").kind == "object"
    shutil.copytree(TEST_DIR / "bazel" / "stage1", tmp_path / "ws",
                    ignore=shutil.ignore_patterns("bazel-*"))
    assert Bazel(tmp_path / "ws").target("hello-world").kind == "cc_binary"
    assert Make(TEST_DIR / "make").target("simple").kind is None  # unknown
