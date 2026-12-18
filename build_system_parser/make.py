#!/usr/bin/env python3
""" wrapper around `make` """
import logging
import os.path
import re
import tempfile
from os import listdir
from os.path import isfile, join
from pathlib import Path
from subprocess import PIPE, STDOUT, Popen

from .common import Builder, Target, check_if_file_or_path_containing, inject_env

# a rule line in the output of `make -p`, e.g. `all: foo.o bar.o`
_RE_RULE = re.compile(r"^([^\s#%.:=][^\s:=%]*)\s*::?(?!=)")


def _parse_database(lines: list[str]) -> dict[str, list[str]]:
    """
    extracts the explicit targets and their recipes from the output of
    `make -p`, the same technique the bash completion for make uses.
    :return {target name: list of (unexpanded) recipe lines}
    """
    targets: dict[str, list[str]] = {}
    current, not_a_target = None, False
    for line in lines:
        if line.startswith("# Not a target:"):
            not_a_target = True
            continue
        if ": *** " in line:
            # make's own diagnostics, e.g. `make: *** No rule to make target`
            continue
        match = _RE_RULE.match(line)
        if match and not not_a_target:
            current = targets.setdefault(match.group(1), [])
        elif not line.strip():
            current = None
        elif current is not None and not line.startswith("#"):
            # NOTE: inside a rule block every non-comment line is a recipe
            current.append(line.strip())
        not_a_target = False
    return targets


class Make(Builder):
    """
    Abstraction of a Makefile
    """
    CMD = "make"

    def __init__(self, makefile: str | Path,
                 build_path: str | Path = "",
                 make_cmd: str = "make",
                 nr_threads: int = 1):
        """
        :param makefile: can be one of the following:
            - relative or absolute path to a `Makefile`
            - relative of absolute path to a directory containing a `Makefile`
            the `path` can be a `str` or `Path`
        :param build_path:
            path where the binary should be generated. If not passed
            as an argument a random temp path will be chosen
        :param make_cmd: path to the `make` executable
        :param nr_threads: number of threads to use to build the project
            0 = all available
        """
        super().__init__()
        self.make = make_cmd or Make.CMD

        assert(nr_threads >= 0)
        self.threads(nr_threads)

        # same lookup order as GNU make itself
        for name in ("GNUmakefile", "makefile", "Makefile"):
            found = check_if_file_or_path_containing(makefile, name)
            if found:
                break
        makefile = found
        if not makefile:
            self._error = True
            logging.error("Makefile not available")
            return

        # that's the full path to the makefile (including the name of the makefile)
        self.__makefile = Path(os.path.abspath(makefile))

        # only the path of the makefile
        self.__path = self.__makefile.parent

        # build path
        if build_path:
            self.__build_path = build_path if isinstance(build_path, Path) else Path(build_path)
        else:
            t = tempfile.gettempdir()
            self.__build_path = Path(t)

        # let make itself parse the Makefile (includes, variables, conditionals)
        # -q: build nothing, -R/-r: ignore builtin variables/rules
        cmd = [self.make, "-pRrq", "--no-print-directory",
               "-f", self.__makefile, "-C", self.__path, ":"]
        _, data = self._run(cmd, merge_stderr=False)
        self.__commands = _parse_database(data)

        for k, v in self.__commands.items():
            # TODO __path is not always correct, why not?
            tmp = Target(k, join(self.__path, k), v,
                         build_function=self.build,
                         run_function=self.run)
            self._targets.append(tmp)

    def build(self, target: Target,
              add_flags: str = "",
              flags: str = "",
              rebuild: bool = True) -> bool:
        """
        builds the `target` of the Makefile. Additionally, this functions
        allows to either overwrite all compiler flags in the `Makefile`
        if `flags` are set. If `flags` is empty the script will append
        `add_flags` to the compiler flags set in the Makefile. If `flags`
        is not empty it will overwrite it.

        NOTE: this only works if `CFLAGS` or `CXXFLAGS` are part of
        the build command

        :param target: to build
        :param add_flags:
        :param flags
        :param rebuild: rebuild even if up to date (`make -B`)
        """
        assert isinstance(target, Target)
        if self._error:
            return False

        # add CFLAGS/CXXFLAGS to the env
        # NOTE: this only works if `${CFLAGS}/${CXXFLAGS}` is part of the
        #   build command
        env = os.environ.copy()

        # set flags
        inject_env(env, "CFLAGS", add_flags, flags)
        inject_env(env, "CXXFLAGS", add_flags, flags)

        command2 = [self.make, target.name(), "-j", self._jobs()]
        if rebuild:
            command2.append("-B")

        # add the path to the makefile
        command2.append("-f")
        command2.append(str(self.__makefile))

        # and make sure the makefile is executed in the right dir
        command2.append("-C")
        command2.append(self.__path)

        logging.debug(command2)
        rc, data = self._run(command2, cwd=self.__build_path, env=env)
        if rc != 0:
            logging.error("ERROR Build %d: %s", rc, data)
            return False

        target.is_build()
        return True

    def available(self) -> bool:
        """
        return a boolean value depending on `make` is available on the machine or not.
        NOTE: this function will check whether the given command in the constructor
        is available.
        """
        cmd = [self.make, '--version']
        logging.debug(cmd)
        with Popen(cmd, stdout=PIPE, stderr=STDOUT,
                   universal_newlines=True) as p:
            p.wait()
            if p.returncode != 0:
                return False
            return True

    def __version__(self) -> str | None:
        """
            returns the version of the installed/given `cmake`
        """
        cmd = [self.make, "--version"]
        b, data = self._run(cmd)
        if b != 0:
            return None

        assert len(data) > 1
        data = data[0]
        ver = re.findall(r'\d.\d', data)
        assert len(ver) == 1
        return ver[0]

    def __str__(self):
        return "make runner"


def is_makefile_in_dir(path: str) -> None | Make:
    """
    returns true if in the given directory `path` contains a VALID
    Makefile or not.
    :param path : str
    :return a Makefile object if a valid Makefile is found
            Nothing else
    """
    files = [f for f in listdir(path) if isfile(join(path, f))]
    for f in files:
        if f == "Makefile":
            return Make(join(path, f))
    return None
