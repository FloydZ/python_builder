#!/usr/bin/env python3
"""main class"""

import os
from pathlib import Path

from .autotools import Autotools
from .bazel import Bazel
from .cargo import Cargo
from .cmake import CMake
from .common import Builder
from .compile_commands import CompileCommands
from .make import Make
from .meson import Meson
from .ninja import Ninja

# build file -> builder, checked in this order within a directory
KNOWN = {
    "build.ninja": Ninja,
    "compile_commands.json": CompileCommands,
    "Cargo.toml": Cargo,
    "CMakeLists.txt": CMake,
    "meson.build": Meson,
    # before Make: a Makefile next to `configure` usually needs it to run first
    "configure": Autotools,
    "configure.ac": Autotools,
    "configure.in": Autotools,
    "GNUmakefile": Make,
    "makefile": Make,
    "Makefile": Make,
    "MODULE.bazel": lambda p: Bazel(p.parent),
    "WORKSPACE": lambda p: Bazel(p.parent),
}

# not searched by `find_build_files`: build outputs, vendored code and
# documentation (e.g. sphinx Makefiles)
SKIP_DIRS = {"build", "target", "node_modules", "third_party", "vendor", "external",
             "doc", "docs"}


def find_build_files(path: str | Path, max_depth: int = 2) -> list[Path]:
    """
    finds the build files in `path` and its subdirectories, without running
    anything. Hidden directories, `bazel-*` and `SKIP_DIRS` are not searched.
    :param path: directory to search
    :param max_depth: how many directory levels below `path` are searched
    :return the build file of each directory which has one (the first match
        in `KNOWN`), the shallowest first
    """
    found = []
    level = [Path(os.path.abspath(path))]
    for depth in range(max_depth + 1):
        below = []
        for d in sorted(level):
            # compare with the real names: on case-insensitive file systems
            # (macOS) `(d / "makefile").is_file()` is also true for `Makefile`
            names = {e.name for e in d.iterdir()}
            for name in KNOWN:
                if name in names and (d / name).is_file():
                    found.append(d / name)
                    break
            if depth < max_depth:
                below += [c for c in d.iterdir()
                          if c.is_dir() and not c.is_symlink() and c.name not in SKIP_DIRS
                          and not c.name.startswith((".", "bazel-"))]
        level = below
    return found


def find_build_system(f: str | Path, max_depth: int = 0) -> Builder | None:
    """
    Simply finds a build system in the given path or file
    :param f: can be a path
    :param max_depth: if `f` is a directory without a build file, also search
        this many levels of subdirectories and use the shallowest build file
        (see `find_build_files`)
    """
    f = Path(os.path.abspath(f))
    if f.is_file():
        builder = KNOWN.get(f.name)
        return builder(f) if builder else None

    if f.is_dir():
        files = find_build_files(f, max_depth)
        if files:
            return KNOWN[files[0].name](files[0])

    return None
