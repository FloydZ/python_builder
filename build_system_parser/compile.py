#!/usr/bin/env python3
""" wrapper around `cc` or actually any compile command """
import logging
import os.path
import re
import shlex
import tempfile
from pathlib import Path

from .common import Builder, Target


class Compile(Builder):
    """
    Compiles a single source file into an executable with `cc` (or any
    compiler with the same command line).
    """
    CMD = "cc"

    def __init__(self, source_file: str | Path,
                 build_path: str | Path = "",
                 compile_cmd: str = "cc",
                 nr_threads: int = 1):
        """
        :param source_file: can be one of the following:
            - relative or absolute path to a `sourcefile` to compile
            the `path` can be a `str` or `Path`
        :param build_path:
            directory where the binary (named like the source file without
            its suffix) is generated. If not passed a fresh temp directory
            is used.
        :param compile_cmd: path to the `cc` executable
        :param nr_threads: number of threads to use to build the project
            0 = all available
        """
        super().__init__()
        self.compile = compile_cmd or Compile.CMD
        self.threads(nr_threads)

        # that's the full path to the source_file
        self.__source_file = Path(os.path.abspath(source_file))
        if not self.__source_file.is_file():
            self._error = True
            logging.error("%s not available", self.__source_file)
            return

        if build_path:
            self.__build_path = Path(build_path)
            self.__build_path.mkdir(parents=True, exist_ok=True)
        else:
            self.__build_path = Path(tempfile.mkdtemp(prefix="compile-build-"))
        output = self.__build_path / self.__source_file.stem
        self._targets.append(Target(self.__source_file.name, output,
                                    [self.compile, str(self.__source_file), "-o", str(output)],
                                    build_function=self.build, run_function=self.run,
                                    kind="executable"))

    def available(self) -> bool:
        """
        return a boolean value depending on the compiler is available on the
        machine or not.
        """
        return self._run([self.compile, "--version"])[0] == 0

    def build(self, target: Target, add_flags: str = "", flags: str = "",
              rebuild: bool = True):
        """
        compiles the source file. A single file has no compiler flags of its
        own, so `flags` and `add_flags` both end up on the command line.

        :param target: to build
        :param add_flags: additional compiler flags, e.g. "-O3 -march=native"
        :param flags: compiler flags, take precedence over `add_flags`
        :param rebuild: if False, nothing is done if the binary is newer than
            the source file
        """
        assert isinstance(target, Target)
        if self._error:
            return False

        output = Path(target.build_path())
        up_to_date = (output.is_file() and
                      output.stat().st_mtime_ns >= self.__source_file.stat().st_mtime_ns)
        if not rebuild and up_to_date:
            target.is_build()
            return True

        cmd = target.build_commands() + shlex.split(flags or add_flags)
        logging.debug(cmd)
        rc, data = self._run(cmd)
        if rc != 0:
            logging.error("could not compile %s: %s", cmd, data)
            return False
        target.is_build()
        return True

    def __version__(self) -> str | None:
        """
            returns the version of the installed/given compiler
        """
        rc, data = self._run([self.compile, "--version"])
        if rc != 0 or not data:
            logging.error("%s not available: %s", self.compile, data)
            return None
        ver = re.findall(r"\d+\.\d+(?:\.\d+)?", data[0])
        return ver[0] if ver else None

    def __str__(self):
        return "compile runner"
