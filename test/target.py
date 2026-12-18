#!/usr/bin/env python3
""" tests for Builder.target() """
from build_system_parser.common import Builder, Target


class Stub(Builder):
    """ a builder with fixed targets """
    def __init__(self, *names):
        super().__init__()
        self._targets = [Target(n, "", []) for n in names]


def test_single_match_is_returned_directly():
    t = Stub("app", "app_test").target("app")
    assert isinstance(t, Target)
    assert t.name() == "app"


def test_all_matches_are_returned():
    ts = Stub("hexyl", "hexyl", "simple").target("hexyl")  # cargo lib + bin
    assert [t.name() for t in ts] == ["hexyl", "hexyl"]


def test_substring_fallback():
    assert Stub("build_ninja/simple").target("simple").name() == "build_ninja/simple"
    assert len(Stub("a_x", "b_x").target("x")) == 2


def test_no_match():
    assert Stub("app").target("nope") == []
