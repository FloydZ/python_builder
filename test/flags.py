#!/usr/bin/env python3
""" tests that Ninja, compile_commands and Bazel obey `add_flags` and `flags`

The projects compile with `-Wall`, contain an unused variable and require
`-DMARK`: appending `-Werror` must break the build, replacing the flags by
`-Werror` must not.
"""
import json
import subprocess

from build_system_parser import Bazel, CompileCommands, Ninja

SOURCE = "#ifndef MARK\n#error MARK\n#endif\nint main(void) { int unused; return 0; }\n"


def check_flags(builder, target):
    assert not builder.build(target)
    assert builder.build(target, add_flags="-DMARK")
    assert not builder.build(target, add_flags="-DMARK -Werror")
    assert builder.build(target, flags="-DMARK -Werror")


def test_ninja(tmp_path):
    (tmp_path / "m.c").write_text(SOURCE)
    (tmp_path / "build.ninja").write_text(
        "cflags = -Wall\n"
        "rule cc\n  command = cc $cflags -c $in -o $out\n"
        "rule link\n  command = cc $in -o $out\n"
        "build m.o: cc m.c\nbuild m: link m.o\n")
    n = Ninja(tmp_path)
    check_flags(n, n.target("m"))
    assert not list(tmp_path.glob(".bsp-*")), "temporary ninja files are removed"


def test_ninja_cmake_generated(tmp_path):
    """ CMake puts the rules into an included file and the flags into $FLAGS """
    (tmp_path / "m.c").write_text(SOURCE)
    (tmp_path / "CMakeLists.txt").write_text(
        "cmake_minimum_required(VERSION 3.14)\nproject(p C)\n"
        "add_executable(m m.c)\ntarget_compile_options(m PRIVATE -Wall)\n")
    subprocess.run(["cmake", "-G", "Ninja", "-S", tmp_path, "-B", tmp_path / "build"],
                   check=True, capture_output=True)
    n = Ninja(tmp_path / "build")
    check_flags(n, n.target("m"))


def test_compile_commands(tmp_path):
    (tmp_path / "m.c").write_text(SOURCE)
    db = [{"directory": str(tmp_path), "file": "m.c", "output": "m.o",
           "arguments": ["cc", "-Wall", "-I", "inc", "-c", "m.c", "-o", "m.o"]}]
    (tmp_path / "compile_commands.json").write_text(json.dumps(db))
    c = CompileCommands(tmp_path / "compile_commands.json")
    check_flags(c, c.target("m.o"))
    assert (tmp_path / "m.o").exists()


def test_bazel(tmp_path, monkeypatch):
    """ the toolchain's default compile flags contain -Wall """
    monkeypatch.setenv("TEST_TMPDIR", str(tmp_path / "bazel-root"))  # see bazel8.py
    ws = tmp_path / "ws"
    ws.mkdir()
    # since Bazel 9 the C++ rules must be loaded from rules_cc
    (ws / "MODULE.bazel").write_text('bazel_dep(name = "rules_cc", version = "0.1.1")\n')
    (ws / "BUILD").write_text('load("@rules_cc//cc:cc_binary.bzl", "cc_binary")\n'
                              'cc_binary(name = "m", srcs = ["m.c"])\n')
    (ws / "m.c").write_text(SOURCE)
    b = Bazel(ws)
    check_flags(b, b.target("m"))
