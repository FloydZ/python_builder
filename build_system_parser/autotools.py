#!/usr/bin/env python3
""" wrapper around autotools / `configure` based projects """
import logging
import os
import re
from pathlib import Path

from .common import Builder, Target, inject_env, run_file
from .make import Make


class Autotools(Builder):
    """
    A project which is built by `./configure && make`. If the `configure`
    script does not exist yet, it is generated with `autoreconf -fi`.
    """

    def __init__(self, path: str | Path,
                 build_path: str | Path = "",
                 make_cmd: str = "make",
                 nr_threads: int = 1):
        """
        :param path: the project directory, or its `configure`,
            `configure.ac` or `configure.in`
        :param build_path: directory for an out-of-tree (VPATH) build. If not
            set, the project is configured and built in its source directory,
            which also works for handwritten `configure` scripts.
        :param make_cmd: path to the `make` executable
        :param nr_threads: number of threads to use to build the project
            0 = all available
        """
        super().__init__()
        self.threads(nr_threads)
        self.make_cmd = make_cmd

        path = Path(os.path.abspath(path))
        self.__src = path if path.is_dir() else path.parent
        self.__build_path = Path(build_path) if build_path else self.__src
        self.__build_path.mkdir(parents=True, exist_ok=True)
        # CFLAGS/CXXFLAGS of the current configuration, None: not configured
        self.__configured_with = None
        # CFLAGS/CXXFLAGS chosen by configure itself, e.g. `-g -O2`
        self.__default_flags = {}
        self.__make = None

        configure = self.__src / "configure"
        if not configure.is_file():
            if not any((self.__src / f).is_file() for f in ("configure.ac", "configure.in")):
                self._error = True
                logging.error("neither configure nor configure.ac in %s", self.__src)
                return
            rc, data = self._run(["autoreconf", "-fi"], cwd=self.__src)
            if rc != 0:
                self._error = True
                logging.error("autoreconf failed %d: %s", rc, data)
                return

        if not self.__configure({}):
            return
        self._targets = [Target(t.name(), t.build_path(), t.build_commands(),
                                build_function=self.build, run_function=self.run)
                         for t in self.__make.targets()]

    def __configure(self, flags: dict) -> bool:
        """ (re-)runs configure if `flags` (CFLAGS/CXXFLAGS) changed """
        if flags == self.__configured_with:
            return True
        # in-tree as `./configure`: handwritten scripts (e.g. TinyCC) treat
        # any other path as an out-of-tree build
        configure = "./configure" if self.__build_path == self.__src else self.__src / "configure"
        cmd = [configure] + [f"{k}={v}" for k, v in flags.items()]
        rc, data = self._run(cmd, cwd=self.__build_path)
        if rc != 0:
            self._error = True
            logging.error("configure failed %d: %s", rc, data)
            return False
        if self.__configured_with is None:
            makefile = self.__build_path / "Makefile"
            text = makefile.read_text(errors="replace") if makefile.is_file() else ""
            for var, value in re.findall(r"^(CFLAGS|CXXFLAGS)\s*=[ \t]*(.*)$", text, re.M):
                self.__default_flags.setdefault(var, value.strip())
        self.__configured_with = flags
        self.__make = Make(self.__build_path, make_cmd=self.make_cmd,
                           nr_threads=self._threads)
        if self.__make._error:
            self._error = True
            return False
        return True

    def build(self, target: Target,
              add_flags: str = "",
              flags: str = "",
              rebuild: bool = True) -> bool:
        """
        the flags are passed as CFLAGS/CXXFLAGS to `configure`, which is
        re-run whenever they change.
        :param target: to build
        :param add_flags: appended to the CFLAGS/CXXFLAGS chosen by configure
        :param flags: replace CFLAGS/CXXFLAGS
        :param rebuild: rebuild even if up to date (`make clean` first; not
            `make -B`, which would also re-run the autotools themselves)
        """
        if self._error:
            return False
        env = {}
        if add_flags or flags:
            for var in ("CFLAGS", "CXXFLAGS"):
                env[var] = self.__default_flags.get(var, "")
                inject_env(env, var, add_flags, flags)
        if not self.__configure(env):
            return False
        if rebuild:
            self._run([self.make_cmd, "clean"], cwd=self.__build_path)
        self.__make.timeout(self._timeout)
        found = [t for t in self.__make.targets() if t.name() == target.name()]
        if not found or not self.__make.build(found[0], rebuild=False):
            return False
        target.is_build()
        return True

    def run(self, target: Target) -> list[str]:
        """ runs the target """
        _, out = run_file(target.build_path(), timeout=self._timeout)
        return out

    def available(self) -> bool:
        """ whether `make` is available """
        return self._run([self.make_cmd, "--version"])[0] == 0

    def __str__(self):
        return "autotools runner"
