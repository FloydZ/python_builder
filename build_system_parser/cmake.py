#!/usr/bin/env python3
""" wrapper around `cmake`"""
import json
import logging
import os
import re
import tempfile
from pathlib import Path
from subprocess import PIPE, STDOUT, Popen

from .common import Builder, Target, check_if_file_or_path_containing, clean_lines, inject_env


class CMake(Builder):
    """
    This class wraps the functionality of `CMake`.
    """
    CMD = "cmake"

    def __init__(self, cmake_file: str | Path,
                 build_path: str | Path = "",
                 cmake_bin: str = "",
                 nr_threads: int = 1):
        """
        :param cmake_file: can be one of the following:
            - relative or absolute path to a `Makefile`
            - relative of absolute path to a directory containing a `Makefile`
            the `path` can be a `str` or `Path`
        :param build_path:
            path where the binary should be generated. If not passed
            as an argument a random temp path will be chosen
        :param cmake_bin: path to the `cmake` executable
        :param nr_threads: number of threads to use to build the project
            0 = all available
        """
        super().__init__()

        self._error = False

        self.cmake = cmake_bin or CMake.CMD

        cmake_file = check_if_file_or_path_containing(cmake_file, "CMakeLists.txt")
        if not cmake_file:
            self._error = True
            logging.error("CMakeLists.txt not available")
            return

        # that's the full path to the makefile (including the name of the makefile)
        self.__cmakefile: Path = Path(os.path.abspath(cmake_file))

        # only the path of the makefile
        self.__path: Path = self.__cmakefile.parent

        assert(nr_threads >= 0)
        self.threads(nr_threads)

        # build path
        if build_path:
            self.__build_path: Path = build_path if isinstance(build_path, Path)\
                else Path(build_path)
        else:
            # a fresh directory: CMake refuses to reuse a build dir whose
            # CMakeCache.txt was generated from a different source tree
            self.__build_path = Path(tempfile.mkdtemp(prefix="cmake-build-"))

        # ask CMake (>= 3.14) to describe all targets via its File API, see
        # https://cmake.org/cmake/help/latest/manual/cmake-file-api.7.html
        api = self.__build_path / ".cmake" / "api" / "v1"
        (api / "query").mkdir(parents=True, exist_ok=True)
        (api / "query" / "codemodel-v2").touch()

        # generate the cmake project
        cmd = [self.cmake, '-S', self.__path, "-B", self.__build_path]
        logging.debug(cmd)
        rc, data = self._run(cmd)
        if rc != 0:
            self._error = True
            logging.error("couldn't create the cmake project: %s", data)
            return

        for name, artifact, kind in CMake.__read_codemodel(api / "reply"):
            self._targets.append(Target(name, self.__build_path / artifact, [],
                                        self.build, self.run, kind=kind))

    @staticmethod
    def __read_codemodel(reply: Path) -> list[tuple[str, str, str]]:
        """
        :param reply: the File API reply directory
        :return [(target name, artifact path relative to the build dir, type)]
        """
        def load(name: str | Path) -> dict:
            with open(reply / name, encoding="utf-8") as f:
                return json.load(f)

        index = load(max(reply.glob("index-*.json")))
        model = load(index["reply"]["codemodel-v2"]["jsonFile"])
        ret = []
        for t in model["configurations"][0]["targets"]:
            info = load(t["jsonFile"])
            # skip custom targets (UTILITY) and header-only INTERFACE libraries
            if "artifacts" in info:
                ret.append((t["name"], info["artifacts"][0]["path"], info["type"].lower()))
        return ret

    def available(self) -> bool:
        """
        return a boolean value depending on cmake is available on the machine or not.
        NOTE: this function will check whether the given command in the constructor
        is available or not.
        """
        cmd = [self.cmake, '--version']
        logging.debug(cmd)
        with Popen(cmd, stdout=PIPE, stderr=STDOUT, universal_newlines=True) as p:
            p.wait()
            if p.returncode != 0:
                return False
        return True

    def build(self, target: Target, add_flags: str = "", flags: str = "",
              rebuild: bool = True) -> bool:
        """
        :param target:
        :param add_flags:
        :param flags
        :param rebuild: rebuild even if up to date (`--clean-first`)
        """
        if self._error:
            return False

        cmd = [self.cmake, '--build', self.__build_path, '--parallel', self._jobs(),
               '--target', target.name()]
        if rebuild:
            cmd.append("--clean-first")

        # CMake reads CFLAGS/CXXFLAGS only when the cache is first created,
        # so pass the flags explicitly by re-configuring the project.
        env = os.environ.copy()
        inject_env(env, "CFLAGS", add_flags, flags)
        inject_env(env, "CXXFLAGS", add_flags, flags)
        configure = [self.cmake, "-S", self.__path, "-B", self.__build_path,
                     f"-DCMAKE_C_FLAGS={env.get('CFLAGS', '')}",
                     f"-DCMAKE_CXX_FLAGS={env.get('CXXFLAGS', '')}"]
        rc, data = self._run(configure)
        if rc != 0:
            logging.error("couldn't configure the cmake project: %s", data)
            return False

        logging.debug(cmd)
        rc, data = self._run(cmd)
        if rc != 0:
            logging.error("couldnt build project: %s", data)
            return False

        target.is_build()
        return True

    def __version__(self):
        """
            returns the version of the installed/given `cmake`
        """
        cmd = [self.cmake, "--version"]
        with Popen(cmd, stdin=PIPE, stdout=PIPE, stderr=STDOUT) as p:
            p.wait()

            assert p.stdout
            data = p.stdout.readlines()
            data = clean_lines(data)
            if p.returncode != 0:
                logging.error("%s not available: %s", cmd, data)
                return None

            assert len(data) > 1
            data = data[0]
            ver = re.findall(r'\d.\d+.\d', data)
            assert len(ver) == 1
            return ver[0]

    def __str__(self):
        """ print only the name """
        return "cmake runner"
