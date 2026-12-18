#!/usr/bin/env python3
""" regression tests for bugs found by running against real-world projects """
import json
import os
import sys
from pathlib import Path

import pytest

from build_system_parser import CompileCommands, Make, Ninja, find_build_system, main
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
