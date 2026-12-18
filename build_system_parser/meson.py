#!/usr/bin/env python3
""" wrapper around `meson` """
import json
import logging
import os
import re
import tempfile
from pathlib import Path

from .common import Builder, Target, check_if_file_or_path_containing, run_file

# target types which produce something to run or link against
_TYPES = {"executable", "static library", "shared library", "shared module"}


class Meson(Builder):
    """
    This class wraps the functionality of `meson`.
    """
    CMD = "meson"

    def __init__(self, meson_file: str | Path,
                 build_path: str | Path = "",
                 meson_cmd: str = "",
                 nr_threads: int = 1):
        """
        :param meson_file: the project directory or its top-level `meson.build`
        :param build_path: the build directory. If not passed a fresh temp
            directory is used.
        :param meson_cmd: path to the `meson` executable
        :param nr_threads: number of threads to use to build the project
            0 = all available
        """
        super().__init__()
        self.threads(nr_threads)
        self.meson = meson_cmd or Meson.CMD

        meson_file = check_if_file_or_path_containing(meson_file, "meson.build")
        if not meson_file:
            self._error = True
            logging.error("meson.build not available")
            return
        self.__path = Path(os.path.abspath(meson_file)).parent
        self.__build_path = Path(build_path) if build_path else \
            Path(tempfile.mkdtemp(prefix="meson-build-"))

        cmd = [self.meson, "setup", self.__build_path, self.__path]
        if (self.__build_path / "meson-private").is_dir():
            cmd.insert(2, "--reconfigure")
        rc, data = self._run(cmd)
        if rc != 0:
            self._error = True
            logging.error("meson setup failed %d: %s", rc, data)
            return

        options = self.__introspect("--buildoptions")
        targets = self.__introspect("--targets")
        if options is None or targets is None:
            self._error = True
            return
        # e.g. {"c_args": [], "optimization": "0", "debug": True, ...}
        self.__defaults = {o["name"]: o["value"] for o in options}

        for t in targets:
            if t["type"] not in _TYPES or not t.get("filename"):
                continue
            subdir = Path(t["defined_in"]).parent.relative_to(self.__path)
            # `meson compile` selects a target by `[subdir/]name:type`
            spec = f"{t['name']}:{t['type'].replace(' ', '_')}"
            if str(subdir) != ".":
                spec = f"{subdir}/{spec}"
            self._targets.append(Target(t["name"], t["filename"][0], [spec],
                                        build_function=self.build, run_function=self.run,
                                        kind=t["type"]))

    def __introspect(self, what: str) -> list | None:
        rc, data = self._run([self.meson, "introspect", what, self.__build_path],
                             merge_stderr=False)
        lines = [line for line in data if line.startswith("[")]
        if rc != 0 or len(lines) != 1:
            logging.error("meson introspect %s failed %d: %s", what, rc, data)
            return None
        return json.loads(lines[0])

    def build(self, target: Target,
              add_flags: str = "",
              flags: str = "",
              rebuild: bool = True) -> bool:
        """
        :param target: to build
        :param add_flags: set as `c_args`/`cpp_args`, appended to meson's flags
        :param flags: set as `c_args`/`cpp_args`, additionally meson's own
            optimization, debug and warning flags are turned off
        :param rebuild: rebuild even if up to date (cleans the whole project)
        """
        if self._error:
            return False

        # always set all options, so flags of a previous build are reset
        user = (flags or add_flags).split()
        options = {name: user for name in ("c_args", "cpp_args") if name in self.__defaults}
        options["optimization"] = "plain" if flags else self.__defaults["optimization"]
        options["debug"] = False if flags else self.__defaults["debug"]
        options["warning_level"] = "0" if flags else self.__defaults["warning_level"]
        cmd = [self.meson, "configure", self.__build_path]
        cmd += [f"-D{k}={self.__option(v)}" for k, v in options.items()]
        rc, data = self._run(cmd)
        if rc != 0:
            logging.error("meson configure failed %d: %s", rc, data)
            return False

        if rebuild:
            self._run([self.meson, "compile", "-C", self.__build_path, "--clean"])
        cmd = [self.meson, "compile", "-C", self.__build_path, "-j", self._jobs(),
               target.build_commands()[0]]
        rc, data = self._run(cmd)
        if rc != 0:
            logging.error("meson compile failed %d: %s", rc, data)
            return False
        target.is_build()
        return True

    @staticmethod
    def __option(value) -> str:
        """ a python value as a meson `-D` option value """
        if isinstance(value, bool):
            return str(value).lower()
        if isinstance(value, list):
            # an array option: `['-O3', '-DX']`
            return "[" + ",".join(f"'{v}'" for v in value) + "]"
        return str(value)

    def run(self, target: Target) -> list[str]:
        """ runs the target """
        _, out = run_file(target.build_path(), timeout=self._timeout)
        return out

    def available(self) -> bool:
        """ whether `meson` is available """
        return self._run([self.meson, "--version"])[0] == 0

    def __version__(self) -> str | None:
        """ returns the version of the installed/given `meson` """
        rc, data = self._run([self.meson, "--version"])
        if rc != 0 or not data:
            return None
        ver = re.findall(r"\d+\.\d+\.\d+", data[0])
        return ver[0] if ver else None

    def __str__(self):
        return "meson runner"
