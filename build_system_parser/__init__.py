#!/usr/bin/env python3
""" main module of `build_system_parser` """

import sys
import argparse

from .bazel import Bazel
from .cargo import Cargo
from .cmake import CMake
from .compile_commands import CompileCommands
from .compile import Compile
from .make import Make
from .ninja import Ninja
from .builder import find_build_system

__all__ = ["Bazel", "Cargo", "CMake", "Compile", "CompileCommands", "Make", "Ninja",
           "find_build_system", "main"]

builders = [
    'bazel', 'make', 'cmake', 'ninja', 'cargo', 'compile_commands', 'compile'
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
    args = parser.parse_args()

    builder_map = {
        'bazel': Bazel,
        'make': Make,
        'cmake': CMake,
        'ninja': Ninja,
        'cargo': Cargo,
        'compile': Compile,
        'compile_commands': CompileCommands
    }

    builder_class = builder_map.get(args.builder)
    if not builder_class:
        print(f"Unsupported builder: {args.builder}")
        sys.exit(1)

    try:
        builder = builder_class(args.path)
        target = builder.target(args.target)
        if not target:
            names = [t.name() for t in builder.targets()]
            print(f"Target '{args.target}' not found in available targets: {names}")
            sys.exit(1)
        if isinstance(target, list):
            names = [t.name() for t in target]
            print(f"Target '{args.target}' is ambiguous, it matches: {names}")
            sys.exit(1)
        if not builder.build(target):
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
