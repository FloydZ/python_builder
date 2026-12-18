#!/usr/bin/env python3
""" main module of `build_system_parser` """

import argparse
import sys

from .autotools import Autotools
from .bazel import Bazel
from .builder import find_build_files, find_build_system
from .cargo import Cargo
from .cmake import CMake
from .common import Builder
from .compile import Compile
from .compile_commands import CompileCommands
from .make import Make
from .meson import Meson
from .ninja import Ninja

__all__ = ["Autotools", "Bazel", "Cargo", "CMake", "Compile", "CompileCommands", "Make",
           "Meson", "Ninja", "find_build_files", "find_build_system", "main"]

builders = [
    'bazel', 'make', 'cmake', 'ninja', 'cargo', 'compile_commands', 'compile',
    'meson', 'autotools'
]

def main():
    """
    Command-line interface for the build system parser.
    Parses arguments, validates the target, and executes the build process.
    """
    parser = argparse.ArgumentParser(description="Universal Build CLI using build_system_parser")

    parser.add_argument('--builder', '-b', required=True, choices=builders,
                        help="Specify the build system to use.")
    parser.add_argument('--target', '-t', required=True,
                        help="Specify the target to build.")
    parser.add_argument('--path', '-p', required=True,
                        help="Path to the build file (e.g., Makefile, CMakeLists.txt).")
    # NOTE: values starting with '-' need the `=` form: --add-flags=-O3
    parser.add_argument('--add-flags', default="",
                        help="Compiler flags appended to the project's flags, "
                             "e.g. --add-flags='-O3 -march=native'.")
    parser.add_argument('--flags', default="",
                        help="Compiler flags replacing the project's flags, e.g. --flags=-O2.")
    parser.add_argument('--no-rebuild', action='store_true',
                        help="Do not rebuild the target if it is up to date.")
    parser.add_argument('--jobs', '-j', type=int, default=1,
                        help="Number of parallel jobs, 0 = all cores (default: 1).")
    parser.add_argument('--timeout', type=float, default=None,
                        help="Kill any command (configure, build, ...) after this many seconds.")
    args = parser.parse_args()

    builder_map = {
        'bazel': Bazel,
        'make': Make,
        'cmake': CMake,
        'ninja': Ninja,
        'cargo': Cargo,
        'compile': Compile,
        'compile_commands': CompileCommands,
        'meson': Meson,
        'autotools': Autotools,
    }

    builder_class = builder_map.get(args.builder)
    if not builder_class:
        print(f"Unsupported builder: {args.builder}")
        sys.exit(1)

    try:
        # also limits the commands the constructor runs (configure, ...)
        Builder.TIMEOUT = args.timeout
        builder = builder_class(args.path).threads(args.jobs)
        target = builder.target(args.target)
        if not target:
            names = [t.name() for t in builder.targets()]
            print(f"Target '{args.target}' not found in available targets: {names}")
            sys.exit(1)
        if isinstance(target, list):
            names = [t.name() for t in target]
            print(f"Target '{args.target}' is ambiguous, it matches: {names}")
            sys.exit(1)
        if not builder.build(target, add_flags=args.add_flags, flags=args.flags,
                             rebuild=not args.no_rebuild):
            print(f"Failed to build target '{args.target}' using {args.builder}.")
            sys.exit(1)
        print(f"Successfully built target '{args.target}' using {args.builder}.")
    except FileNotFoundError as e:
        print(f"Build file not found: {e}")
        sys.exit(1)
    except PermissionError as e:
        print(f"Permission error: {e}")
        sys.exit(1)
    except ImportError as e:
        print(f"Import error: {e}")
        sys.exit(1)
    except ValueError as e:
        print(f"Value error: {e}")
        sys.exit(1)
    except RuntimeError as e:
        print(f"Runtime error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
