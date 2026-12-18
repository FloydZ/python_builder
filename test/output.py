#!/usr/bin/env python3
""" tests for the handling of command output """
from build_system_parser.common import run_cmd


def test_output_is_kept_as_is():
    """ indentation and `b'` used to be stripped """
    _, out = run_cmd(["printf", "  verb'\\n\\tx\\\\n'\\n"])
    assert out == ["  verb'\n", "\tx\\n'\n"]


def test_invalid_utf8_does_not_raise():
    _, out = run_cmd(["printf", "\\377\\n"])
    assert out == ["�\n"]


def test_stderr_separate():
    cmd = "echo out; echo err >&2; exit {}"
    assert run_cmd(["sh", "-c", cmd.format(0)], merge_stderr=False) == (0, ["out\n"])
    # on failure stderr is appended for diagnostics
    assert run_cmd(["sh", "-c", cmd.format(1)], merge_stderr=False) == (1, ["out\n", "err\n"])
    assert sorted(run_cmd(["sh", "-c", cmd.format(0)])[1]) == ["err\n", "out\n"]
