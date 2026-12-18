#!/usr/bin/env python3
"""main class"""

import os
from pathlib import Path

from .common import Builder
from . import Bazel, Cargo, CMake, CompileCommands, Make, Ninja


def find_build_system(f: str | Path) -> Builder | None:
    """
    Simply finds a build system in the given path or file
    :param f: can be a path
    """

    # checked in this order when `f` is a directory
    known = {
        "build.ninja": Ninja,
        "compile_commands.json": CompileCommands,
        "Cargo.toml": Cargo,
        "CMakeLists.txt": CMake,
        "GNUmakefile": Make,
        "makefile": Make,
        "Makefile": Make,
        "MODULE.bazel": lambda p: Bazel(p.parent),
        "WORKSPACE": lambda p: Bazel(p.parent),
    }

    f = Path(os.path.abspath(f))
    if f.is_file():
        builder = known.get(f.name)
        return builder(f) if builder else None

    if f.is_dir():
        for name, builder in known.items():
            if (f / name).is_file():
                return builder(f / name)

    return None
