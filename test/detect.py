#!/usr/bin/env python3
""" tests for find_build_files / find_build_system in subdirectories """
from build_system_parser import Make, find_build_files, find_build_system

MAKEFILE = "all:\n\ttrue\n"


def tree(root):
    """ a project whose build files are only in subdirectories """
    for d in ("src", "ports/unix", "build", ".git", "third_party/dep", "docs"):
        (root / d).mkdir(parents=True)
    (root / "src" / "Makefile").write_text(MAKEFILE)
    (root / "ports" / "unix" / "Makefile").write_text(MAKEFILE)
    (root / "ports" / "unix" / "configure.ac").write_text("")  # higher priority
    (root / "build" / "Makefile").write_text(MAKEFILE)          # build output
    (root / ".git" / "Makefile").write_text(MAKEFILE)           # hidden
    (root / "third_party" / "dep" / "Makefile").write_text(MAKEFILE)  # vendored
    (root / "docs" / "Makefile").write_text(MAKEFILE)           # sphinx
    return root


def test_find_build_files(tmp_path):
    root = tree(tmp_path)
    assert find_build_files(root) == [root / "src" / "Makefile",
                                      root / "ports" / "unix" / "configure.ac"]
    assert find_build_files(root, max_depth=1) == [root / "src" / "Makefile"]
    assert find_build_files(root, max_depth=0) == []


def test_find_build_system_max_depth(tmp_path):
    root = tree(tmp_path)
    assert find_build_system(root) is None  # the default does not search below
    assert isinstance(find_build_system(root, max_depth=2), Make)
