#!/usr/bin/env python3
""" tests for compile.py """
import os

from build_system_parser import Compile

from .flags import SOURCE


def test_compile(tmp_path):
    (tmp_path / "m.c").write_text(SOURCE)
    c = Compile(tmp_path / "m.c", build_path=tmp_path / "out")
    assert c.available()
    assert c.__version__()
    t = c.target("m.c")
    assert t.kind == "executable"
    assert not c.build(t)                         # needs -DMARK
    assert c.build(t, add_flags="-DMARK")
    assert c.run(t) == []                         # runs tmp_path/out/m
    assert not c.build(t, flags="-DMARK -Wall -Werror")


def test_compile_rebuild(tmp_path):
    (tmp_path / "m.c").write_text("int main(void) { return 0; }\n")
    c = Compile(tmp_path / "m.c", build_path=tmp_path)
    t = c.target("m.c")
    assert c.build(t)
    first = os.stat(tmp_path / "m").st_mtime_ns
    assert c.build(t, rebuild=False)
    assert os.stat(tmp_path / "m").st_mtime_ns == first
    assert c.build(t)
    assert os.stat(tmp_path / "m").st_mtime_ns > first


def test_compile_missing_source(tmp_path):
    assert Compile(tmp_path / "nope.c")._error
