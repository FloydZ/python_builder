#!/usr/bin/env python3
""" tests for the `rebuild` argument of all builders """
import os
import shutil
from pathlib import Path

from build_system_parser import Bazel, Cargo, CMake, Make, Ninja

TEST_DIR = Path(__file__).parent.absolute()


def copy_fixture(name, dst):
    """ copies a fixture without build outputs or bazel symlinks """
    shutil.copytree(TEST_DIR / name, dst, symlinks=True,
                    ignore=shutil.ignore_patterns("bazel-*", "build", "build_ninja", "target",
                                                  "simple", "load", ".ninja_*"))
    return dst


def check_rebuild(builder, target, artifact):
    """ rebuild=False must keep an up-to-date output, rebuild=True must not """
    assert builder.build(target, rebuild=True)
    first = os.stat(artifact).st_mtime_ns
    assert builder.build(target, rebuild=False)
    assert os.stat(artifact).st_mtime_ns == first
    assert builder.build(target, rebuild=True)
    assert os.stat(artifact).st_mtime_ns > first


def test_make(tmp_path):
    d = copy_fixture("make", tmp_path / "make")
    m = Make(d)
    check_rebuild(m, m.target("simple"), d / "simple")


def test_cmake(tmp_path):
    c = CMake(copy_fixture("cmake", tmp_path / "cmake"), build_path=tmp_path / "build")
    t = c.target("simple")
    check_rebuild(c, t, t.build_path())


def test_ninja(tmp_path):
    d = copy_fixture("ninja", tmp_path / "ninja")
    n = Ninja(d)
    check_rebuild(n, n.target("simple"), d / "build_ninja" / "simple")


def test_cargo(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "Cargo.toml").write_text('[package]\nname = "app"\nversion = "0.1.0"\n'
                                         'edition = "2021"\n')
    (tmp_path / "src" / "main.rs").write_text("fn main() {}\n")
    c = Cargo(tmp_path)
    t = c.target("app")
    check_rebuild(c, t, t.build_path())


def test_bazel(tmp_path):
    d = copy_fixture("bazel/stage1", tmp_path / "ws")
    b = Bazel(d)
    check_rebuild(b, b.target("hello-world"), d / "bazel-bin" / "main" / "hello-world")
