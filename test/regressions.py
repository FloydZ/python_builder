#!/usr/bin/env python3
""" regression tests for bugs found by running against real-world projects """
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from build_system_parser import Cargo, CMake, CompileCommands, Make, Ninja, find_build_system, main
from build_system_parser.common import Target, inject_env, run_cmd

TEST_DIR = Path(__file__).parent.absolute()


def test_run_cmd_large_output():
    """ output larger than the pipe buffer must not deadlock """
    rc, out = run_cmd([sys.executable, "-c", "print('x' * 200000)"])
    assert rc == 0
    assert len(out[0]) > 65536


def test_inject_env_appends_with_space():
    env = {"CFLAGS": "-O2"}
    inject_env(env, "CFLAGS", add_flags="-g")
    assert env["CFLAGS"] == "-O2 -g"


def test_threads():
    m = Make(TEST_DIR / "make")
    assert m.threads(8)._jobs() == "8"
    assert m.threads(0)._jobs() == str(os.cpu_count())


def test_find_build_system_independent_of_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for path in [TEST_DIR / "make", TEST_DIR / "make" / "Makefile"]:
        b = find_build_system(path)
        assert isinstance(b, Make)
        assert b.target("simple")


def test_make_builtin_variables():
    """ Makefiles using builtin variables like $(CC) must parse """
    makefile = TEST_DIR / "make" / "files" / "kyber_ref.makefile"
    assert Make(makefile).targets()


def test_ninja_failed_build_returns_false():
    n = Ninja(TEST_DIR / "ninja")
    assert n.build(Target("does_not_exist", "", [])) is False


def test_compile_commands_command_entry(tmp_path):
    """ the spec allows `command` instead of `arguments` and no `output` """
    (tmp_path / "a.c").write_text("int main(void) { return 0; }\n")
    db = [{"directory": str(tmp_path), "file": "a.c", "command": "cc -c a.c -o a.o"}]
    (tmp_path / "compile_commands.json").write_text(json.dumps(db))
    c = CompileCommands(tmp_path / "compile_commands.json")
    t = c.target("a.c")
    assert t
    assert c.build(t)
    assert (tmp_path / "a.o").exists()


def test_cli(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["bsp", "-b", "ninja", "-t", "simple",
                                      "-p", str(TEST_DIR / "ninja")])
    main()
    assert "Successfully built" in capsys.readouterr().out

    monkeypatch.setattr(sys, "argv", ["bsp", "-b", "ninja", "-t", "nope",
                                      "-p", str(TEST_DIR / "ninja")])
    with pytest.raises(SystemExit):
        main()
    assert "not found" in capsys.readouterr().out


def test_make_lowercase_makefile_in_dir(tmp_path):
    """ GNU make also reads `makefile` and `GNUmakefile` (e.g. lua, libtommath) """
    (tmp_path / "makefile").write_text("hello:\n\techo hi\n")
    assert Make(tmp_path).target("hello")


def test_cargo_package_name_is_ambiguous(tmp_path):
    """ `-p foo` is ambiguous if foo depends on another version of itself (serde_json) """
    manifest = '[package]\nname = "foo"\nversion = "{}"\nedition = "2021"\n'
    (tmp_path / "old" / "src").mkdir(parents=True)
    (tmp_path / "old" / "Cargo.toml").write_text(manifest.format("0.1.0"))
    (tmp_path / "old" / "src" / "lib.rs").write_text("")
    (tmp_path / "src").mkdir()
    (tmp_path / "Cargo.toml").write_text(manifest.format("0.2.0")
                                         + '[dev-dependencies]\nfoo = { path = "old" }\n')
    (tmp_path / "src" / "lib.rs").write_text("")
    c = Cargo(tmp_path)
    assert c.build(c.target("foo"))


def test_cargo_metadata_warnings(tmp_path):
    """ warnings on stderr must not break `cargo metadata` parsing (fuzztest) """
    (tmp_path / "Cargo.toml").write_text('[workspace]\nmembers = ["a"]\n')
    (tmp_path / "a" / "src").mkdir(parents=True)
    (tmp_path / "a" / "Cargo.toml").write_text(
        '[package]\nname = "a"\nversion = "0.1.0"\nedition = "2021"\n'
        '[profile.release]\nopt-level = 3\n')  # ignored in a member: warning
    (tmp_path / "a" / "src" / "lib.rs").write_text("")
    assert Cargo(tmp_path / "a").target("a")


def test_cmake_configure_failure_sets_error(tmp_path):
    """ a failed configure must be visible, not look like `no targets` """
    (tmp_path / "CMakeLists.txt").write_text("cmake_minimum_required(VERSION 3.14)\n"
                                             "project(p C)\nmessage(FATAL_ERROR nope)\n")
    c = CMake(tmp_path, build_path=tmp_path / "build")
    assert c._error


def test_is_makefile_in_dir():
    """ the path was built as `path + "Makefile"`, without a separator """
    from build_system_parser.make import is_makefile_in_dir
    assert isinstance(is_makefile_in_dir(str(TEST_DIR / "make")), Make)


def test_bazel_version_with_notice(tmp_path, monkeypatch):
    """ with TEST_TMPDIR set bazel prints a notice on stderr, which broke the
    `exactly one line` assertion in __version__ """
    from build_system_parser import Bazel
    monkeypatch.setenv("TEST_TMPDIR", str(tmp_path / "bazel-root"))
    (tmp_path / "ws").mkdir()
    (tmp_path / "ws" / "MODULE.bazel").write_text("")
    assert Bazel(tmp_path / "ws").__version__().count(".") == 2


def test_bazel_stale_convenience_symlinks(tmp_path, monkeypatch):
    """ `bazel-*` symlinks into another output root are not skipped by `//...`
    and broke the target discovery """
    from build_system_parser import Bazel
    shutil.copytree(TEST_DIR / "bazel" / "stage1", tmp_path / "ws",
                    ignore=shutil.ignore_patterns("bazel-*"))
    monkeypatch.setenv("TEST_TMPDIR", str(tmp_path / "root1"))
    b = Bazel(tmp_path / "ws")
    assert b.build(b.target("hello-world"))  # creates the bazel-* symlinks
    # another output root (e.g. another bazel version): the symlinks are stale
    monkeypatch.setenv("TEST_TMPDIR", str(tmp_path / "root2"))
    b = Bazel(tmp_path / "ws")
    assert [t.build_commands()[0] for t in b.targets()] == ["//main:hello-world"]
